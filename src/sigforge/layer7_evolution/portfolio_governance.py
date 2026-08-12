"""Sprint 23: multi-asset portfolio governance.

Governs universe / membership / allocation snapshots only. Membership is
validated against promotion + lifecycle (reusing Sprint 16 rules); allocation
is advisory and NEVER connects to capital management, execution, or order
generation. Append-only, profile-isolated, fail-closed.
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
from dataclasses import dataclass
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
class PortfolioSnapshot:
    version: int
    universe: tuple[str, ...]
    membership: dict[str, tuple[str, ...]]
    allocation: dict[str, float]
    correlation_evidence: dict[str, str]
    target_stage: str
    config_fingerprint: str
    excluded_members: tuple[dict[str, Any], ...]
    portfolio_fingerprint: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "universe": list(self.universe),
            "membership": {
                s: list(m) for s, m in sorted(self.membership.items())
            },
            "allocation": dict(self.allocation),
            "correlation_evidence": dict(self.correlation_evidence),
            "target_stage": self.target_stage,
            "config_fingerprint": self.config_fingerprint,
            "excluded_members": [dict(e) for e in self.excluded_members],
            "portfolio_fingerprint": self.portfolio_fingerprint,
            "created_at": self.created_at,
        }


def build_portfolio_snapshot(
    *,
    universe: list[str] | tuple[str, ...],
    membership: dict[str, list[str] | tuple[str, ...]],
    allocation: dict[str, float],
    correlation_evidence: dict[str, str],
    target_stage: str,
    config_fingerprint: str,
    promotion_registry: Any,
    lifecycle_registry: Any,
    created_at: str | None = None,
) -> PortfolioSnapshot:
    from sigforge.layer2_forecast.ensemble_governance import (
        validate_members_against_governance,
    )
    from sigforge.layer2_forecast.ensemble_governance import EnsembleMember

    excluded: list[dict[str, Any]] = []
    normalized_membership: dict[str, tuple[str, ...]] = {}
    for symbol in universe:
        members = tuple(membership.get(symbol, ()))
        normalized_membership[symbol] = members
        if not members:
            continue
        validated, excluded_list = validate_members_against_governance(
            tuple(
                EnsembleMember(model_id=m, manifest_fingerprint="", weight=0.0)
                for m in members
            ),
            promotion_registry=promotion_registry,
            lifecycle_registry=lifecycle_registry,
            target_stage=target_stage,
        )
        valid_ids = {m.model_id for m in validated}
        normalized_membership[symbol] = tuple(m for m in members if m in valid_ids)
        excluded.extend(excluded_list)
    core = {
        "universe": sorted(universe),
        "membership": {
            s: sorted(m) for s, m in sorted(normalized_membership.items())
        },
        "allocation": {k: float(v) for k, v in sorted(allocation.items())},
        "correlation_evidence": dict(sorted(correlation_evidence.items())),
        "target_stage": target_stage,
        "config_fingerprint": config_fingerprint,
    }
    fingerprint = hashlib.sha256(
        _canonical_json(core).encode("utf-8")
    ).hexdigest()
    return PortfolioSnapshot(
        version=1,
        universe=tuple(universe),
        membership=normalized_membership,
        allocation={k: float(v) for k, v in allocation.items()},
        correlation_evidence=dict(correlation_evidence),
        target_stage=target_stage,
        config_fingerprint=config_fingerprint,
        excluded_members=tuple(dict(e) for e in excluded),
        portfolio_fingerprint=fingerprint,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
    )


class MultiAssetPortfolioRegistry:
    """Append-only sqlite portfolio ledger (INSERT + SELECT only)."""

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
                CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version INTEGER NOT NULL, universe TEXT NOT NULL,
                    membership TEXT NOT NULL, allocation TEXT NOT NULL,
                    correlation_evidence TEXT NOT NULL,
                    target_stage TEXT NOT NULL, config_fingerprint TEXT NOT NULL,
                    excluded_members TEXT NOT NULL,
                    portfolio_fingerprint TEXT NOT NULL, created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def record_snapshot(self, snapshot: PortfolioSnapshot) -> PortfolioSnapshot:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS next_version "
                "FROM portfolio_snapshots"
            ).fetchone()
            next_version = int(row["next_version"])
            recorded = PortfolioSnapshot(
                version=next_version,
                universe=snapshot.universe,
                membership=snapshot.membership,
                allocation=snapshot.allocation,
                correlation_evidence=snapshot.correlation_evidence,
                target_stage=snapshot.target_stage,
                config_fingerprint=snapshot.config_fingerprint,
                excluded_members=snapshot.excluded_members,
                portfolio_fingerprint=snapshot.portfolio_fingerprint,
                created_at=snapshot.created_at,
            )
            conn.execute(
                """
                INSERT INTO portfolio_snapshots
                    (version, universe, membership, allocation,
                     correlation_evidence, target_stage, config_fingerprint,
                     excluded_members, portfolio_fingerprint, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    recorded.version,
                    json.dumps(list(recorded.universe)),
                    json.dumps(
                        {s: list(m) for s, m in recorded.membership.items()},
                        sort_keys=True,
                    ),
                    json.dumps(recorded.allocation, sort_keys=True),
                    json.dumps(recorded.correlation_evidence, sort_keys=True),
                    recorded.target_stage,
                    recorded.config_fingerprint,
                    json.dumps([dict(e) for e in recorded.excluded_members], sort_keys=True),
                    recorded.portfolio_fingerprint,
                    recorded.created_at,
                ),
            )
            conn.commit()
        return recorded

    def history(self) -> list[PortfolioSnapshot]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM portfolio_snapshots ORDER BY id ASC"
            ).fetchall()
        return [self._from_row(r) for r in rows]

    def latest(self) -> PortfolioSnapshot | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM portfolio_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._from_row(row) if row is not None else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> PortfolioSnapshot:
        return PortfolioSnapshot(
            version=int(row["version"]),
            universe=tuple(json.loads(row["universe"])),
            membership={
                s: tuple(m) for s, m in json.loads(row["membership"]).items()
            },
            allocation={k: float(v) for k, v in json.loads(row["allocation"]).items()},
            correlation_evidence=dict(json.loads(row["correlation_evidence"])),
            target_stage=row["target_stage"],
            config_fingerprint=row["config_fingerprint"],
            excluded_members=tuple(dict(e) for e in json.loads(row["excluded_members"])),
            portfolio_fingerprint=row["portfolio_fingerprint"],
            created_at=row["created_at"],
        )


@dataclass(frozen=True)
class PortfolioStatus:
    available: bool
    latest: PortfolioSnapshot | None
    count: int
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "latest": self.latest.to_dict() if self.latest is not None else None,
            "count": self.count,
            "reasons": list(self.reasons),
        }


def build_portfolio_status(
    registry: MultiAssetPortfolioRegistry,
) -> PortfolioStatus:
    history = registry.history()
    return PortfolioStatus(
        available=bool(history),
        latest=registry.latest(),
        count=len(history),
        reasons=() if history else ("no portfolio snapshots",),
    )
