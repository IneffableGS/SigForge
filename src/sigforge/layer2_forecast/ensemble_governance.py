"""Sprint 12: model portfolio & ensemble governance (traceable, append-only).

Records ensemble membership / weights / champion-challenger selection /
ensemble fingerprints without changing prediction or trading semantics.
Runtime wiring only records provenance for non-default (profile) data dirs,
so canonical/test runs are never polluted.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sigforge.persistence.sqlite import connect


def _canonical_json(value: Any) -> str:
    return json.dumps(
        value,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


@dataclass(frozen=True)
class EnsembleMember:
    model_id: str
    manifest_fingerprint: str
    weight: float
    role: str = "member"

    def to_dict(self) -> dict[str, Any]:
        return {
            "model_id": self.model_id,
            "manifest_fingerprint": self.manifest_fingerprint,
            "weight": float(self.weight),
            "role": self.role,
        }


@dataclass(frozen=True)
class EnsembleSnapshot:
    version: int
    created_at: str
    members: tuple[EnsembleMember, ...]
    weights_source: str
    config_fingerprint: str
    ensemble_fingerprint: str
    excluded_members: tuple[dict[str, Any], ...] = ()
    champion_rejected_reason: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "created_at": self.created_at,
            "members": [m.to_dict() for m in self.members],
            "weights_source": self.weights_source,
            "config_fingerprint": self.config_fingerprint,
            "ensemble_fingerprint": self.ensemble_fingerprint,
            "excluded_members": [dict(e) for e in self.excluded_members],
            "champion_rejected_reason": self.champion_rejected_reason,
        }


def build_ensemble_snapshot(
    *,
    members: tuple[EnsembleMember, ...] | list[EnsembleMember],
    weights_source: str,
    config_fingerprint: str,
    version: int = 1,
    created_at: str | None = None,
    excluded_members: tuple[dict[str, Any], ...] | list[dict[str, Any]] = (),
    champion_rejected_reason: str = "",
) -> EnsembleSnapshot:
    """Deterministic snapshot; created_at excluded from the fingerprint."""
    ordered = tuple(sorted(members, key=lambda m: m.model_id))
    core = {
        "members": [m.to_dict() for m in ordered],
        "weights_source": weights_source,
        "config_fingerprint": config_fingerprint,
    }
    fingerprint = hashlib.sha256(
        _canonical_json(core).encode("utf-8")
    ).hexdigest()
    return EnsembleSnapshot(
        version=int(version),
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
        members=ordered,
        weights_source=weights_source,
        config_fingerprint=config_fingerprint,
        ensemble_fingerprint=fingerprint,
        excluded_members=tuple(dict(e) for e in excluded_members),
        champion_rejected_reason=champion_rejected_reason,
    )


def select_champion(members: tuple[EnsembleMember, ...]) -> EnsembleMember | None:
    """Advisory champion selection: declared role wins, else highest weight."""
    if not members:
        return None
    declared = [m for m in members if m.role == "champion"]
    if len(declared) == 1:
        return declared[0]
    return max(members, key=lambda m: m.weight)


def snapshot_from_weights(
    weights: dict[str, float],
    *,
    manifests: dict[str, str],
    config_fingerprint: str,
    weights_source: str,
    created_at: str | None = None,
    promotion_registry: Any = None,
    lifecycle_registry: Any = None,
    target_stage: str = "",
) -> EnsembleSnapshot:
    """Build a snapshot from a raw weights dict + manifest fingerprint map."""
    members: list[EnsembleMember] = []
    for model_id, weight in sorted(weights.items()):
        members.append(
            EnsembleMember(
                model_id=model_id,
                manifest_fingerprint=manifests.get(model_id, ""),
                weight=float(weight),
                role="member",
            )
        )
    excluded: tuple[dict[str, Any], ...] = ()
    champion_rejected_reason = ""
    if target_stage and (
        promotion_registry is not None or lifecycle_registry is not None
    ):
        validated, excluded_list = validate_members_against_governance(
            tuple(members),
            promotion_registry=promotion_registry,
            lifecycle_registry=lifecycle_registry,
            target_stage=target_stage,
        )
        members = validated
        excluded = tuple(dict(e) for e in excluded_list)
        excluded_ids = {e["model_id"] for e in excluded}
        top_weight_id = max(weights, key=lambda k: float(weights[k]))
        if top_weight_id in excluded_ids:
            champion_rejected_reason = (
                f"champion {top_weight_id} not admitted (excluded from ensemble)"
            )
    if not champion_rejected_reason:
        champion = select_champion(tuple(members))
    else:
        champion = None
    if champion is not None:
        members = [
            EnsembleMember(
                model_id=m.model_id,
                manifest_fingerprint=m.manifest_fingerprint,
                weight=m.weight,
                role="champion" if m.model_id == champion.model_id else "member",
            )
            for m in members
        ]
    return build_ensemble_snapshot(
        members=tuple(members),
        weights_source=weights_source,
        config_fingerprint=config_fingerprint,
        created_at=created_at,
        excluded_members=excluded,
        champion_rejected_reason=champion_rejected_reason,
    )


class EnsembleGovernanceRegistry:
    """Append-only sqlite ledger (INSERT + SELECT only; no update/delete)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = connect(self._path)
        return conn

    def _init_db(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS ensemble_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version INTEGER NOT NULL,
                    created_at TEXT NOT NULL,
                    members TEXT NOT NULL,
                    weights_source TEXT NOT NULL,
                    config_fingerprint TEXT NOT NULL,
                    ensemble_fingerprint TEXT NOT NULL
                )
                """
            )
            cols = [
                str(r["name"])
                for r in conn.execute("PRAGMA table_info(ensemble_snapshots)")
            ]
            if "excluded_members" not in cols:
                conn.execute(
                    "ALTER TABLE ensemble_snapshots ADD COLUMN "
                    "excluded_members TEXT NOT NULL DEFAULT '[]'"
                )
            if "champion_rejected_reason" not in cols:
                conn.execute(
                    "ALTER TABLE ensemble_snapshots ADD COLUMN "
                    "champion_rejected_reason TEXT NOT NULL DEFAULT ''"
                )
            conn.commit()

    def record_snapshot(self, snapshot: EnsembleSnapshot) -> EnsembleSnapshot:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS next_version FROM ensemble_snapshots"
            ).fetchone()
            next_version = int(row["next_version"])
            recorded = EnsembleSnapshot(
                version=next_version,
                created_at=snapshot.created_at,
                members=snapshot.members,
                weights_source=snapshot.weights_source,
                config_fingerprint=snapshot.config_fingerprint,
                ensemble_fingerprint=snapshot.ensemble_fingerprint,
                excluded_members=snapshot.excluded_members,
                champion_rejected_reason=snapshot.champion_rejected_reason,
            )
            conn.execute(
                """
                INSERT INTO ensemble_snapshots
                    (version, created_at, members, weights_source,
                     config_fingerprint, ensemble_fingerprint,
                     excluded_members, champion_rejected_reason)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    recorded.version,
                    recorded.created_at,
                    json.dumps([m.to_dict() for m in recorded.members], sort_keys=True),
                    recorded.weights_source,
                    recorded.config_fingerprint,
                    recorded.ensemble_fingerprint,
                    json.dumps([dict(e) for e in recorded.excluded_members], sort_keys=True),
                    recorded.champion_rejected_reason,
                ),
            )
            conn.commit()
        return recorded

    def history(self) -> list[EnsembleSnapshot]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM ensemble_snapshots ORDER BY id ASC"
            ).fetchall()
        return [self._from_row(r) for r in rows]

    def latest(self) -> EnsembleSnapshot | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM ensemble_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._from_row(row) if row is not None else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> EnsembleSnapshot:
        members = tuple(
            EnsembleMember(
                model_id=str(m["model_id"]),
                manifest_fingerprint=str(m.get("manifest_fingerprint", "")),
                weight=float(m["weight"]),
                role=str(m.get("role", "member")),
            )
            for m in json.loads(row["members"])
        )
        return EnsembleSnapshot(
            version=int(row["version"]),
            created_at=str(row["created_at"]),
            members=members,
            weights_source=str(row["weights_source"]),
            config_fingerprint=str(row["config_fingerprint"]),
            ensemble_fingerprint=str(row["ensemble_fingerprint"]),
            excluded_members=tuple(dict(e) for e in json.loads(row["excluded_members"] or "[]")),
            champion_rejected_reason=str(row["champion_rejected_reason"] or ""),
        )


def validate_members_against_governance(
    members: tuple[EnsembleMember, ...] | list[EnsembleMember],
    *,
    promotion_registry: Any,
    lifecycle_registry: Any,
    target_stage: str,
) -> tuple[list[EnsembleMember], list[dict[str, Any]]]:
    """Split ensemble members into validated vs excluded (fail-closed).

    A member is validated only when its promotion stage >= target_stage and
    its lifecycle state is active. For demo/small_live a lifecycle registry is
    REQUIRED (missing => every member excluded, never "missing = active").
    """
    from sigforge.layer2_forecast.lifecycle import (
        REQUIRE_LIFECYCLE_STAGES,
        STATE_ACTIVE,
    )
    from sigforge.layer7_evolution.promotion.stages import STAGE_INDEX

    validated: list[EnsembleMember] = []
    excluded: list[dict[str, Any]] = []
    lifecycle_required = target_stage in REQUIRE_LIFECYCLE_STAGES
    for member in members:
        reasons: list[str] = []
        current = (
            promotion_registry.current_stage(member.model_id)
            if promotion_registry is not None
            else None
        )
        if promotion_registry is None:
            reasons.append("promotion registry unavailable")
        elif current is None:
            reasons.append("promotion stage missing")
        elif target_stage in STAGE_INDEX and STAGE_INDEX[current] < STAGE_INDEX[target_stage]:
            reasons.append(
                f"promotion stage insufficient: {current} < {target_stage}"
            )
        if lifecycle_registry is not None:
            state = lifecycle_registry.effective_state(member.model_id)
            if state != STATE_ACTIVE:
                reasons.append(f"lifecycle state: {state}")
        elif lifecycle_required:
            reasons.append("lifecycle registry unavailable (fail-closed)")
        if reasons:
            excluded.append(
                {
                    "model_id": member.model_id,
                    "weight": float(member.weight),
                    "reason": "; ".join(reasons),
                }
            )
        else:
            validated.append(member)
    return validated, excluded


def record_runtime_snapshot(
    *,
    settings: Any,
    data_dir: str | Path,
    weights: dict[str, float],
    config_dir: str | Path | None = None,
    promotion_registry: Any = None,
    lifecycle_registry: Any = None,
) -> EnsembleSnapshot | None:
    """Record runtime ensemble provenance for profile data dirs only (additive).

    Returns None (and never writes) for the default repo data dir, so canonical
    data and test runs are never polluted. Requires a SigForgeSettings-like
    object for config fingerprint + manifest lookup.
    """
    from sigforge.layer2_forecast.training.manifest import (
        config_fingerprint as manifest_config_fingerprint,
        load_run_manifests,
    )

    if not weights:
        return None
    if Path(data_dir).resolve() == Path("data").resolve():
        return None
    from sigforge.layer2_forecast.admission import resolve_target_stage

    target_stage = resolve_target_stage(config_dir=config_dir) if config_dir else None
    if promotion_registry is None and target_stage is not None:
        promo_path = Path(data_dir) / "promotion" / "promotion_registry.db"
        if promo_path.exists():
            promotion_registry = __import__(
                "sigforge.layer7_evolution.promotion.registry",
                fromlist=["PromotionRegistry"],
            ).PromotionRegistry(promo_path)
    if lifecycle_registry is None and target_stage is not None:
        lifecycle_path = Path(data_dir) / "model_governance" / "model_lifecycle.db"
        if lifecycle_path.exists():
            lifecycle_registry = __import__(
                "sigforge.layer2_forecast.lifecycle",
                fromlist=["ModelLifecycleRegistry"],
            ).ModelLifecycleRegistry(lifecycle_path)
    artifact_dir = Path(
        getattr(getattr(settings, "forecast", None), "prediction", None).artifact_dir
        if getattr(getattr(settings, "forecast", None), "prediction", None)
        else "data/models"
    )
    manifests: dict[str, str] = {}
    if artifact_dir.is_dir():
        manifests = {
            m.model_id: m.manifest_fingerprint
            for m in load_run_manifests(artifact_dir)
        }
    cfp = manifest_config_fingerprint(settings)
    snapshot = snapshot_from_weights(
        weights,
        manifests=manifests,
        config_fingerprint=cfp,
        weights_source="forecast_store_quality",
        promotion_registry=promotion_registry,
        lifecycle_registry=lifecycle_registry,
        target_stage=target_stage or "",
    )
    registry = EnsembleGovernanceRegistry(
        Path(data_dir) / "model_governance" / "ensemble_registry.db"
    )
    return registry.record_snapshot(snapshot)
