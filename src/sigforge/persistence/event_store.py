from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from sigforge.core.events.base import Event

_SCHEMA = """
CREATE TABLE IF NOT EXISTS event_store (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    source TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_event_trace ON event_store(trace_id);
"""


class SQLiteEventStore:
    """Append-only event log backing EventBus.replay()."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        return conn

    async def append(self, event: Event) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR IGNORE INTO event_store "
                "(event_id, event_type, trace_id, source, timestamp, payload) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    event.event_id,
                    str(event.event_type),
                    event.trace_id,
                    event.source,
                    event.timestamp.isoformat(),
                    json.dumps(event.payload),
                ),
            )

    async def by_trace(self, trace_id: str) -> list[Event]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT event_id, event_type, trace_id, source, timestamp, payload "
                "FROM event_store WHERE trace_id = ? ORDER BY timestamp, rowid",
                (trace_id,),
            ).fetchall()
        return [
            Event(
                event_id=row["event_id"],
                event_type=row["event_type"],
                trace_id=row["trace_id"],
                source=row["source"],
                timestamp=datetime.fromisoformat(row["timestamp"]),
                payload=json.loads(row["payload"]),
            )
            for row in rows
        ]
