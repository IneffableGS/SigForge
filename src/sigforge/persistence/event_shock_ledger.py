"""EventShock point-in-time ledger (Node 4).

Stores the EventShockVerdict contract per decision trace so replay / claims
can read the exact point-in-time event verdict (never recomputed from current
news). Additive table; no relation to regime labels.
"""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_shock (
    ts TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    verdict_json TEXT NOT NULL,
    evidence_refs TEXT NOT NULL,
    contract_version TEXT NOT NULL DEFAULT 'event_shock_v1',
    PRIMARY KEY (trace_id)
);
"""


class EventShockLedger:
    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        with self._connect() as conn:
            conn.execute(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        return sqlite3.connect(self._path)

    def record(
        self,
        *,
        trace_id: str,
        symbol: str,
        verdict: dict[str, Any],
        ts: str,
    ) -> None:
        evidence = verdict.get("evidence") or []
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO event_shock
                  (ts, trace_id, symbol, verdict_json, evidence_refs, contract_version)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    ts,
                    trace_id,
                    symbol,
                    json.dumps(verdict, ensure_ascii=False, sort_keys=True),
                    json.dumps(list(evidence), ensure_ascii=False),
                    verdict.get("version", "event_shock_v1"),
                ),
            )

    def read(self, trace_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT verdict_json, evidence_refs, ts, symbol FROM event_shock WHERE trace_id=?",
                (trace_id,),
            ).fetchone()
        if row is None:
            return None
        verdict, evidence, ts, symbol = row
        data = json.loads(verdict)
        data["evidence"] = json.loads(evidence)
        data["_ledger_ts"] = ts
        data["_ledger_symbol"] = symbol
        return data

    def latest(self, symbol: str, limit: int = 5) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT verdict_json, evidence_refs, ts, trace_id FROM event_shock
                WHERE symbol=? ORDER BY ts DESC LIMIT ?
                """,
                (symbol, int(limit)),
            ).fetchall()
        out = []
        for verdict, evidence, ts, trace_id in rows:
            data = json.loads(verdict)
            data["evidence"] = json.loads(evidence)
            data["_ledger_ts"] = ts
            data["_ledger_trace_id"] = trace_id
            out.append(data)
        return out
