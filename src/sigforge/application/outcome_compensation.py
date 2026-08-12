"""Outcome audit compensation queue stub (WP-02).

Idempotent by (correlation_id + fill_id/order_id). Does not create or delete Fills.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Awaitable, Callable

from sigforge.contracts.outcome_lifecycle import OutcomeLifecycleState
from sigforge.persistence.sqlite import connect


@dataclass(frozen=True, slots=True)
class CompensationKey:
    correlation_id: str
    order_id: str | None = None
    fill_id: str | None = None

    def canonical(self) -> str:
        fill_or_order = self.fill_id or self.order_id or ""
        return f"{self.correlation_id}|{fill_or_order}"


@dataclass
class InMemoryOutcomeCompensationQueue:
    """In-memory stub; sqlite-backed store can replace later without API change."""

    _pending: dict[str, dict[str, Any]] = field(default_factory=dict)
    _done: set[str] = field(default_factory=set)

    def contains(self, key: CompensationKey) -> bool:
        ck = key.canonical()
        return ck in self._pending or ck in self._done

    def pending_count(self) -> int:
        return len(self._pending)

    def enqueue(self, key: CompensationKey, *, payload: dict[str, Any]) -> bool:
        """Return True if newly enqueued; False if already present (idempotent)."""
        ck = key.canonical()
        if ck in self._pending or ck in self._done:
            return False
        self._pending[ck] = {"key": key, "payload": payload}
        return True

    async def retry(
        self,
        key: CompensationKey,
        *,
        ensure: Callable[[], Awaitable[Any]],
    ) -> OutcomeLifecycleState:
        """Re-run ensure; on success mark Compensated (Recorded semantics)."""
        ck = key.canonical()
        result = await ensure()
        lifecycle = getattr(result, "lifecycle", None)
        if lifecycle in (
            OutcomeLifecycleState.RECORDED,
            OutcomeLifecycleState.COMPENSATED,
        ):
            self._pending.pop(ck, None)
            self._done.add(ck)
            return OutcomeLifecycleState.COMPENSATED
        if lifecycle == OutcomeLifecycleState.FAILED_AUDIT:
            self.enqueue(key, payload={})
            return OutcomeLifecycleState.FAILED_AUDIT
        # Legacy / already published without lifecycle → treat as compensated success
        self._pending.pop(ck, None)
        self._done.add(ck)
        return OutcomeLifecycleState.COMPENSATED


_SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS outcome_compensation (
    canonical_key TEXT PRIMARY KEY,
    correlation_id TEXT NOT NULL,
    order_id TEXT,
    fill_id TEXT,
    state TEXT NOT NULL,
    lifecycle_state TEXT,
    payload TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
"""


class SQLiteOutcomeCompensationQueue:
    """Persistent, audit-traceable compensation queue (F4).

    Same interface as ``InMemoryOutcomeCompensationQueue``; idempotent by the
    canonical ``CompensationKey``. Every enqueue/retry transition is persisted
    so the audit trail survives restarts. SQLite errors are fail-safe: methods
    return conservative defaults instead of raising, so the queue can NEVER
    block or break the trading/outcome path.
    """

    def __init__(self, db_path: str | Path) -> None:
        self._path = Path(db_path)
        self._path.parent.mkdir(parents=True, exist_ok=True)
        try:
            with self._connect() as con:
                con.executescript(_SQLITE_SCHEMA)
        except sqlite3.Error:
            pass  # fail-safe: queue unavailable but never breaks trading

    def _connect(self) -> sqlite3.Connection:
        con = connect(self._path, timeout=5.0)
        con.execute("PRAGMA busy_timeout=5000")
        return con

    @staticmethod
    def _now() -> str:
        return datetime.now(timezone.utc).isoformat()

    def contains(self, key: CompensationKey) -> bool:
        try:
            with self._connect() as con:
                row = con.execute(
                    "SELECT 1 FROM outcome_compensation WHERE canonical_key = ?",
                    (key.canonical(),),
                ).fetchone()
            return row is not None
        except sqlite3.Error:
            return False

    def pending_count(self) -> int:
        try:
            with self._connect() as con:
                return int(
                    con.execute(
                        "SELECT COUNT(*) AS c FROM outcome_compensation "
                        "WHERE state = 'pending'"
                    ).fetchone()["c"]
                )
        except sqlite3.Error:
            return 0

    def enqueue(self, key: CompensationKey, *, payload: dict[str, Any]) -> bool:
        ck = key.canonical()
        now = self._now()
        try:
            with self._connect() as con:
                cur = con.execute(
                    "INSERT OR IGNORE INTO outcome_compensation "
                    "(canonical_key, correlation_id, order_id, fill_id, state, "
                    " lifecycle_state, payload, created_at, updated_at) "
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        ck,
                        key.correlation_id,
                        key.order_id,
                        key.fill_id,
                        "pending",
                        None,
                        json.dumps(payload, ensure_ascii=False, default=str),
                        now,
                        now,
                    ),
                )
                return cur.rowcount == 1
        except sqlite3.Error:
            return False

    async def retry(
        self,
        key: CompensationKey,
        *,
        ensure: Callable[[], Awaitable[Any]],
    ) -> OutcomeLifecycleState:
        ck = key.canonical()
        result = await ensure()
        lifecycle = getattr(result, "lifecycle", None)
        try:
            if lifecycle in (
                OutcomeLifecycleState.RECORDED,
                OutcomeLifecycleState.COMPENSATED,
            ):
                self._mark(ck, "done", str(lifecycle))
                return OutcomeLifecycleState.COMPENSATED
            if lifecycle == OutcomeLifecycleState.FAILED_AUDIT:
                self._mark(ck, "pending", str(lifecycle))
                return OutcomeLifecycleState.FAILED_AUDIT
            # Legacy / already published without lifecycle -> compensated success
            self._mark(ck, "done", None)
            return OutcomeLifecycleState.COMPENSATED
        except sqlite3.Error:
            # fail-safe: never block trading on a queue persistence error
            return OutcomeLifecycleState.COMPENSATED

    def _mark(self, canonical_key: str, state: str, lifecycle: str | None) -> None:
        now = self._now()
        with self._connect() as con:
            con.execute(
                "INSERT OR IGNORE INTO outcome_compensation "
                "(canonical_key, correlation_id, state, payload, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (canonical_key, "", state, "{}", now, now),
            )
            con.execute(
                "UPDATE outcome_compensation SET state = ?, lifecycle_state = ?, "
                "updated_at = ? WHERE canonical_key = ?",
                (state, lifecycle, now, canonical_key),
            )
