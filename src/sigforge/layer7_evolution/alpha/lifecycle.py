# src/sigforge/layer7_evolution/alpha/lifecycle.py
"""Hypothesis Lifecycle Ledger (ADR-EP1 #5 / AD-5, Architecture Freeze A2 v0.1).

The Lifecycle Ledger is the source of truth for AlphaHypothesis lifecycle
facts. The HypothesisRegistry is a runtime projection (cache) over it, and
Alpha Memory will be a read-side projection over it.

- Append-only: events are never mutated or deleted.
- State is derived by replay (Event Ledger -> Current State).
- Every status transition carries a standardized reason.primary.
- reason.primary uses a controlled vocabulary (single point of definition).

Creation events (from_status="") are the one exception that may carry an
empty reason.primary (initial registration is not a verdict).

Implementation note: a single persistent sqlite3 connection is held for the
ledger's lifetime (required for :memory: databases, which are otherwise a
fresh empty DB per connection). Call close() when done with a file-backed
ledger to release the Windows file lock.
"""
from __future__ import annotations

import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

# Mirrors HypothesisStatus in hypothesis_registry.py (drift-guarded by tests).
_STATUS_VALUES = frozenset(
    {"backlog", "validating", "passed", "shadow", "small_capital", "production", "killed"}
)

# Controlled vocabulary for reason.primary (single point of definition).
# GATE_PASSED was added at P1 build time to cover verdict-driven positive
# transitions (open parameter: final vocabulary fixed at plan stage).
REASON_PRIMARY_CODES = frozenset(
    {
        "IC_BELOW_RANGE",
        "KILL_RATIO",
        "SAMPLE_INSUFFICIENT",
        "REGIME_MISMATCH",
        "DECAY",
        "DATA_UNAVAILABLE",
        "HUMAN_OVERRIDE",
        "EXTENDS_PRIOR",
        "GATE_PASSED",
    }
)

_SCHEMA = """
CREATE TABLE IF NOT EXISTS lifecycle_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    hypothesis_id TEXT NOT NULL,
    from_status TEXT NOT NULL,
    to_status TEXT NOT NULL,
    reason_primary TEXT NOT NULL,
    evidence TEXT NOT NULL DEFAULT '',
    timestamp TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_lifecycle_hypothesis ON lifecycle_events(hypothesis_id, id);
"""


@dataclass(frozen=True)
class TransitionReason:
    """Standardized reason attached to every lifecycle transition."""

    primary: str
    evidence: str = ""


@dataclass(frozen=True)
class HypothesisTransitionEvent:
    """An append-only lifecycle fact: hypothesis moved from -> to with a reason."""

    hypothesis_id: str
    from_status: str
    to_status: str
    reason: TransitionReason
    timestamp: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class LifecycleLedger:
    """Append-only SQLite store of HypothesisTransitionEvents."""

    def __init__(self, db_path: str | Path = ":memory:") -> None:
        self._path = str(db_path)
        if self._path != ":memory:":
            Path(self._path).parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(self._path)
        with self._conn:
            self._conn.executescript(_SCHEMA)

    @property
    def path(self) -> str:
        return self._path

    def close(self) -> None:
        self._conn.close()

    def __enter__(self) -> "LifecycleLedger":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def __del__(self) -> None:
        try:
            self._conn.close()
        except Exception:
            pass

    def append(self, event: HypothesisTransitionEvent) -> int:
        """Append one event; returns its event_id. Raises ValueError on invalid schema."""
        self._validate(event)
        with self._conn:
            cur = self._conn.execute(
                """INSERT INTO lifecycle_events
                   (hypothesis_id, from_status, to_status, reason_primary, evidence, timestamp)
                   VALUES (?, ?, ?, ?, ?, ?)""",
                (
                    event.hypothesis_id,
                    event.from_status,
                    event.to_status,
                    event.reason.primary,
                    event.reason.evidence,
                    event.timestamp,
                ),
            )
            return int(cur.lastrowid)

    def events(
        self,
        hypothesis_id: str | None = None,
        *,
        limit: int | None = None,
    ) -> list[HypothesisTransitionEvent]:
        """Read events, oldest first. Optionally filtered by hypothesis_id."""
        query = (
            "SELECT id, hypothesis_id, from_status, to_status, reason_primary, evidence, timestamp"
            " FROM lifecycle_events"
        )
        params: list = []
        if hypothesis_id is not None:
            query += " WHERE hypothesis_id = ?"
            params.append(hypothesis_id)
        query += " ORDER BY id ASC"
        if limit is not None:
            query += " LIMIT ?"
            params.append(limit)
        with self._conn:
            rows = self._conn.execute(query, params).fetchall()
        return [self._row_to_event(row) for row in rows]

    def replay(self) -> dict[str, str]:
        """Latest to_status per hypothesis_id (event-sourced current state)."""
        with self._conn:
            rows = self._conn.execute(
                """SELECT hypothesis_id, to_status FROM lifecycle_events e
                   WHERE id = (SELECT MAX(id) FROM lifecycle_events e2
                               WHERE e2.hypothesis_id = e.hypothesis_id)"""
            ).fetchall()
        return {hyp: status for hyp, status in rows}

    def latest_status(self, hypothesis_id: str) -> str | None:
        """Most recent to_status for one hypothesis, or None if no events."""
        with self._conn:
            row = self._conn.execute(
                "SELECT to_status FROM lifecycle_events"
                " WHERE hypothesis_id = ? ORDER BY id DESC LIMIT 1",
                (hypothesis_id,),
            ).fetchone()
        return row[0] if row else None

    def count(self) -> int:
        with self._conn:
            return int(self._conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0])

    def _validate(self, event: HypothesisTransitionEvent) -> None:
        if not event.hypothesis_id:
            raise ValueError("hypothesis_id is required")
        if event.to_status not in _STATUS_VALUES:
            raise ValueError(f"invalid to_status: {event.to_status!r}")
        if event.from_status not in _STATUS_VALUES | {""}:
            raise ValueError(f"invalid from_status: {event.from_status!r}")
        is_creation = event.from_status == ""
        if event.reason.primary not in REASON_PRIMARY_CODES and not (is_creation and event.reason.primary == ""):
            raise ValueError(f"unknown reason.primary: {event.reason.primary!r}")
        if not event.timestamp:
            raise ValueError("timestamp is required")

    @staticmethod
    def _row_to_event(row) -> HypothesisTransitionEvent:
        _id, hypothesis_id, from_status, to_status, reason_primary, evidence, timestamp = row
        return HypothesisTransitionEvent(
            hypothesis_id=hypothesis_id,
            from_status=from_status,
            to_status=to_status,
            reason=TransitionReason(primary=reason_primary, evidence=evidence),
            timestamp=timestamp,
        )
