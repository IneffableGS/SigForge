"""AC-03: Signal / Prediction canonical convergence (focused, fail-closed)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.adapters.forecast_to_prediction import to_prediction
from sigforge.application.strategy_engine.contract import (
    EconomicOpportunityContext,
    MarketContext,
    ResearchAlphaContext,
    RiskContext,
    StrategyAction,
    StrategyContext,
    StrategyRejectionReason,
)
from sigforge.application.strategy_engine.engine import StrategyEngine
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.schema import Forecast, RawForecast
from sigforge.layer7_evolution.alpha.orderbook_alpha import OrderbookSignal
from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalRuntimeBridge


def _signal(**overrides):
    base = dict(
        hypothesis_id="H01",
        bias="long",
        confidence=0.7,
        composite_score=1.2,
        factors={"ob_ofi_1m": 0.8},
        symbol="BTC/USDT",
    )
    base.update(overrides)
    return OrderbookSignal(**base)


def _raw(model_id: str, prob: float | None, confidence: float) -> RawForecast:
    return RawForecast(
        forecast_price=Decimal("100"),
        forecast_return=0.01,
        confidence=confidence,
        volatility=0.02,
        risk_score=0.3,
        trend="up",
        horizon=6,
        model_id=model_id,
        direction_prob=prob,
    )


def test_bridge_rejects_missing_symbol_fail_closed() -> None:
    bridge = AlphaSignalRuntimeBridge()
    with pytest.raises(ValueError, match="symbol missing"):
        bridge.from_orderbook_signal(_signal(symbol=""), horizon=6)


def test_bridge_rejects_missing_hypothesis_fail_closed() -> None:
    bridge = AlphaSignalRuntimeBridge()
    with pytest.raises(ValueError, match="hypothesis_id missing"):
        bridge.from_orderbook_signal(_signal(hypothesis_id=""), horizon=6)


def test_bridge_identity_carries_horizon_no_silent_collision() -> None:
    bridge = AlphaSignalRuntimeBridge()
    ref6 = bridge.from_orderbook_signal(_signal(), horizon=6).alpha_ref
    ref12 = bridge.from_orderbook_signal(_signal(), horizon=12).alpha_ref
    assert ref6 != ref12
    assert ref6.endswith("_6")
    assert ref12.endswith("_12")


def test_bridge_keeps_identity_and_never_invents_edge() -> None:
    bridge = AlphaSignalRuntimeBridge()
    out = bridge.from_orderbook_signal(_signal(), horizon=6, model_id="model_a")
    assert out.symbol == "BTC/USDT"
    assert out.hypothesis_id == "H01"
    assert out.expected_edge_bps is None  # never invented


def test_ensemble_ignores_missing_direction_prob_no_05_fill() -> None:
    engine = ForecastEngine()
    # Model B carries weight but no probability: it must not dilute A toward 0.5.
    merged = engine._ensemble(
        [_raw("a", 0.9, 0.5), _raw("b", None, 0.9)],
        "BTC/USDT",
        {"a": "ok", "b": "ok"},
    )
    assert merged.direction_prob == pytest.approx(0.9)


def test_ensemble_all_missing_probability_stays_none() -> None:
    engine = ForecastEngine()
    merged = engine._ensemble(
        [_raw("a", None, 0.5), _raw("b", None, 0.9)],
        "BTC/USDT",
        {"a": "ok", "b": "ok"},
    )
    assert merged.direction_prob is None


def test_prediction_keeps_missing_probability_and_degrades() -> None:
    forecast = Forecast(
        symbol="BTC/USDT",
        forecast_price=Decimal("100"),
        forecast_return=0.01,
        confidence=0.6,
        volatility=0.02,
        risk_score=0.3,
        trend="up",
        horizon=6,
        direction_prob=None,
    )
    prediction = to_prediction(forecast)
    assert prediction.probability is None  # never silently 0.5
    assert "missing_direction_probability" in prediction.extensions["degrade_reasons"]


def test_signal_cannot_substitute_strategy_authority() -> None:
    now = datetime.now(timezone.utc)
    ctx = StrategyContext(
        market=MarketContext(symbol="BTC/USDT", timestamp=now, regime="trending"),
        research=ResearchAlphaContext(
            probability=Decimal("0.65"),
            expected_net_edge_bps=Decimal("25"),
            confidence=Decimal("0.7"),
            horizon=6,
        ),
        opportunity=EconomicOpportunityContext(certification_status=None),
        risk=RiskContext(equity_usdt=Decimal("200")),
    )
    decision = StrategyEngine().decide(ctx)
    assert decision.action == StrategyAction.REJECT
    assert decision.rejection_reason == StrategyRejectionReason.CERTIFICATION_REQUIRED


def test_gate_inputs_still_filters_by_symbol_and_regime() -> None:
    from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput

    bridge = AlphaSignalRuntimeBridge()
    inputs = [
        AlphaSignalInput(
            alpha_ref="ob_H01_BTC_USDT_6",
            symbol="BTC/USDT",
            horizon=6,
            expected_edge_bps=None,
            composite_factor_score=1.2,
            regime="trending",
            source="orderbook",
            evidence_fingerprints={},
            model_id="m",
            hypothesis_id="H01",
        )
    ]
    assert len(bridge.gate_inputs(inputs, symbol="BTC/USDT", regime="trending")) == 1
    assert bridge.gate_inputs(inputs, symbol="BTC/USDT", regime="ranging") == []
    assert bridge.gate_inputs(inputs, symbol="ETH/USDT", regime="trending") == []


def test_namespace_signal_without_symbol_is_rejected() -> None:
    bridge = AlphaSignalRuntimeBridge()
    bare = SimpleNamespace(symbol="", hypothesis_id="H01", composite_score=1.0)
    with pytest.raises(ValueError, match="symbol missing"):
        bridge.from_orderbook_signal(bare, horizon=6)
