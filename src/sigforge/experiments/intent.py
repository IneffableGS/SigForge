"""Single EXPERIMENTAL TradeIntent producer.

Maps an ExperimentalStrategyDecision through the existing
strategy_decision_to_intent adapter, then enriches strategy_source with
experiment provenance. Sole producer for Experiment intents.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import StrategyAction, StrategyDecision
from sigforge.application.strategy_engine.intent_adapter import (
    strategy_decision_to_intent,
)
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.intent_source import IntentSource
from sigforge.experiments.contracts import (
    ExperimentalStrategyDecision,
    ExperimentalStrategyDefinition,
)


def build_experimental_trade_intent(
    *,
    decision: ExperimentalStrategyDecision,
    definition: ExperimentalStrategyDefinition,
    now: datetime | None = None,
) -> TradeIntent | None:
    """Build one TradeIntent(EXPERIMENTAL) for LONG/SHORT decisions."""
    now = now or datetime.now(timezone.utc)
    action = (
        StrategyAction.OPEN_LONG
        if decision.action == "LONG"
        else StrategyAction.OPEN_SHORT
    )
    expiry = now + timedelta(seconds=definition.max_holding_seconds)
    strategy_decision = StrategyDecision(
        action=action,
        direction="long" if decision.action == "LONG" else "short",
        position_size=Decimal("0.05"),
        risk_budget_pct=Decimal("0.001"),
        stop_distance_pct=definition.sl_pct,
        take_profit_pct=definition.tp_pct,
        notional_usdt=definition.notional_cap_usdt,
        leverage=definition.leverage,
        confidence=Decimal("0.6"),
        expiry=expiry,
        decision_reason=decision.reason,
        entry_reason=decision.reason,
    )
    intent = strategy_decision_to_intent(
        strategy_decision,
        symbol=definition.symbol,
        intent_source=IntentSource.EXPERIMENTAL,
    )
    if intent is None:
        return None
    return intent.model_copy(
        update={
            "strategy_source": {
                **(intent.strategy_source or {}),
                "experiment_id": decision.experiment_id,
                "strategy_fingerprint": decision.strategy_fingerprint,
                "decision_fingerprint": decision.decision_fingerprint,
                "market_data_fingerprint": decision.market_data_fingerprint,
                "signal_identity": decision.signal_identity,
                "max_holding_seconds": definition.max_holding_seconds,
                "horizon": None,
            }
        }
    )
