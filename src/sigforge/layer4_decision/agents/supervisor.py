from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer4_decision.indicators import compute_indicators, ohlcv_bars_to_dicts
from sigforge.layer4_decision.schema import ReasoningStep, TradeDecision
from sigforge.layer1_data.models import MarketSnapshot


_ACTION_TO_INTENT = {
    "open_long": IntentType.OPEN_LONG,
    "open_short": IntentType.OPEN_SHORT,
    "add": IntentType.ADD,
    "close": IntentType.CLOSE,
    "reduce": IntentType.FORCE_REDUCE,
    "reverse": IntentType.REVERSE,
    "hold": None,
}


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
        intent_type = _ACTION_TO_INTENT.get(decision.action)
        if intent_type is None:
            return None

        ohlcv = ohlcv_bars_to_dicts(snapshot.ohlcv)
        price = compute_indicators(ohlcv).get("price", 0.0)
        now = datetime.now(timezone.utc)

        chain = decision.reasoning_chain + [
            ReasoningStep(
                agent_id=self.agent_id,
                step="intent_mapping",
                summary=f"Mapped {decision.action} -> {intent_type.value}",
                confidence=decision.confidence,
            )
        ]

        return TradeIntent(
            intent_id=f"sig-{uuid.uuid4().hex[:12]}",
            symbol=decision.symbol,
            intent_type=intent_type,
            confidence=round(decision.confidence, 3),
            entry=EntrySpec(
                type="limit",
                price=Decimal(str(round(price, 8))) if price else None,
                size_pct_equity=Decimal(str(round(decision.position_size, 4))),
            ),
            exit=ExitSpec(
                stop_loss_pct=Decimal(str(round(decision.stop_loss_pct, 4))),
                take_profit_pct=Decimal(str(round(decision.take_profit_pct, 4))),
            ),
            valid_until=now + timedelta(seconds=self._approval_timeout_sec),
            agent_votes=agent_votes or {},
            dissent=dissent or [],
            thesis_summary=decision.rationale,
            leverage=decision.leverage,
        )

    def validate_decision(self, decision: TradeDecision) -> list[str]:
        errors: list[str] = []
        if decision.action in ("open_long", "open_short", "add") and decision.position_size <= 0:
            errors.append("position_size must be > 0 for opening/adding")
        if decision.stop_loss_pct <= 0 or decision.take_profit_pct <= 0:
            errors.append("invalid stop/take profit")
        return errors
