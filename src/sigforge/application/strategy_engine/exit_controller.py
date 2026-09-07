"""G2: single lifecycle/exit authority bridging PositionManager and OMS.

PositionManager owns lifecycle state and exit arbitration; this controller is
the only application path that translates an accepted exit into a reduce-only
close via OMS. Protector/SafetyFlatten/pipeline remain executors/triggers; they
must call ``handle_exit_trigger`` (or report protection-executed fills) instead
of owning lifecycle decisions.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from sigforge.application.strategy_engine.position_lifecycle import (
    ExitReason,
    PositionManager,
)
from sigforge.contracts.intent import TradeIntent


@dataclass(frozen=True)
class ExitOutcome:
    accepted: bool
    reason: str
    action: str  # "closed" | "record_only" | "rejected"
    order: Any | None = None


class ExitController:
    """Single entry for lifecycle exit dispatch (manager -> OMS close)."""

    def __init__(self, manager: PositionManager | None = None, oms: Any | None = None) -> None:
        self._manager = manager or PositionManager()
        self._oms = oms

    @property
    def manager(self) -> PositionManager:
        return self._manager

    def register_open_from_fill(
        self,
        *,
        position_id: str,
        symbol: str,
        side: str,
        intent: TradeIntent,
        order_result: Any,
    ) -> tuple[bool, str]:
        entry = intent.entry
        exit_ = intent.exit
        horizon = None
        source = getattr(intent, "strategy_source", None) or {}
        if isinstance(source, dict):
            horizon = source.get("horizon")
        max_holding_seconds = None
        if isinstance(source, dict):
            raw_seconds = source.get("max_holding_seconds")
            if raw_seconds is not None:
                max_holding_seconds = int(raw_seconds)
        ok, msg = self._manager.begin_entry(
            position_id,
            symbol,
            side if side in ("long", "short") else "long",
            entry_reason=str(getattr(order_result, "message", "") or "open"),
            stop_loss_pct=exit_.stop_loss_pct if exit_ is not None else None,
            take_profit_pct=exit_.take_profit_pct if exit_ is not None else None,
            risk_budget_pct=entry.risk_budget_pct if entry is not None else None,
            leverage=int(getattr(intent, "leverage", 1) or 1),
            expected_horizon=int(horizon) if horizon else None,
            max_holding_seconds=max_holding_seconds,
        )
        if not ok:
            return False, msg
        ok2, msg2 = self._manager.register_open(
            position_id,
            protection_registered=exit_ is not None,
            fill_ref=getattr(order_result, "order_id", None),
            quantity=getattr(order_result, "quantity", None) or getattr(order_result, "amount", None),
            entry_price=getattr(order_result, "fill_price", None),
        )
        return ok2, msg2

    def handle_exit_trigger(
        self,
        *,
        position_id: str,
        trigger: ExitReason,
        ts: datetime | None = None,
        protection_executed: bool = False,
    ) -> ExitOutcome:
        accepted, reason, action = self._manager.request_exit(
            position_id,
            trigger,
            ts=ts,
            protection_executed=protection_executed,
        )
        if not accepted:
            return ExitOutcome(False, reason, "rejected", None)
        if action == "record_only":
            return ExitOutcome(True, reason, "record_only", None)
        pos = self._manager.get(position_id)
        if self._oms is None or pos is None or pos.quantity is None or pos.quantity <= 0:
            return ExitOutcome(False, "OMS_OR_QUANTITY_UNAVAILABLE", "rejected", None)
        order = self._oms.execute_reduce_only_close(
            symbol=pos.symbol,
            amount=pos.quantity,
            client_order_id=f"exit-{position_id}-{uuid4().hex[:8]}",
            reason=f"exit:{trigger.value}",
        )
        if not bool(getattr(order, "success", False)):
            return ExitOutcome(False, f"CLOSE_FAILED:{getattr(order, 'message', '')}", "rejected", order)
        ok, _ = self._manager.complete_exit(position_id, fill_ref=getattr(order, "order_id", None))
        return ExitOutcome(ok, "", "closed", order)
