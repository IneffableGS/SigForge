from __future__ import annotations

import uuid
from collections.abc import Collection
from datetime import datetime, timezone

from sigforge.contracts.execution import PendingApproval
from sigforge.contracts.intent import TradeIntent
from sigforge.layer5_execution.approval_policy import requires_approval
from sigforge.layer5_execution.store import ExecutionStore


class ApprovalManager:
    def __init__(
        self,
        store: ExecutionStore,
        *,
        mode: str = "paper",
        approval_expired_v0: bool = False,
        auto_close_reduce: bool = True,
        auto_confirm_modes: Collection[str] | None = None,
    ) -> None:
        self.store = store
        self.mode = mode
        self.approval_expired_v0 = bool(approval_expired_v0)
        self.auto_close_reduce = bool(auto_close_reduce)
        self.auto_confirm_modes = auto_confirm_modes

    def _needs_approval(self, intent: TradeIntent) -> bool:
        return requires_approval(
            intent.intent_type,
            mode=self.mode,
            approval_expired_v0=self.approval_expired_v0,
            auto_close_reduce=self.auto_close_reduce,
            auto_confirm_modes=self.auto_confirm_modes,
        )

    def create_pending(self, intent: TradeIntent) -> PendingApproval | None:
        if not self._needs_approval(intent):
            return None
        self.store.expire_stale(include_timeout=self.approval_expired_v0)
        if intent.symbol in self.store.pending_symbols():
            raise ValueError(f"{intent.symbol} 已有待确认信号")
        approval = PendingApproval(
            approval_id=f"appr-{uuid.uuid4().hex[:10]}",
            intent=intent,
            created_at=datetime.now(timezone.utc),
        )
        self.store.add_pending(approval)
        return approval

    def confirm(self, approval_id: str) -> PendingApproval | None:
        """Atomically confirm. Returns the confirmed approval only for the
        single winner; None for replay / already processed (never re-executes)."""
        approval = self.store.get_pending(approval_id)
        if approval is None:
            raise KeyError(f"未找到待确认记录: {approval_id}")
        if approval.status == "expired":
            raise ValueError("信号已过期")
        if approval.status in {"confirmed", "rejected"}:
            return None  # already processed: idempotent, never re-execute
        if self._is_expired(approval):
            self.store.expire_pending_by_id(approval_id)
            raise ValueError("信号已过期")
        if not self.store.record_approval_event(approval_id, "confirm"):
            return None  # replay / duplicate attempt
        return self.store.claim_confirmation(approval_id)

    def reject(self, approval_id: str) -> PendingApproval | None:
        """Atomically reject. Returns the rejected approval only for the
        single winner; None for replay / already processed."""
        approval = self.store.get_pending(approval_id)
        if approval is None:
            raise KeyError(f"未找到待确认记录: {approval_id}")
        if approval.status == "expired":
            raise ValueError("信号已过期")
        if approval.status in {"confirmed", "rejected"}:
            return None
        if self._is_expired(approval):
            self.store.expire_pending_by_id(approval_id)
            raise ValueError("信号已过期")
        if not self.store.record_approval_event(approval_id, "reject"):
            return None
        return self.store.claim_rejection(approval_id)

    def _is_expired(self, approval: PendingApproval) -> bool:
        now = datetime.now(timezone.utc)
        valid_until = approval.intent.valid_until
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        if now > valid_until:
            return True
        created = approval.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        return (now - created).total_seconds() > self.store.approval_timeout_sec

    def list_pending(self) -> list[PendingApproval]:
        return self.store.list_pending_approvals(
            include_timeout=self.approval_expired_v0
        )

    def ensure_confirmable(self, approval_id: str) -> PendingApproval:
        """Validate pending approval is still actionable (not expired/terminal)."""
        return self._active(approval_id)

    def _active(self, approval_id: str) -> PendingApproval:
        if self.approval_expired_v0:
            self.store.expire_stale(include_timeout=True)
        approval = self.store.get_pending(approval_id)
        if approval is None:
            raise KeyError(f"未找到待确认记录: {approval_id}")
        if approval.status == "expired":
            raise ValueError("信号已过期")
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
