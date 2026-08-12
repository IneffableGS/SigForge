from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from sigforge.core.events.base import Event
from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.sqlite import connect


@dataclass(frozen=True, slots=True)
class EventQuery:
    correlation_id: str | None = None
    trace_id: str | None = None
    aggregate_type: str | None = None
    aggregate_id: str | None = None
    time_range: tuple[datetime, datetime] | None = None
    event_types: tuple[str, ...] | None = None
    after_sequence: int | None = None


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


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _utc_iso(dt: datetime) -> str:
    return _ensure_utc(dt).isoformat()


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
        conn = connect(self._path)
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
                    _utc_iso(timestamp),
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

    async def read(self, query: EventQuery) -> list[EventEnvelope]:
        if (
            query.correlation_id is not None
            and query.trace_id is not None
            and query.correlation_id != query.trace_id
        ):
            raise ValueError("correlation_id and trace_id aliases must match")
        if (query.aggregate_type is None) != (query.aggregate_id is None):
            raise ValueError("aggregate_type and aggregate_id must be provided together")
        if query.event_types == ():
            return []

        conditions: list[str] = []
        parameters: list[object] = []
        correlation_id = query.correlation_id or query.trace_id
        if correlation_id is not None:
            conditions.append("(correlation_id = ? OR trace_id = ?)")
            parameters.extend((correlation_id, correlation_id))
        if query.aggregate_type is not None:
            conditions.append("aggregate_type = ? AND aggregate_id = ?")
            parameters.extend((query.aggregate_type, query.aggregate_id))
        time_range_utc: tuple[datetime, datetime] | None = None
        if query.time_range is not None:
            start, end = query.time_range
            time_range_utc = (_ensure_utc(start), _ensure_utc(end))
        if query.event_types is not None:
            placeholders = ", ".join("?" for _ in query.event_types)
            conditions.append(f"event_type IN ({placeholders})")
            parameters.extend(query.event_types)
        if query.after_sequence is not None:
            conditions.append("sequence > ?")
            parameters.append(query.after_sequence)

        sql = "SELECT * FROM event_store"
        if conditions:
            sql += " WHERE " + " AND ".join(f"({condition})" for condition in conditions)
        if query.aggregate_type is not None:
            sql += " ORDER BY sequence, rowid"
        elif time_range_utc is None:
            sql += " ORDER BY timestamp, rowid"

        with self._connect() as conn:
            rows = conn.execute(sql, parameters).fetchall()

        envelopes = [
            EventEnvelope(
                event_id=row["event_id"],
                event_type=row["event_type"],
                occurred_at=_ensure_utc(datetime.fromisoformat(row["timestamp"])),
                correlation_id=row["correlation_id"] or row["trace_id"],
                causation_id=row["causation_id"],
                producer=row["source"],
                plane=row["plane"],
                schema_version=row["schema_version"] or "legacy",
                aggregate_type=row["aggregate_type"],
                aggregate_id=row["aggregate_id"],
                sequence=row["sequence"],
                payload=json.loads(row["payload"]),
                payload_ref=(
                    json.loads(row["payload_ref"])
                    if row["payload_ref"] is not None
                    else None
                ),
            )
            for row in rows
        ]

        if time_range_utc is not None:
            start_utc, end_utc = time_range_utc
            envelopes = [
                envelope
                for envelope in envelopes
                if start_utc <= envelope.occurred_at <= end_utc
            ]
            if query.aggregate_type is None:
                envelopes.sort(key=lambda envelope: (envelope.occurred_at, envelope.event_id))

        return envelopes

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
