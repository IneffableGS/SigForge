"""Sprint 26: alpha signal generation governance ledger.

Records governed generation runs (generator, config fingerprint, symbol,
horizon, factor set, produced signals/drafts, data provenance). Append-only,
profile-isolated, fail-closed: a run requires generator + config fingerprint +
symbol + horizon. Never auto-generates or trades.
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
class AlphaGenerationRun:
    run_id: str
    generator: str
    config_fingerprint: str
    symbol: str
    horizon: int
    factor_ids: tuple[str, ...]
    signal_count: int
    drafts: tuple[str, ...]
    data_provenance: dict[str, Any]
    registered_by: str
    created_at: str
    receipt_hash: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "run_id": self.run_id,
            "generator": self.generator,
            "config_fingerprint": self.config_fingerprint,
            "symbol": self.symbol,
            "horizon": int(self.horizon),
            "factor_ids": list(self.factor_ids),
            "signal_count": int(self.signal_count),
            "drafts": list(self.drafts),
            "data_provenance": dict(self.data_provenance),
            "registered_by": self.registered_by,
            "created_at": self.created_at,
            "receipt_hash": self.receipt_hash,
        }


def build_alpha_generation_run(
    *,
    generator: str,
    config_fingerprint: str,
    symbol: str,
    horizon: int,
    factor_ids: list[str] | tuple[str, ...],
    signal_count: int,
    drafts: list[str] | tuple[str, ...],
    data_provenance: dict[str, Any],
    registered_by: str,
    created_at: str | None = None,
) -> AlphaGenerationRun:
    core = {
        "generator": generator,
        "config_fingerprint": config_fingerprint,
        "symbol": symbol,
        "horizon": int(horizon),
        "factor_ids": sorted(factor_ids),
        "signal_count": int(signal_count),
        "drafts": sorted(drafts),
        "data_provenance": data_provenance,
        "registered_by": registered_by,
    }
    receipt_hash = hashlib.sha256(
        _canonical_json(core).encode("utf-8")
    ).hexdigest()
    return AlphaGenerationRun(
        run_id=f"gen_{receipt_hash[:12]}",
        generator=generator,
        config_fingerprint=config_fingerprint,
        symbol=symbol,
        horizon=int(horizon),
        factor_ids=tuple(sorted(factor_ids)),
        signal_count=int(signal_count),
        drafts=tuple(sorted(drafts)),
        data_provenance=dict(data_provenance),
        registered_by=registered_by,
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
        receipt_hash=receipt_hash,
    )


class AlphaGenerationRegistry:
    """Append-only generation ledger (INSERT + SELECT only)."""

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
                CREATE TABLE IF NOT EXISTS alpha_generation_runs (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    run_id TEXT NOT NULL, generator TEXT NOT NULL,
                    config_fingerprint TEXT NOT NULL, symbol TEXT NOT NULL,
                    horizon INTEGER NOT NULL, factor_ids TEXT NOT NULL,
                    signal_count INTEGER NOT NULL, drafts TEXT NOT NULL,
                    data_provenance TEXT NOT NULL, registered_by TEXT NOT NULL,
                    created_at TEXT NOT NULL, receipt_hash TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def record_run(self, *, run: AlphaGenerationRun) -> AlphaGenerationRun:
        if not run.generator:
            raise ValueError("generation run requires generator (fail-closed)")
        if not run.config_fingerprint:
            raise ValueError(
                "generation run requires config_fingerprint (fail-closed)"
            )
        if not run.symbol or run.horizon <= 0:
            raise ValueError("generation run requires symbol + positive horizon")
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO alpha_generation_runs
                    (run_id, generator, config_fingerprint, symbol, horizon,
                     factor_ids, signal_count, drafts, data_provenance,
                     registered_by, created_at, receipt_hash)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    run.run_id,
                    run.generator,
                    run.config_fingerprint,
                    run.symbol,
                    run.horizon,
                    json.dumps(list(run.factor_ids)),
                    run.signal_count,
                    json.dumps(list(run.drafts)),
                    json.dumps(run.data_provenance, sort_keys=True),
                    run.registered_by,
                    run.created_at,
                    run.receipt_hash,
                ),
            )
            conn.commit()
        return run

    def history(self) -> list[AlphaGenerationRun]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM alpha_generation_runs ORDER BY id ASC"
            ).fetchall()
        return [self._from_row(r) for r in rows]

    def latest(self) -> AlphaGenerationRun | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM alpha_generation_runs ORDER BY id DESC LIMIT 1"
            ).fetchone()
        return self._from_row(row) if row is not None else None

    @staticmethod
    def _from_row(row: sqlite3.Row) -> AlphaGenerationRun:
        return AlphaGenerationRun(
            run_id=row["run_id"],
            generator=row["generator"],
            config_fingerprint=row["config_fingerprint"],
            symbol=row["symbol"],
            horizon=int(row["horizon"]),
            factor_ids=tuple(json.loads(row["factor_ids"])),
            signal_count=int(row["signal_count"]),
            drafts=tuple(json.loads(row["drafts"])),
            data_provenance=dict(json.loads(row["data_provenance"])),
            registered_by=row["registered_by"],
            created_at=row["created_at"],
            receipt_hash=row["receipt_hash"],
        )


@dataclass(frozen=True)
class AlphaGenerationStatus:
    available: bool
    count: int
    latest: AlphaGenerationRun | None
    reasons: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "available": self.available,
            "count": self.count,
            "latest": self.latest.to_dict() if self.latest is not None else None,
            "reasons": list(self.reasons),
        }


def build_alpha_generation_status(
    registry: AlphaGenerationRegistry,
) -> AlphaGenerationStatus:
    history = registry.history()
    return AlphaGenerationStatus(
        available=bool(history),
        count=len(history),
        latest=registry.latest(),
        reasons=() if history else ("no generation runs",),
    )
