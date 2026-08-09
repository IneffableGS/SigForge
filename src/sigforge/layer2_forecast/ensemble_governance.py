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

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "created_at": self.created_at,
            "members": [m.to_dict() for m in self.members],
            "weights_source": self.weights_source,
            "config_fingerprint": self.config_fingerprint,
            "ensemble_fingerprint": self.ensemble_fingerprint,
        }


def build_ensemble_snapshot(
    *,
    members: tuple[EnsembleMember, ...] | list[EnsembleMember],
    weights_source: str,
    config_fingerprint: str,
    version: int = 1,
    created_at: str | None = None,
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
    champion = select_champion(tuple(members))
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
    )


class EnsembleGovernanceRegistry:
    """Append-only sqlite ledger (INSERT + SELECT only; no update/delete)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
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
            )
            conn.execute(
                """
                INSERT INTO ensemble_snapshots
                    (version, created_at, members, weights_source,
                     config_fingerprint, ensemble_fingerprint)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    recorded.version,
                    recorded.created_at,
                    json.dumps([m.to_dict() for m in recorded.members], sort_keys=True),
                    recorded.weights_source,
                    recorded.config_fingerprint,
                    recorded.ensemble_fingerprint,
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
        )


def record_runtime_snapshot(
    *,
    settings: Any,
    data_dir: str | Path,
    weights: dict[str, float],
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
    )
    registry = EnsembleGovernanceRegistry(
        Path(data_dir) / "model_governance" / "ensemble_registry.db"
    )
    return registry.record_snapshot(snapshot)
