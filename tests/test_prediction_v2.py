from __future__ import annotations

from datetime import datetime, timezone

from sigforge.contracts.prediction import Prediction, PredictionDirection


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