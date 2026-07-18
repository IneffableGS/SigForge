"""Ledger v0 = 决策-执行段最小投影（Intent→Order/Outcome）；认知全链属后续增量（R-P2-3）."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


_SCHEMA = """
CREATE TABLE IF NOT EXISTS decision_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correlation_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    ref_id TEXT,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dl_corr ON decision_ledger(correlation_id);
"""


class DecisionLedger:
    """Append-only projection of the decision-to-execution chain."""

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
        correlation_id: str,
        stage: str,
        payload: dict,
        ref_id: str | None = None,
    ) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO decision_ledger
                    (correlation_id, stage, ref_id, payload, created_at)
                VALUES (?, ?, ?, ?, ?)
                """,
                (
                    correlation_id,
                    stage,
                    ref_id,
                    json.dumps(payload, ensure_ascii=False),
                    created_at,
                ),
            )
            return int(cursor.lastrowid)

    def get_chain(self, correlation_id: str) -> list[dict]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT id, correlation_id, stage, ref_id, payload, created_at
                FROM decision_ledger
                WHERE correlation_id = ?
                ORDER BY id
                """,
                (correlation_id,),
            ).fetchall()
        return [
            {
                "id": row[0],
                "correlation_id": row[1],
                "stage": row[2],
                "ref_id": row[3],
                "payload": json.loads(row[4]),
                "created_at": row[5],
            }
            for row in rows
        ]
