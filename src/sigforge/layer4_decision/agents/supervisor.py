from __future__ import annotations

from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer4_decision.intent_builder import TradeIntentBuilder
from sigforge.layer4_decision.schema import TradeDecision


class ExecutionSupervisorAgent:
    agent_id = "execution_supervisor"

    def __init__(self, *, approval_timeout_sec: int = 300) -> None:
        self._approval_timeout_sec = approval_timeout_sec

    def to_trade_intent(
        self,
        decision: TradeDecision,
        snapshot: MarketSnapshot,
        *,
        agent_votes: dict | None = None,
        dissent: list[str] | None = None,
    ) -> TradeIntent | None:
        return TradeIntentBuilder().build(
            IntentSource.AI,
            decision,
            snapshot=snapshot,
            agent_votes=agent_votes or {},
            dissent=dissent or [],
            approval_timeout_sec=self._approval_timeout_sec,
        )

    def validate_decision(self, decision: TradeDecision) -> list[str]:
        errors: list[str] = []
        if decision.action in ("open_long", "open_short", "add") and decision.position_size <= 0:
            errors.append("position_size must be > 0 for opening/adding")
        if decision.stop_loss_pct <= 0 or decision.take_profit_pct <= 0:
            errors.append("invalid stop/take profit")
        return errors
