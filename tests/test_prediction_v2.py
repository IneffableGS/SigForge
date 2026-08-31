from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.adapters.forecast_to_prediction import to_prediction
from sigforge.contracts.prediction import Prediction, PredictionDirection
from sigforge.layer2_forecast.schema import Forecast


def test_prediction_has_v2_fields_with_defaults():
    p = Prediction(
        prediction_id="x",
        symbol="BTC/USDT",
        horizon="12",
        asof=datetime.now(timezone.utc),
        direction=PredictionDirection.LONG,
        confidence=0.6,
        expected_return=0.03,
    )
    assert p.expected_drawdown is None
    assert p.regime_probability == {}


def test_prediction_accepts_v2_values():
    p = Prediction(
        prediction_id="x",
        symbol="BTC/USDT",
        horizon="12",
        asof=datetime.now(timezone.utc),
        direction=PredictionDirection.LONG,
        confidence=0.6,
        expected_return=0.03,
        expected_drawdown=0.019,
        regime_probability={"trending": 1.0},
    )
    assert p.expected_drawdown == 0.019
    assert p.regime_probability == {"trending": 1.0}


def _forecast(**kw) -> Forecast:
    base = dict(
        symbol="BTC/USDT",
        forecast_price=Decimal("100"),
        forecast_return=0.03,
        confidence=0.6,
        volatility=0.02,
        risk_score=0.3,
        trend="up",
        horizon=12,
        quantiles={"p10": 98.0, "p50": 100.0, "p90": 103.0},
        direction_prob=0.6,
    )
    base.update(kw)
    return Forecast(**base)


def test_drawdown_from_p10_for_long():
    pred = to_prediction(_forecast(), regime="trending")
    assert abs(pred.expected_drawdown - 0.02) < 1e-9
    assert pred.regime_probability == {"trending": 1.0}


def test_drawdown_from_p90_for_short():
    pred = to_prediction(_forecast(trend="down"), regime="ranging")
    assert abs(pred.expected_drawdown - 0.03) < 1e-9


def test_regime_none_degrades_to_unknown():
    pred = to_prediction(_forecast())
    assert pred.regime_probability == {"unknown": 1.0}
    assert "missing_regime" in pred.extensions["degrade_reasons"]


def test_missing_quantiles_yields_none_drawdown():
    pred = to_prediction(_forecast(quantiles={}), regime="trending")
    assert pred.expected_drawdown is None
    assert "drawdown_unavailable" in pred.extensions["degrade_reasons"]


def test_flat_trend_has_no_drawdown():
    pred = to_prediction(_forecast(trend="flat"), regime="ranging")
    assert pred.expected_drawdown is None
    assert "drawdown_unavailable" in pred.extensions["degrade_reasons"]


def test_malformed_quantile_unavailable():
    pred = to_prediction(
        _forecast(quantiles={"p10": 101.0, "p50": 100.0, "p90": 103.0}),
        regime="trending",
    )
    assert pred.expected_drawdown is None
    assert "drawdown_unavailable" in pred.extensions["degrade_reasons"]


def test_missing_direction_prob_recorded_in_reasons():
    f = _forecast(direction_prob=None, trend="up")
    pred = to_prediction(f, regime="trending")
    assert pred.extensions.get("degrade_reason") == "missing_direction_probability"
    assert "missing_direction_probability" in pred.extensions["degrade_reasons"]
