from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.execution import PendingApproval
from sigforge.layer5_execution.risk.circuit_breaker import CircuitBreaker
from sigforge.persistence.repository import Repository


class ExecutionStore:
    def __init__(self, repository: Repository, approval_timeout_sec: int = 90) -> None:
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
        return {
            item.intent.symbol
            for item in self.pending_approvals.values()
            if item.status == "pending"
        }

    def add_pending(self, approval: PendingApproval) -> None:
        self.pending_approvals[approval.approval_id] = approval
        self.repo.save_pending(approval)

    def update_pending(self, approval: PendingApproval) -> None:
        self.pending_approvals[approval.approval_id] = approval
        self.repo.save_pending(approval)

    def get_pending(self, approval_id: str) -> PendingApproval | None:
        return self.pending_approvals.get(approval_id)

    def expire_stale(self) -> list[str]:
        now = datetime.now(timezone.utc)
        expired: list[str] = []
        for approval_id, approval in self.pending_approvals.items():
            if approval.status != "pending":
                continue
            valid_until = approval.intent.valid_until
            if valid_until.tzinfo is None:
                valid_until = valid_until.replace(tzinfo=timezone.utc)
            if now > valid_until:
                approval.status = "expired"
                self.update_pending(approval)
                expired.append(approval_id)
        return expired

    def list_pending_approvals(self) -> list[PendingApproval]:
        self.expire_stale()
        return [a for a in self.pending_approvals.values() if a.status == "pending"]
