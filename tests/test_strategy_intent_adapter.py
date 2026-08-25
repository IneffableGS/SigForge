from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
    StrategyRejectionReason,
)
from sigforge.application.strategy_engine.intent_adapter import (
    strategy_decision_to_intent,
)
from sigforge.contracts.intent import IntentType


def _decision() -> StrategyDecision:
    return StrategyDecision(
        action=StrategyAction.OPEN_LONG,
        direction="long",
        entry_price_basis=Decimal("100"),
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
        notional_usdt=Decimal("10"),
        leverage=1,
        candidate_id="cand-1",
        evidence_id="ev-1",
        model_version="v1",
        feature_version="v1",
        regime="trending",
        expiry=datetime.now(timezone.utc) + timedelta(minutes=5),
        decision_reason="certified positive net edge",
    )


def test_open_decision_maps_to_trade_intent_with_metadata() -> None:
    intent = strategy_decision_to_intent(_decision(), symbol="BTC/USDT")
    assert intent is not None
    assert intent.intent_type == IntentType.OPEN_LONG
    assert intent.entry is not None
    assert intent.entry.type == "market"
    assert intent.entry.price is None
    assert intent.alpha_ref == "ev-1"
    assert intent.signal_ref == "cand-1"
    assert intent.strategy_source["candidate_id"] == "cand-1"
    assert intent.strategy_source["expected_net_edge_bps"] == "25"
    assert intent.leverage == 1


def test_entry_never_uses_probability_as_price() -> None:
    """Regression: probability must never leak into a limit price."""
    from dataclasses import replace

    decision = replace(_decision(), entry_price_basis=Decimal("0.7"))
    intent = strategy_decision_to_intent(decision, symbol="SOL/USDT")
    assert intent is not None
    assert intent.entry is not None
    assert intent.entry.type == "market"
    assert intent.entry.price is None


def test_reject_decision_maps_to_none() -> None:
    decision = StrategyDecision(
        action=StrategyAction.REJECT,
        rejection_reason=StrategyRejectionReason.CERTIFICATION_REQUIRED,
        decision_reason="no certification",
    )
    assert strategy_decision_to_intent(decision, symbol="BTC/USDT") is None
