from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sigforge.contracts.execution import PendingApproval
from sigforge.contracts.intent import TradeIntent
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.layer5_execution.store import ExecutionStore


class ApprovalManager:
    def __init__(self, store: ExecutionStore) -> None:
        self.store = store

    def create_pending(self, intent: TradeIntent) -> PendingApproval | None:
        if not requires_approval(intent.intent_type):
            return None
        self.store.expire_stale()
        if intent.symbol in self.store.pending_symbols():
            raise ValueError(f"{intent.symbol} 已有待确认信号")
        approval = PendingApproval(
            approval_id=f"appr-{uuid.uuid4().hex[:10]}",
            intent=intent,
            created_at=datetime.now(timezone.utc),
        )
        self.store.add_pending(approval)
        return approval

    def confirm(self, approval_id: str) -> PendingApproval:
        approval = self._active(approval_id)
        approval.status = "confirmed"
        self.store.update_pending(approval)
        return approval

    def reject(self, approval_id: str) -> PendingApproval:
        approval = self._active(approval_id)
        approval.status = "rejected"
        self.store.update_pending(approval)
        return approval

    def list_pending(self) -> list[PendingApproval]:
        return self.store.list_pending_approvals()

    def _active(self, approval_id: str) -> PendingApproval:
        approval = self.store.get_pending(approval_id)
        if approval is None:
            raise KeyError(f"未找到待确认记录: {approval_id}")
        if approval.status != "pending":
            raise ValueError(f"信号状态不可操作: {approval.status}")
        valid_until = approval.intent.valid_until
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > valid_until:
            approval.status = "expired"
            self.store.update_pending(approval)
            raise ValueError("信号已过期")
        elapsed = (datetime.now(timezone.utc) - approval.created_at).total_seconds()
        if elapsed > self.store.approval_timeout_sec:
            approval.status = "expired"
            self.store.update_pending(approval)
            raise ValueError("确认已超时")
        return approval
