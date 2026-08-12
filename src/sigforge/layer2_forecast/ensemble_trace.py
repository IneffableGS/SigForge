"""Sprint 20: forecast <-> ensemble snapshot <-> admission receipt trace.

On-demand (ops-triggered) audit trace linking a forecast's model_ensemble to
the governing ensemble snapshot version and each member's admission receipt.
The registry is append-only and profile-isolated; nothing here writes at
forecast time (no high-frequency runtime I/O).
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from sigforge.persistence.sqlite import connect


@dataclass(frozen=True)
class ForecastEnsembleTrace:
    trace_id: str
    symbol: str
    horizon: int
    model_ids: tuple[str, ...]
    ensemble_snapshot_version: int | None
    ensemble_fingerprint: str
    members: tuple[dict[str, Any], ...]
    reconciled: bool
    reasons: tuple[str, ...]
    created_at: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "symbol": self.symbol,
            "horizon": int(self.horizon),
            "model_ids": list(self.model_ids),
            "ensemble_snapshot_version": self.ensemble_snapshot_version,
            "ensemble_fingerprint": self.ensemble_fingerprint,
            "members": [dict(m) for m in self.members],
            "reconciled": self.reconciled,
            "reasons": list(self.reasons),
            "created_at": self.created_at,
        }


def build_forecast_ensemble_trace(
    *,
    trace_id: str,
    symbol: str,
    horizon: int,
    model_ensemble: dict[str, Any],
    ensemble_latest: Any,
    receipts_by_model: dict[str, Any],
    created_at: str | None = None,
) -> ForecastEnsembleTrace:
    """Pure builder: map forecast ensemble members -> snapshot + receipts."""
    model_ids = tuple(sorted(model_ensemble.keys()))
    snapshot_members = (
        {m.model_id: m.to_dict() for m in ensemble_latest.members}
        if ensemble_latest is not None
        else {}
    )
    members: list[dict[str, Any]] = []
    reasons: list[str] = []
    for model_id in model_ids:
        receipt = receipts_by_model.get(model_id)
        entry = {
            "model_id": model_id,
            "admission_receipt_hash": (
                receipt.receipt_hash if receipt is not None else None
            ),
            "role": snapshot_members.get(model_id, {}).get("role", "member"),
        }
        if receipt is None:
            reasons.append(f"{model_id} missing admission receipt")
        if model_id not in snapshot_members:
            reasons.append(f"{model_id} not in ensemble snapshot")
        members.append(entry)
    return ForecastEnsembleTrace(
        trace_id=trace_id,
        symbol=symbol,
        horizon=int(horizon),
        model_ids=model_ids,
        ensemble_snapshot_version=(
            ensemble_latest.version if ensemble_latest is not None else None
        ),
        ensemble_fingerprint=(
            ensemble_latest.ensemble_fingerprint if ensemble_latest is not None else ""
        ),
        members=tuple(members),
        reconciled=not reasons,
        reasons=tuple(reasons),
        created_at=created_at or datetime.now(timezone.utc).isoformat(),
    )


class ForecastEnsembleTraceRegistry:
    """Append-only sqlite trace ledger (INSERT + SELECT only)."""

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
                CREATE TABLE IF NOT EXISTS ensemble_traces (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trace_id TEXT NOT NULL,
                    symbol TEXT NOT NULL,
                    horizon INTEGER NOT NULL,
                    model_ids TEXT NOT NULL,
                    ensemble_snapshot_version INTEGER,
                    ensemble_fingerprint TEXT NOT NULL,
                    members TEXT NOT NULL,
                    reconciled INTEGER NOT NULL,
                    reasons TEXT NOT NULL,
                    created_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_trace_id ON ensemble_traces(trace_id)"
            )
            conn.commit()

    def record(self, trace: ForecastEnsembleTrace) -> ForecastEnsembleTrace:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO ensemble_traces
                    (trace_id, symbol, horizon, model_ids,
                     ensemble_snapshot_version, ensemble_fingerprint, members,
                     reconciled, reasons, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    trace.trace_id,
                    trace.symbol,
                    trace.horizon,
                    json.dumps(list(trace.model_ids)),
                    trace.ensemble_snapshot_version,
                    trace.ensemble_fingerprint,
                    json.dumps([dict(m) for m in trace.members]),
                    1 if trace.reconciled else 0,
                    json.dumps(list(trace.reasons)),
                    trace.created_at,
                ),
            )
            conn.commit()
        return trace

    def history(self, trace_id: str | None = None) -> list[ForecastEnsembleTrace]:
        with self._connect() as conn:
            if trace_id is None:
                rows = conn.execute(
                    "SELECT * FROM ensemble_traces ORDER BY id ASC"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM ensemble_traces WHERE trace_id = ? "
                    "ORDER BY id ASC",
                    (trace_id,),
                ).fetchall()
        return [self._from_row(r) for r in rows]

    @staticmethod
    def _from_row(row: sqlite3.Row) -> ForecastEnsembleTrace:
        return ForecastEnsembleTrace(
            trace_id=row["trace_id"],
            symbol=row["symbol"],
            horizon=int(row["horizon"]),
            model_ids=tuple(json.loads(row["model_ids"])),
            ensemble_snapshot_version=row["ensemble_snapshot_version"],
            ensemble_fingerprint=row["ensemble_fingerprint"],
            members=tuple(dict(m) for m in json.loads(row["members"])),
            reconciled=bool(row["reconciled"]),
            reasons=tuple(json.loads(row["reasons"])),
            created_at=row["created_at"],
        )
