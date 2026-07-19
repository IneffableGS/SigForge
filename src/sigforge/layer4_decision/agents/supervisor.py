from __future__ import annotations

from collections.abc import Callable

from sigforge.contracts.ai_output import GovernanceLevel
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.trading_context import TradingContext
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer4_decision.intent_builder import TradeIntentBuilder
from sigforge.layer4_decision.schema import TradeDecision

DecisionProvider = Callable[[MarketSnapshot, TradingContext], TradeDecision | None]


class ExecutionSupervisorAgent:
    """Supervisor implements StrategyPort: TradeIntent only — no OMS/Exchange."""

    agent_id = "execution_supervisor"

    def __init__(
        self,
        *,
        approval_timeout_sec: int = 300,
        governance_enabled: bool = False,
        decision_provider: DecisionProvider | None = None,
    ) -> None:
        self._approval_timeout_sec = approval_timeout_sec
        self._governance_enabled = governance_enabled
        self._decision_provider = decision_provider
        self._builder = TradeIntentBuilder(governance_enabled=governance_enabled)

    def propose(
        self,
        snapshot: MarketSnapshot,
        context: TradingContext,
    ) -> TradeIntent | None:
        """StrategyPort: snapshot + context → TradeIntent | None.

        Does not inject or call OMS / Exchange. Kill-switch on context skips.
        """
        if context.kill_switch:
            return None
        if self._decision_provider is None:
            return None
        decision = self._decision_provider(snapshot, context)
        if decision is None or decision.action == "hold":
            return None
        return self.to_trade_intent(decision, snapshot)

    def to_trade_intent(
        self,
        decision: TradeDecision,
        snapshot: MarketSnapshot,
        *,
        agent_votes: dict | None = None,
        dissent: list[str] | None = None,
        governance_level: GovernanceLevel | None = None,
        correlation_id: str | None = None,
    ) -> TradeIntent | None:
        if self._governance_enabled:
            errors = self.validate_decision(decision, governance_level=governance_level)
            if errors:
                return None
        return self._builder.build(
            IntentSource.AI,
            decision,
            snapshot=snapshot,
            agent_votes=agent_votes or {},
            dissent=dissent or [],
            governance_level=governance_level,
            correlation_id=correlation_id,
            approval_timeout_sec=self._approval_timeout_sec,
        )

    def validate_decision(
        self,
        decision: TradeDecision,
        *,
        governance_level: GovernanceLevel | None = None,
    ) -> list[str]:
        errors: list[str] = []
        if decision.action in ("open_long", "open_short", "add") and decision.position_size <= 0:
            errors.append("position_size must be > 0 for opening/adding")
        if decision.stop_loss_pct <= 0 or decision.take_profit_pct <= 0:
            errors.append("invalid stop/take profit")
        if self._governance_enabled and decision.action != "hold":
            if governance_level is not GovernanceLevel.L3:
                errors.append(
                    "governance_level must be L3 Intent Candidate before Builder"
                )
        return errors
