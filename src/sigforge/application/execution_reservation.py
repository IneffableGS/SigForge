"""Durable Execution Reservation — R1-B (approved safety revision plan §1).

Mechanical single-flight for execution: at most one reservation acquire can
succeed per ``approval_id`` across any number of threads / processes (SQLite
``BEGIN IMMEDIATE`` + ``INSERT OR IGNORE`` with ``approval_id PRIMARY KEY``).

Lifecycle: absent -> reserved -> executed. ``clear`` is explicit, human,
audited, and NEVER automatic (crash / timeout / exception / network / UNKNOWN
must keep the reservation reserved; resolution is recovery + manual clear).

This is NOT an authorization, NOT a risk approval, NOT an order, NOT a fill.
"""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from sigforge.audit.logger import AuditLogger


class ReservationConflict(Exception):
    """The approval_id is already reserved (single-flight violation)."""


class ReservationNotFound(Exception):
    """No reservation exists for the approval_id."""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).isoformat()


class ExecutionReservation:
    """Durable single-flight execution reservation keyed by approval_id."""

    TABLE_NAME = "execution_reservations"

    def __init__(self, repository, *, audit_dir=None, clock=None) -> None:
        self.db_path = Path(repository.db_path)
        self.audit_dir = Path(audit_dir) if audit_dir else None
        self._clock = clock
        self._ensure_table()

    def _now(self) -> datetime:
        return self._clock() if self._clock is not None else _utcnow()

    def _audit(self, event: str, **payload) -> None:
        if self.audit_dir is None:
            return
        AuditLogger(self.audit_dir)._write(event, payload)

    def _connect(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def _ensure_table(self) -> None:
        with self._connect() as conn:
            conn.execute(
                f"CREATE TABLE IF NOT EXISTS {self.TABLE_NAME} ("
                "approval_id TEXT PRIMARY KEY, "
                "status TEXT NOT NULL, "
                "acquired_at TEXT NOT NULL, "
                "correlation_id TEXT, "
                "execution_id TEXT, "
                "updated_at TEXT NOT NULL)"
            )

    @staticmethod
    def _row(row) -> dict:
        return dict(
            zip(
                (
                    "approval_id",
                    "status",
                    "acquired_at",
                    "correlation_id",
                    "execution_id",
                    "updated_at",
                ),
                row,
            )
        )

    def acquire(self, approval_id: str, correlation_id: str | None = None) -> dict:
        """Atomically reserve the approval_id. Exactly one caller wins."""
        if not approval_id:
            raise ValueError("approval_id required")
        now = _iso(self._now())
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                f"INSERT OR IGNORE INTO {self.TABLE_NAME} "
                "(approval_id, status, acquired_at, correlation_id, execution_id, updated_at) "
                "VALUES (?, ?, ?, ?, NULL, ?)",
                (approval_id, "reserved", now, correlation_id, now),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                raise ReservationConflict(
                    f"approval {approval_id} already reserved (single-flight)"
                )
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            conn.close()
        row = self.get(approval_id)
        self._audit(
            "reservation_acquire",
            approval_id=approval_id,
            correlation_id=correlation_id,
            status="reserved",
            acquired_at=now,
            state_transition="absent->reserved",
        )
        return row

    def mark_executed(self, approval_id: str, execution_id: str | None = None) -> dict:
        """reserved -> executed (only the reservation owner path may call this)."""
        now = _iso(self._now())
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                f"UPDATE {self.TABLE_NAME} SET status='executed', execution_id=?, "
                "updated_at=? WHERE approval_id=? AND status='reserved'",
                (execution_id, now, approval_id),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                raise ReservationConflict(
                    f"approval {approval_id} not in reserved state"
                )
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            conn.close()
        row = self.get(approval_id)
        self._audit(
            "reservation_executed",
            approval_id=approval_id,
            execution_id=execution_id,
            status="executed",
            state_transition="reserved->executed",
        )
        return row

    def get(self, approval_id: str) -> dict | None:
        with self._connect() as conn:
            row = conn.execute(
                f"SELECT approval_id, status, acquired_at, correlation_id, "
                "execution_id, updated_at FROM "
                f"{self.TABLE_NAME} WHERE approval_id = ?",
                (approval_id,),
            ).fetchone()
        return self._row(row) if row else None

    def clear(self, approval_id: str, *, operator: str, reason: str) -> dict:
        """Explicit human clear. Never automatic; audited."""
        if not (operator or "").strip():
            raise ValueError("operator required")
        if not (reason or "").strip():
            raise ValueError("reason required")
        existing = self.get(approval_id)
        if existing is None:
            raise ReservationNotFound(f"no reservation for {approval_id}")
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cur = conn.execute(
                f"DELETE FROM {self.TABLE_NAME} WHERE approval_id = ?",
                (approval_id,),
            )
            if cur.rowcount != 1:
                conn.execute("ROLLBACK")
                raise ReservationNotFound(f"no reservation for {approval_id}")
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except Exception:  # noqa: BLE001
                pass
            raise
        finally:
            conn.close()
        self._audit(
            "reservation_clear",
            approval_id=approval_id,
            operator=operator,
            reason=reason,
            status="cleared",
            state_transition=f"{existing['status']}->cleared",
        )
        return {
            "approval_id": approval_id,
            "status": "cleared",
            "operator": operator,
            "reason": reason,
        }

    def status(self) -> list[dict]:
        with self._connect() as conn:
            rows = conn.execute(
                f"SELECT approval_id, status, acquired_at, correlation_id, "
                "execution_id, updated_at FROM "
                f"{self.TABLE_NAME} ORDER BY acquired_at"
            ).fetchall()
        return [self._row(r) for r in rows]
