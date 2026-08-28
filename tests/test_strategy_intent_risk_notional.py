"""Regression: strategy_decision_to_intent must carry risk-budget notional.

StrategyEngine computes notional via risk-budget sizing
(equity * risk_budget_pct / stop_distance_pct). TradeIntent.EntrySpec
supports notional_usdt, and the OMS sizer already uses it when set. The
adapter must carry the decision's notional through, otherwise the OMS falls
back to equity-percentage sizing and the risk-budget sizing contract is
silently dropped.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from sigforge.application.strategy_engine.intent_adapter import (
    strategy_decision_to_intent,
)
from sigforge.contracts.intent import IntentType


def _decision(notional: Decimal | None) -> StrategyDecision:
    return StrategyDecision(
        action=StrategyAction.OPEN_LONG,
        direction="long",
        expected_net_edge_bps=Decimal("25"),
        net_edge_ci_low_bps=Decimal("25"),
        confidence=Decimal("0.7"),
        horizon=6,
        stop_distance_bps=Decimal("200"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_bps=Decimal("600"),
        take_profit_pct=Decimal("0.06"),
        risk_budget_pct=Decimal("0.01"),
        position_size=Decimal("0.05"),
        notional_usdt=notional,
        leverage=1,
        candidate_id="cand-1",
        evidence_id="ev-1",
        model_version="v1",
        feature_version="v1",
        regime="trending",
        expiry=datetime.now(timezone.utc) + timedelta(minutes=5),
        decision_reason="certified positive net edge",
    )


def test_adapter_carries_risk_budget_notional() -> None:
    intent = strategy_decision_to_intent(_decision(Decimal("12.5")), symbol="BTC/USDT")
    assert intent is not None
    assert intent.entry is not None
    assert intent.entry.notional_usdt == Decimal("12.5")
    assert intent.intent_type == IntentType.OPEN_LONG


def test_adapter_without_notional_keeps_none() -> None:
    intent = strategy_decision_to_intent(_decision(None), symbol="BTC/USDT")
    assert intent is not None
    assert intent.entry is not None
    assert intent.entry.notional_usdt is None
