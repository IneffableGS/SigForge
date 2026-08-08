"""Decision Approval Layer + AlphaDecision -> TradeIntent boundary (AL-3.3).

The approval layer is the ONLY authority that moves a validated AlphaDecision
into ``approved`` and the ONLY path that builds a TradeIntent from one. It
never auto-approves and never auto-executes: approve() is an explicit human
action, and to_trade_intent() only accepts APPROVED decisions. The resulting
TradeIntent still flows through the existing ExecutionPipeline (RiskEngine,
TradingSafetyGate, ApprovalManager, OMS.execute_command) unchanged.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any, Callable

from sigforge.contracts.alpha_decision import (
    AlphaDecision,
    AlphaDecisionStatus,
    transition,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer7_evolution.alpha.capital_allocator import (
    CapitalAllocation,
    CapitalAllocationConstraint,
)


class DecisionApprovalLayer:
    """Explicit approval authority over validated AlphaDecision objects."""

    def __init__(self, now_fn: Callable[[], datetime] | None = None) -> None:
        self._pending: dict[str, AlphaDecision] = {}
        self._now_fn = now_fn or (lambda: datetime.now(timezone.utc))

    def submit(self, decision: AlphaDecision) -> AlphaDecision:
        """Register a validated decision as pending human approval."""

        if decision.status != AlphaDecisionStatus.VALIDATED:
            raise ValueError(
                f"only validated decisions can be submitted; got "
                f"{decision.status.value!r}"
            )
        self._pending[decision.decision_id] = decision
        return decision

    def approve(self, decision_id: str) -> AlphaDecision:
        """Explicit human approval: validated -> approved (never automatic)."""

        decision = self._get_active(decision_id)
        if decision.status != AlphaDecisionStatus.VALIDATED:
            raise ValueError(
                f"decision {decision_id} is not pending approval "
                f"(status={decision.status.value!r})"
            )
        self._expire_if_stale(decision)
        decision = self._pending[decision_id]
        approved = decision.with_status(AlphaDecisionStatus.APPROVED)
        self._pending[decision_id] = approved
        return approved

    def reject(self, decision_id: str) -> AlphaDecision:
        """Explicit human rejection: validated -> rejected."""

        decision = self._get_active(decision_id)
        if decision.status != AlphaDecisionStatus.VALIDATED:
            raise ValueError(
                f"decision {decision_id} is not pending approval "
                f"(status={decision.status.value!r})"
            )
        rejected = decision.with_status(AlphaDecisionStatus.REJECTED)
        self._pending[decision_id] = rejected
        return rejected

    def expire(self, decision_id: str) -> AlphaDecision:
        """Explicit expiry: draft/validated -> expired."""

        decision = self._pending.get(decision_id)
        if decision is None:
            raise KeyError(f"unknown decision: {decision_id}")
        expired = decision.with_status(AlphaDecisionStatus.EXPIRED)
        self._pending[decision_id] = expired
        return expired

    def get(self, decision_id: str) -> AlphaDecision | None:
        return self._pending.get(decision_id)

    def list_pending(self) -> list[AlphaDecision]:
        return [
            d
            for d in self._pending.values()
            if d.status == AlphaDecisionStatus.VALIDATED
        ]

    def _get_active(self, decision_id: str) -> AlphaDecision:
        decision = self._pending.get(decision_id)
        if decision is None:
            raise KeyError(f"unknown decision: {decision_id}")
        return decision

    def _expire_if_stale(self, decision: AlphaDecision) -> None:
        if decision.valid_until is None:
            return
        valid_until = decision.valid_until
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        if self._now_fn() > valid_until:
            expired = decision.with_status(AlphaDecisionStatus.EXPIRED)
            self._pending[decision.decision_id] = expired
            raise ValueError(
                f"decision {decision.decision_id} expired at "
                f"{decision.valid_until.isoformat()}"
            )


class AlphaDecisionIntentAdapter:
    """Boundary bridge: APPROVED AlphaDecision (+ allocation) -> TradeIntent."""

    def __init__(
        self,
        constraint: CapitalAllocationConstraint | None = None,
    ) -> None:
        self._constraint = constraint or CapitalAllocationConstraint()

    def to_trade_intent(
        self,
        decision: AlphaDecision,
        allocation: CapitalAllocation,
        *,
        intent_id: str | None = None,
        now: datetime | None = None,
    ) -> TradeIntent:
        """Build a TradeIntent; only APPROVED decisions are convertible."""

        if decision.status != AlphaDecisionStatus.APPROVED:
            raise ValueError(
                f"cannot build intent from decision in "
                f"{decision.status.value!r}; approval required"
            )
        valid, reasons = self._constraint.validate(allocation)
        if not valid:
            raise ValueError(f"allocation out of bounds: {reasons}")

        now = now or datetime.now(timezone.utc)
        intent_type = (
            IntentType.OPEN_LONG
            if decision.direction == "long"
            else IntentType.OPEN_SHORT
        )
        stop_loss = self._opt_decimal(
            decision.risk_budget.get("stop_loss_pct"), Decimal("0.02")
        )
        take_profit = self._opt_decimal(
            decision.risk_budget.get("take_profit_pct"), Decimal("0.06")
        )

        thesis = (
            f"alpha decision {decision.decision_id} for strategy "
            f"{decision.strategy_id}; reasons={','.join(decision.reason_codes)}"
        )
        return TradeIntent(
            intent_id=intent_id or f"alpha-{decision.decision_id}",
            symbol=decision.symbol,
            intent_type=intent_type,
            intent_source=IntentSource.AI,
            correlation_id=decision.decision_id,
            prediction_ref=None,
            signal_ref=None,
            confidence=decision.confidence,
            entry=EntrySpec(
                type="market",
                size_pct_equity=Decimal(str(allocation.size_pct_equity)),
            ),
            exit=ExitSpec(
                stop_loss_pct=stop_loss,
                take_profit_pct=take_profit,
            ),
            valid_until=now + timedelta(minutes=10),
            agent_votes={
                "alpha_gateway": {
                    "decision_id": decision.decision_id,
                    "strategy_id": decision.strategy_id,
                }
            },
            dissent=[],
            thesis_summary=thesis,
            leverage=allocation.leverage_cap,
            strategy_source={
                "strategy_id": decision.strategy_id,
                "decision_id": decision.decision_id,
            },
        )

    @staticmethod
    def _opt_decimal(value: Any, default: Decimal) -> Decimal:
        if value is None:
            return default
        try:
            return Decimal(str(value))
        except (TypeError, ValueError):
            return default
