"""Sprint 29: multi-asset signal governance.

Cross-sectional signal snapshots: universe, per-symbol factor scores, and
cross-sectional IC evidence refs. Advisory only - never connects to capital
management, execution, or orders. Append-only, profile-isolated, fail-closed
(empty universe rejected; symbols without data excluded).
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
class MultiAssetSignalSnapshot:
    version: int
    universe: tuple[str, ...]
    per_symbol: dict[str, dict[str, float]]
    cross_sectional_ic: dict[str, str]
    portfolio_version: int | None
    config_fingerprint: str
    excluded_symbols: tuple[str, ...]
    signal_fingerprint: str
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "version": self.version,
            "universe": list(self.universe),
            "per_symbol": {
                s: dict(v) for s, v in sorted(self.per_symbol.items())
            },
            "cross_sectional_ic": dict(self.cross_sectional_ic),
            "portfolio_version": self.portfolio_version,
            "config_fingerprint": self.config_fingerprint,
            "excluded_symbols": list(self.excluded_symbols),
            "signal_fingerprint": self.signal_fingerprint,
            "created_at": self.created_at,
        }


def build_multi_asset_signal_snapshot(
    *,
    universe: list[str] | tuple[str, ...],
    per_symbol: dict[str, dict[str, float]],
    cross_sectional_ic: dict[str, str],
    portfolio_version: int | None,
    config_fingerprint: str,
    created_at: str | None = None,
) -> MultiAssetSignalSnapshot:
    if not universe:
        raise ValueError("multi-asset signal requires non-empty universe")
    excluded = tuple(s for s in universe if s not in per_symbol)
    core = {
        "universe": sorted(universe),
        "per_symbol": {
            s: {k: float(v) for k, v in sorted(per_symbol[s].items())}
            for s in sorted(per_symbol)
        },
        "cross_sectional_ic": dict(sorted(cross_sectional_ic.items())),
        "portfolio_version": portfolio_version,
        "config_fingerprint": config_fingerprint,
    }
    fingerprint = hashlib.sha256(
        _canonical_json(core).encode("utf-8")
    ).hexdigest()
    return MultiAssetSignalSnapshot(
        version=1,
        universe=tuple(universe),
        per_symbol={s: dict(v) for s, v in per_symbol.items()},
        cross_sectional_ic=dict(cross_sectional_ic),
        portfolio_version=portfolio_version,
        config_fingerprint=config_fingerprint,
        excluded_symbols=excluded,
        signal_fingerprint=fingerprint,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
    )


class MultiAssetSignalRegistry:
    """Append-only sqlite signal ledger (INSERT + SELECT only)."""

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
                CREATE TABLE IF NOT EXISTS multi_asset_signal_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    version INTEGER NOT NULL, universe TEXT NOT NULL,
                    per_symbol TEXT NOT NULL, cross_sectional_ic TEXT NOT NULL,
                    portfolio_version INTEGER, config_fingerprint TEXT NOT NULL,
                    excluded_symbols TEXT NOT NULL,
                    signal_fingerprint TEXT NOT NULL, created_at TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def record_snapshot(
        self, snapshot: MultiAssetSignalSnapshot
    ) -> MultiAssetSignalSnapshot:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT COALESCE(MAX(version), 0) + 1 AS next_version "
                "FROM multi_asset_signal_snapshots"
            ).fetchone()
            next_version = int(row["next_version"])
            recorded = MultiAssetSignalSnapshot(
                version=next_version,
                universe=snapshot.universe,
                per_symbol=snapshot.per_symbol,
                cross_sectional_ic=snapshot.cross_sectional_ic,
                portfolio_version=snapshot.portfolio_version,
                config_fingerprint=snapshot.config_fingerprint,
                excluded_symbols=snapshot.excluded_symbols,
                signal_fingerprint=snapshot.signal_fingerprint,
                created_at=snapshot.created_at,
            )
            conn.execute(
                """
                INSERT INTO multi_asset_signal_snapshots
                    (version, universe, per_symbol, cross_sectional_ic,
                     portfolio_version, config_fingerprint, excluded_symbols,
                     signal_fingerprint, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    recorded.version,
                    json.dumps(list(recorded.universe)),
                    json.dumps(
                        {s: dict(v) for s, v in recorded.per_symbol.items()},
                        sort_keys=True,
                    ),
                    json.dumps(recorded.cross_sectional_ic, sort_keys=True),
                    recorded.portfolio_version,
                    recorded.config_fingerprint,
                    json.dumps(list(recorded.excluded_symbols)),
                    recorded.signal_fingerprint,
                    recorded.created_at,
                ),
            )
            conn.commit()
        return recorded

    def history(self) -> list[MultiAssetSignalSnapshot]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM multi_asset_signal_snapshots ORDER BY id ASC"
            ).fetchall()
        return [self._from_row(r) for r in rows]

    def latest(self) -> MultiAssetSignalSnapshot | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM multi_asset_signal_snapshots ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._from_row(row) if row is not None else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> MultiAssetSignalSnapshot:
        return MultiAssetSignalSnapshot(
            version=int(row["version"]),
            universe=tuple(json.loads(row["universe"])),
            per_symbol={
                s: {k: float(v) for k, v in dict(v).items()}
                for s, v in json.loads(row["per_symbol"]).items()
            },
            cross_sectional_ic=dict(json.loads(row["cross_sectional_ic"])),
            portfolio_version=row["portfolio_version"],
            config_fingerprint=row["config_fingerprint"],
            excluded_symbols=tuple(json.loads(row["excluded_symbols"])),
            signal_fingerprint=row["signal_fingerprint"],
            created_at=row["created_at"],
        )
