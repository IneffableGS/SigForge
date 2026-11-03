from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


_SCHEMA = """
CREATE TABLE IF NOT EXISTS evaluation_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    trace_id TEXT NOT NULL,
    symbol TEXT NOT NULL,
    kind TEXT NOT NULL,
    regime TEXT DEFAULT '',
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_eval_trace ON evaluation_entries(trace_id);
CREATE INDEX IF NOT EXISTS idx_eval_kind ON evaluation_entries(kind);
"""


class EvaluationLedger:
    """Unified evolution layer ledger for forecast, signal, and trade outcome records."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.executescript(_SCHEMA)

    @property
    def db_path(self) -> Path:
        return self._path

    def append(
        self,
        *,
        trace_id: str,
        symbol: str,
        kind: str,
        payload: dict,
        regime: str = "",
    ) -> int:
        now = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            cur = conn.execute(
                """
                INSERT INTO evaluation_entries (trace_id, symbol, kind, regime, payload, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (trace_id, symbol, kind, regime, json.dumps(payload, ensure_ascii=False), now),
            )
            return int(cur.lastrowid)

    def by_trace(self, trace_id: str) -> list[dict]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                "SELECT kind, regime, payload, created_at FROM evaluation_entries WHERE trace_id = ? ORDER BY id",
                (trace_id,),
            ).fetchall()
        out: list[dict] = []
        for kind, regime, payload, created_at in rows:
            out.append(
                {
                    "kind": kind,
                    "regime": regime,
                    "payload": json.loads(payload),
                    "created_at": created_at,
                }
            )
        return out

    def by_kind(self, kind: str) -> list[dict]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                "SELECT id, trace_id, symbol, kind, regime, payload, created_at "
                "FROM evaluation_entries WHERE kind = ? ORDER BY id",
                (kind,),
            ).fetchall()
        out: list[dict] = []
        for id_, trace_id, symbol, kind_, regime, payload, created_at in rows:
            out.append(
                {
                    "id": id_,
                    "trace_id": trace_id,
                    "symbol": symbol,
                    "kind": kind_,
                    "regime": regime,
                    "payload": json.loads(payload),
                    "created_at": created_at,
                }
            )
        return out

    def count(self, kind: str | None = None) -> int:
        with sqlite3.connect(self._path) as conn:
            if kind:
                row = conn.execute(
                    "SELECT COUNT(*) FROM evaluation_entries WHERE kind = ?",
                    (kind,),
                ).fetchone()
            else:
                row = conn.execute("SELECT COUNT(*) FROM evaluation_entries").fetchone()
        return int(row[0]) if row else 0
