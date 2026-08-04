# src/sigforge/layer7_evolution/alpha/cycle_ledger.py
"""B4 Cycle Ledger (ADR-0504 BC-1): append-only cycle governance facts.

The global cycle cursor is the B4 truth source (BF-1 "global cycle cursor
owned by B4"): each `sf alpha cycle advance` decision is appended here as a
CycleEvent, and the cursor is DERIVED from the latest ADVANCED event.

Principles (ADR-0504 / B4 Issue Breakdown I2):
- Append-only: events are never mutated or deleted (no UPDATE / DELETE
  channel). BLOCKED re-runs are allowed and each re-run leaves a trace.
- Cursor = latest ADVANCED event by rowid; BLOCKED never advances it.
- Controlled vocabulary: status in {ADVANCED, BLOCKED}; cycle_id reuses the
  B3C-<n> format (validated at write time).
- Lazy-load zero side effects (plan decision 5, DraftStore 同型): the
  constructor only holds the path; reads on a missing file return empty
  WITHOUT creating it; append is the only write that creates the db file
  (--dry-run therefore never produces alpha_cycle.db).
"""
from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

CYCLE_STATUS_ADVANCED = "ADVANCED"
CYCLE_STATUS_BLOCKED = "BLOCKED"
CYCLE_STATUSES = frozenset({CYCLE_STATUS_ADVANCED, CYCLE_STATUS_BLOCKED})

_SCHEMA = """
CREATE TABLE IF NOT EXISTS cycle_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    cycle_id TEXT NOT NULL,
    cycle_start TEXT,
    boundary TEXT,
    status TEXT NOT NULL,
    assertions TEXT NOT NULL DEFAULT '{}',
    advanced_at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_cycle_events_status ON cycle_events(status, id);
"""


@dataclass(frozen=True)
class CycleEvent:
    """One append-only cycle governance fact (ADR-0504 BC-2 / S2 schema).

    cycle_start: input boundary carried from the operator (previous ADVANCED
        boundary, or None for the first cycle).
    boundary: output boundary derived from the Ledger projection after A-D
        assertions (persisted boundary priority, BC-5).
    assertions: JSON-serializable dict of the M5 A-D assertion outcomes that
        produced this decision.
    advanced_at: event timestamp (defaults to now UTC).
    id: sqlite rowid, assigned on append.
    """

    cycle_id: str
    status: str
    cycle_start: str | None = None
    boundary: str | None = None
    assertions: dict = field(default_factory=dict)
    advanced_at: str = field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    id: int | None = None


class CycleLedger:
    """Append-only SQLite store of CycleEvents (lazy-load zero side effects)."""

    def __init__(self, db_path: str | Path = "alpha_cycle.db") -> None:
        self._path = Path(db_path)
        self._conn: sqlite3.Connection | None = None

    @property
    def path(self) -> Path:
        return self._path

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "CycleLedger":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self.close()
        except Exception:
            pass

    # -- lazy connection ------------------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        if self._conn is None:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(str(self._path))
            with self._conn:
                self._conn.executescript(_SCHEMA)
        return self._conn

    # -- append-only write ----------------------------------------------------

    def append(self, event: CycleEvent) -> int:
        """Append one event; returns its rowid. Raises ValueError on invalid schema."""
        self._validate(event)
        conn = self._connect()
        with conn:
            cur = conn.execute(
                """INSERT INTO cycle_events
                   (cycle_id, cycle_start, boundary, status, assertions, advanced_at)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    event.cycle_id,
                    event.cycle_start,
                    event.boundary,
                    event.status,
                    json.dumps(event.assertions, sort_keys=True),
                    event.advanced_at,
                ),
            )
            return int(cur.lastrowid)

    # -- read side ------------------------------------------------------------

    def events(self) -> list[CycleEvent]:
        """All events, oldest first. Missing db -> [] (no file created)."""
        if self._conn is None and not self._path.exists():
            return []
        conn = self._connect()
        with conn:
            rows = conn.execute(
                "SELECT id, cycle_id, cycle_start, boundary, status, assertions, advanced_at"
                " FROM cycle_events ORDER BY id ASC"
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def count(self) -> int:
        if self._conn is None and not self._path.exists():
            return 0
        conn = self._connect()
        with conn:
            return int(conn.execute("SELECT COUNT(*) FROM cycle_events").fetchone()[0])

    def cursor(self) -> str | None:
        """Latest ADVANCED cycle_id; None when no ADVANCED event exists."""
        if self._conn is None and not self._path.exists():
            return None
        conn = self._connect()
        with conn:
            row = conn.execute(
                "SELECT cycle_id FROM cycle_events WHERE status = ? ORDER BY id DESC LIMIT 1",
                (CYCLE_STATUS_ADVANCED,),
            ).fetchone()
        return row[0] if row else None

    def latest_by_status(self, status: str) -> CycleEvent | None:
        """Most recent event of the given status, or None when absent."""
        if self._conn is None and not self._path.exists():
            return None
        conn = self._connect()
        with conn:
            row = conn.execute(
                "SELECT id, cycle_id, cycle_start, boundary, status, assertions, advanced_at"
                " FROM cycle_events WHERE status = ? ORDER BY id DESC LIMIT 1",
                (status,),
            ).fetchone()
        return self._row_to_event(row) if row else None

    # -- validation -----------------------------------------------------------

    def _validate(self, event: CycleEvent) -> None:
        from sigforge.layer7_evolution.alpha.experiment import validate_cycle_id

        validate_cycle_id(event.cycle_id)  # B3C-<n>, n >= 1 (shared rule, no drift)
        if event.status not in CYCLE_STATUSES:
            raise ValueError(
                f"invalid status {event.status!r}; must be one of {sorted(CYCLE_STATUSES)}"
            )
        if not event.advanced_at:
            raise ValueError("advanced_at is required")

    @staticmethod
    def _row_to_event(row) -> CycleEvent:
        _id, cycle_id, cycle_start, boundary, status, assertions, advanced_at = row
        return CycleEvent(
            id=_id,
            cycle_id=cycle_id,
            cycle_start=cycle_start,
            boundary=boundary,
            status=status,
            assertions=json.loads(assertions) if assertions else {},
            advanced_at=advanced_at,
        )
