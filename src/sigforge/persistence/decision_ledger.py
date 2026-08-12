"""Ledger v0 = 决策-执行段最小投影（Intent→Order/Outcome）；认知全链属后续增量（R-P2-3）."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path


_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS decision_ledger (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    correlation_id TEXT NOT NULL,
    stage TEXT NOT NULL,
    ref_id TEXT,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL,
    event_id TEXT
);
"""

_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_dl_corr ON decision_ledger(correlation_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_dl_event_id
    ON decision_ledger(event_id)
    WHERE event_id IS NOT NULL;
"""


class DecisionLedger:
    """Append-only projection of the decision-to-execution chain."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(self._path) as conn:
            conn.execute(_CREATE_TABLE)
            existing = {
                row[1] for row in conn.execute("PRAGMA table_info(decision_ledger)").fetchall()
            }
            if "event_id" not in existing:
                conn.execute("ALTER TABLE decision_ledger ADD COLUMN event_id TEXT")
            conn.executescript(_INDEXES)

    @property
    def db_path(self) -> Path:
        return self._path

    def has_event_id(self, event_id: str) -> bool:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                "SELECT 1 FROM decision_ledger WHERE event_id = ? LIMIT 1",
                (event_id,),
            ).fetchone()
        return row is not None

    def has_stage(self, correlation_id: str, stage: str) -> bool:
        with sqlite3.connect(self._path) as conn:
            row = conn.execute(
                """
                SELECT 1 FROM decision_ledger
                WHERE correlation_id = ? AND stage = ?
                LIMIT 1
                """,
                (correlation_id, stage),
            ).fetchone()
        return row is not None

    def append(
        self,
        *,
        correlation_id: str,
        stage: str,
        payload: dict,
        ref_id: str | None = None,
        event_id: str | None = None,
    ) -> int:
        created_at = datetime.now(timezone.utc).isoformat()
        with sqlite3.connect(self._path) as conn:
            cursor = conn.execute(
                """
                INSERT INTO decision_ledger
                    (correlation_id, stage, ref_id, payload, created_at, event_id)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    correlation_id,
                    stage,
                    ref_id,
                    json.dumps(payload, ensure_ascii=False),
                    created_at,
                    event_id,
                ),
            )
            return int(cursor.lastrowid)

    def get_chain(self, correlation_id: str) -> list[dict]:
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT id, correlation_id, stage, ref_id, payload, created_at, event_id
                FROM decision_ledger
                WHERE correlation_id = ?
                ORDER BY id
                """,
                (correlation_id,),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    def latest_by_stage(self, stage: str, limit: int = 1) -> list[dict]:
        """Read-only newest records for a stage (P0-H preflight / evidence)."""
        with sqlite3.connect(self._path) as conn:
            rows = conn.execute(
                """
                SELECT id, correlation_id, stage, ref_id, payload, created_at, event_id
                FROM decision_ledger
                WHERE stage = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (stage, max(1, int(limit))),
            ).fetchall()
        return [self._row_to_dict(r) for r in rows]

    @staticmethod
    def _row_to_dict(row: sqlite3.Row) -> dict:
        return {
            "id": row[0],
            "correlation_id": row[1],
            "stage": row[2],
            "ref_id": row[3],
            "payload": json.loads(row[4]),
            "created_at": row[5],
            "event_id": row[6],
        }
