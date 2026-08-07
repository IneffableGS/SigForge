"""Intent Submission Ledger 鈥?persistent, atomic single-flight guard.

Safety property:
    same intent_id 鈫?at most one execution submission
    (concurrent confirmation / retry / restart / replay converge to the same
    guarantee because the ledger is the persisted source of truth).

State machine (minimal safe set):
    RESERVED    -- claim won; submission in progress
    SUBMITTING  -- handoff to OMS / bridge started
    SUBMITTED   -- execution accepted / enqueued (terminal for duplicates)
    UNKNOWN     -- outcome unknown (exchange timeout / lost response)
    FAILED      -- confirmed not executed (safe to retry)

Transitions:
    RESERVED -> SUBMITTING -> SUBMITTED
    RESERVED/SUBMITTING -> UNKNOWN        (timeout / lost response)
    RESERVED/SUBMITTING -> FAILED         (hard reject before submission)
    UNKNOWN -> SUBMITTED | FAILED         (via reconciliation)
    FAILED -> RESERVED                    (retry after confirmed no-exec)

The ledger deliberately does NOT decide whether a retry is safe; the caller
must reconcile UNKNOWN against the venue before retrying.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import StrEnum
from pathlib import Path
from typing import Any


class SubmissionState(StrEnum):
    RESERVED = "reserved"
    SUBMITTING = "submitting"
    SUBMITTED = "submitted"
    UNKNOWN = "unknown"
    FAILED = "failed"


_IN_FLIGHT = (SubmissionState.RESERVED, SubmissionState.SUBMITTING)
_LEGAL_STATES = tuple(s.value for s in SubmissionState)


@dataclass(frozen=True)
class SubmissionEntry:
    intent_id: str
    state: SubmissionState
    client_order_id: str | None = None
    exchange_order_id: str | None = None
    reason: str | None = None
    created_at: str | None = None
    updated_at: str | None = None

    @classmethod
    def from_row(cls, row: sqlite3.Row) -> "SubmissionEntry":
        return cls(
            intent_id=str(row["intent_id"]),
            state=SubmissionState(str(row["state"])),
            client_order_id=row["client_order_id"],
            exchange_order_id=row["exchange_order_id"],
            reason=row["reason"],
            created_at=row["created_at"],
            updated_at=row["updated_at"],
        )


_SCHEMA = """
CREATE TABLE IF NOT EXISTS intent_submissions (
    intent_id TEXT PRIMARY KEY,
    state TEXT NOT NULL CHECK (state IN ('reserved','submitting','submitted','unknown','failed')),
    client_order_id TEXT,
    exchange_order_id TEXT,
    reason TEXT,
    result_json TEXT,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class IntentSubmissionLedger:
    """SQLite-backed intent submission ledger (one row per intent_id)."""

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=5.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            conn.execute("PRAGMA journal_mode=WAL").fetchone()
        except sqlite3.OperationalError:
            pass  # read-only/immutable filesystem: fall back to default journal
        return conn

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def claim(self, intent: Any) -> bool:
        """Atomically claim the intent for submission.

        Returns True only for the winner (first claim or retry from a
        confirmed FAILED state). Duplicate claims return False; the caller
        must not proceed to execution.
        """
        now = self._now()
        with self._connect() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO intent_submissions "
                "(intent_id, state, created_at, updated_at) VALUES (?,?,?,?)",
                (intent.intent_id, SubmissionState.RESERVED.value, now, now),
            )
            if cur.rowcount == 1:
                return True
            # Retry from confirmed FAILED (reconciliation said no execution).
            cur = conn.execute(
                "UPDATE intent_submissions SET state=?, updated_at=?, reason=NULL "
                "WHERE intent_id=? AND state=?",
                (SubmissionState.RESERVED.value, now, intent.intent_id, SubmissionState.FAILED.value),
            )
            return cur.rowcount == 1

    def claim_entry(self, intent: Any) -> SubmissionEntry | None:
        """Return the current ledger entry for an intent (read-only)."""
        return self.get(intent.intent_id)

    def get(self, intent_id: str) -> SubmissionEntry | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM intent_submissions WHERE intent_id = ?",
                (intent_id,),
            ).fetchone()
        return SubmissionEntry.from_row(row) if row is not None else None

    def mark_submitting(self, intent_id: str) -> bool:
        return self._transition(
            intent_id,
            SubmissionState.SUBMITTING,
            allow_from=_IN_FLIGHT,
        )

    def mark_submitted(
        self,
        intent_id: str,
        *,
        client_order_id: str | None = None,
        exchange_order_id: str | None = None,
        result_json: str | None = None,
    ) -> bool:
        return self._transition(
            intent_id,
            SubmissionState.SUBMITTED,
            allow_from=(SubmissionState.RESERVED, SubmissionState.SUBMITTING, SubmissionState.UNKNOWN),
            client_order_id=client_order_id,
            exchange_order_id=exchange_order_id,
            result_json=result_json,
        )

    def mark_unknown(self, intent_id: str, *, reason: str = "unknown outcome") -> bool:
        return self._transition(
            intent_id,
            SubmissionState.UNKNOWN,
            allow_from=_IN_FLIGHT,
            reason=reason,
        )

    def mark_failed(self, intent_id: str, *, reason: str = "submission failed") -> bool:
        return self._transition(
            intent_id,
            SubmissionState.FAILED,
            allow_from=_IN_FLIGHT,
            reason=reason,
        )

    def resolve_unknown(
        self,
        intent_id: str,
        *,
        executed: bool,
        exchange_order_id: str | None = None,
        client_order_id: str | None = None,
        reason: str | None = None,
    ) -> bool:
        """Resolve an UNKNOWN outcome after venue reconciliation.

        executed=True 鈫?SUBMITTED (retry forbidden)
        executed=False 鈫?FAILED (retry allowed)
        """
        target = (
            SubmissionState.SUBMITTED if executed else SubmissionState.FAILED
        )
        reason = reason or ("executed per venue" if executed else "not executed per venue")
        return self._transition(
            intent_id,
            target,
            allow_from=(SubmissionState.UNKNOWN,),
            exchange_order_id=exchange_order_id,
            client_order_id=client_order_id,
            reason=reason,
        )

    def _transition(
        self,
        intent_id: str,
        target: SubmissionState,
        *,
        allow_from: tuple[SubmissionState, ...],
        client_order_id: str | None = None,
        exchange_order_id: str | None = None,
        reason: str | None = None,
        result_json: str | None = None,
    ) -> bool:
        now = self._now()
        in_clause = ",".join(f"'{s.value}'" for s in allow_from)
        with self._connect() as conn:
            cur = conn.execute(
                f"UPDATE intent_submissions "
                "SET state=?, updated_at=?, client_order_id=COALESCE(?, client_order_id), "
                "exchange_order_id=COALESCE(?, exchange_order_id), "
                "reason=COALESCE(?, reason), result_json=COALESCE(?, result_json) "
                f"WHERE intent_id=? AND state IN ({in_clause})",
                (
                    target.value,
                    now,
                    client_order_id,
                    exchange_order_id,
                    reason,
                    result_json,
                    intent_id,
                ),
            )
            return cur.rowcount == 1

    def states(self, state: SubmissionState | None = None) -> list[SubmissionEntry]:
        with self._connect() as conn:
            if state is None:
                rows = conn.execute(
                    "SELECT * FROM intent_submissions ORDER BY created_at"
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM intent_submissions WHERE state = ? ORDER BY created_at",
                    (state.value,),
                ).fetchall()
        return [SubmissionEntry.from_row(r) for r in rows]
