from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

from sigforge.core.events.base import Event
from sigforge.core.events.envelope import EventEnvelope

_CREATE_TABLE = """
CREATE TABLE IF NOT EXISTS event_store (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    trace_id TEXT NOT NULL,
    source TEXT NOT NULL,
    timestamp TEXT NOT NULL,
    payload TEXT NOT NULL,
    correlation_id TEXT,
    causation_id TEXT,
    schema_version TEXT,
    plane TEXT,
    aggregate_type TEXT,
    aggregate_id TEXT,
    sequence INTEGER,
    payload_ref TEXT
);
"""

_NEW_COLUMNS = {
    "correlation_id": "TEXT",
    "causation_id": "TEXT",
    "schema_version": "TEXT",
    "plane": "TEXT",
    "aggregate_type": "TEXT",
    "aggregate_id": "TEXT",
    "sequence": "INTEGER",
    "payload_ref": "TEXT",
}

_INDEXES = """
CREATE INDEX IF NOT EXISTS idx_event_trace ON event_store(trace_id);
CREATE INDEX IF NOT EXISTS idx_event_correlation ON event_store(correlation_id);
CREATE INDEX IF NOT EXISTS idx_event_aggregate
    ON event_store(aggregate_type, aggregate_id, sequence);
CREATE UNIQUE INDEX IF NOT EXISTS uq_event_aggregate_sequence
    ON event_store(aggregate_type, aggregate_id, sequence)
    WHERE aggregate_type IS NOT NULL
      AND aggregate_id IS NOT NULL
      AND sequence IS NOT NULL;
"""


class SQLiteEventStore:
    """Append-only event log backing EventBus.replay()."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = str(db_path)
        with self._connect() as conn:
            conn.execute(_CREATE_TABLE)
            existing = {
                row["name"] for row in conn.execute("PRAGMA table_info(event_store)").fetchall()
            }
            for name, column_type in _NEW_COLUMNS.items():
                if name not in existing:
                    conn.execute(f"ALTER TABLE event_store ADD COLUMN {name} {column_type}")
            conn.executescript(_INDEXES)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path)
        conn.row_factory = sqlite3.Row
        return conn

    async def append(self, event: Event | EventEnvelope) -> None:
        if isinstance(event, EventEnvelope):
            trace_id = event.correlation_id
            source = event.producer
            timestamp = event.occurred_at
            correlation_id = event.correlation_id
            causation_id = event.causation_id
            schema_version = event.schema_version
            plane = event.plane
            aggregate_type = event.aggregate_type
            aggregate_id = event.aggregate_id
            sequence = event.sequence
            payload_ref = event.payload_ref
        else:
            trace_id = event.trace_id
            source = event.source
            timestamp = event.timestamp
            correlation_id = event.trace_id
            causation_id = None
            schema_version = "legacy"
            plane = None
            aggregate_type = None
            aggregate_id = None
            sequence = None
            payload_ref = None

        with self._connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            if conn.execute(
                "SELECT 1 FROM event_store WHERE event_id = ?", (event.event_id,)
            ).fetchone():
                return

            if aggregate_type is not None and aggregate_id is not None:
                current = conn.execute(
                    """
                    SELECT MAX(sequence) AS sequence
                    FROM event_store
                    WHERE aggregate_type = ? AND aggregate_id = ?
                    """,
                    (aggregate_type, aggregate_id),
                ).fetchone()["sequence"]
                expected = 1 if current is None else current + 1
                if sequence is None:
                    sequence = expected
                elif sequence != expected:
                    raise ValueError(
                        f"sequence must be {expected} for {aggregate_type}/{aggregate_id}"
                    )

            conn.execute(
                "INSERT OR IGNORE INTO event_store "
                "(event_id, event_type, trace_id, source, timestamp, payload, "
                "correlation_id, causation_id, schema_version, plane, "
                "aggregate_type, aggregate_id, sequence, payload_ref) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    event.event_id,
                    str(event.event_type),
                    trace_id,
                    source,
                    timestamp.isoformat(),
                    json.dumps(event.payload),
                    correlation_id,
                    causation_id,
                    schema_version,
                    plane,
                    aggregate_type,
                    aggregate_id,
                    sequence,
                    json.dumps(payload_ref) if payload_ref is not None else None,
                ),
            )

    async def by_trace(self, trace_id: str) -> list[Event]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT event_id, event_type, trace_id, source, timestamp, payload "
                "FROM event_store "
                "WHERE trace_id = ? OR correlation_id = ? "
                "ORDER BY timestamp, rowid",
                (trace_id, trace_id),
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

    async def last_sequence(self, aggregate_type: str, aggregate_id: str) -> int | None:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT MAX(sequence) AS sequence
                FROM event_store
                WHERE aggregate_type = ? AND aggregate_id = ?
                """,
                (aggregate_type, aggregate_id),
            ).fetchone()
        return row["sequence"]
