from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.execution import PendingApproval
from sigforge.layer5_execution.risk.circuit_breaker import CircuitBreaker
from sigforge.persistence.repository import Repository


class ExecutionStore:
    def __init__(self, repository: Repository, approval_timeout_sec: int = 600) -> None:
        self.repo = repository
        self.approval_timeout_sec = approval_timeout_sec
        self.circuit_breaker = CircuitBreaker()
        self.pending_approvals: dict[str, PendingApproval] = {}
        for approval in self.repo.list_pending():
            self.pending_approvals[approval.approval_id] = approval

    @property
    def daily_pnl_pct(self) -> Decimal:
        return Decimal(self.repo.get_state("daily_pnl_pct", "0"))

    @daily_pnl_pct.setter
    def daily_pnl_pct(self, value: Decimal) -> None:
        self.repo.set_state("daily_pnl_pct", str(value))

    @property
    def open_position_count(self) -> int:
        return self.repo.count_open_positions()

    def pending_symbols(self) -> set[str]:
        symbols = {
            item.intent.symbol
            for item in self.pending_approvals.values()
            if item.status == "pending"
        }
        # Cross-process truth: SQLite may hold pending rows this process
        # has not cached yet.
        for row in self.repo.list_pending():
            if row.status == "pending":
                symbols.add(row.intent.symbol)
        return symbols

    def add_pending(self, approval: PendingApproval) -> None:
        self.pending_approvals[approval.approval_id] = approval
        self.repo.save_pending(approval, expires_at=self._expires_at(approval))

    def _expires_at(self, approval: PendingApproval) -> str:
        """Unified expiry: min(intent.valid_until, created_at + approval_timeout_sec)."""
        valid_until = approval.intent.valid_until
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        created = approval.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        timeout_at = created + timedelta(seconds=self.approval_timeout_sec)
        return min(valid_until, timeout_at).isoformat()

    def update_pending(self, approval: PendingApproval) -> None:
        self.pending_approvals[approval.approval_id] = approval
        self.repo.save_pending(approval)

    def get_pending(self, approval_id: str) -> PendingApproval | None:
        approval = self.pending_approvals.get(approval_id)
        if approval is None:
            # Cross-process: fall back to SQLite truth.
            approval = self.repo.get_pending(approval_id)
            if approval is not None:
                self.pending_approvals[approval_id] = approval
        return approval

    def expire_stale(self, *, include_timeout: bool = False) -> list[str]:
        _ = include_timeout  # expires_at already encodes valid_until + timeout
        now = datetime.now(timezone.utc).isoformat()
        expired = self.repo.expire_pending_rows(now)
        for approval_id in expired:
            self.pending_approvals.pop(approval_id, None)
        return expired

    def list_pending_approvals(
        self, *, include_timeout: bool = False
    ) -> list[PendingApproval]:
        self.expire_stale(include_timeout=include_timeout)
        pending: list[PendingApproval] = []
        for row in self.repo.list_pending():
            if row.status == "pending":
                self.pending_approvals[row.approval_id] = row
                pending.append(row)
        return pending

    def claim_confirmation(self, approval_id: str) -> PendingApproval | None:
        """Atomically claim pending -> confirmed. Winner gets the approval."""
        approval = self.repo.claim_pending(
            approval_id,
            "confirmed",
            datetime.now(timezone.utc).isoformat(),
        )
        if approval is not None:
            self.pending_approvals[approval_id] = approval
        return approval

    def claim_rejection(self, approval_id: str) -> PendingApproval | None:
        """Atomically claim pending -> rejected. Winner gets the approval."""
        approval = self.repo.claim_pending(
            approval_id,
            "rejected",
            datetime.now(timezone.utc).isoformat(),
        )
        if approval is not None:
            self.pending_approvals[approval_id] = approval
        return approval

    def expire_pending_by_id(self, approval_id: str) -> bool:
        """Atomically mark a pending approval expired."""
        expired = self.repo.expire_pending_by_id(
            approval_id,
            datetime.now(timezone.utc).isoformat(),
        )
        if expired:
            self.pending_approvals.pop(approval_id, None)
        return expired

    def record_approval_event(
        self,
        approval_id: str,
        action: str,
        *,
        actor: str | None = None,
    ) -> bool:
        """Idempotency key: one event per (approval_id, action)."""
        return self.repo.record_approval_event(
            f"{approval_id}:{action}",
            approval_id,
            action,
            actor=actor,
        )
