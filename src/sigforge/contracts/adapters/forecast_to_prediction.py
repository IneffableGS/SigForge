from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sigforge.contracts.prediction import ModelOutput, Prediction, PredictionDirection
from sigforge.layer2_forecast.schema import Forecast

_DIRECTION_BY_TREND = {
    "up": PredictionDirection.LONG,
    "down": PredictionDirection.SHORT,
    "flat": PredictionDirection.NEUTRAL,
}
_MISSING_PROBABILITY_CONFIDENCE_FACTOR = 0.5


def _to_model_output(model_name: str, payload: Any) -> ModelOutput:
    if not isinstance(payload, dict):
        return ModelOutput(model_name=model_name, value=payload)

    return ModelOutput(
        model_name=model_name,
        value=payload.get("forecast_return", payload.get("value")),
        confidence=payload.get("confidence"),
        details=payload.get("details", {}),
    )


def to_prediction(forecast: Forecast) -> Prediction:
    """Map a layer-two forecast into the prediction contract."""
    confidence = forecast.confidence
    extensions: dict[str, Any] = {
        "forecast_price": str(forecast.forecast_price),
        "volatility": forecast.volatility,
        "risk_score": forecast.risk_score,
        "forecast_path": forecast.forecast_path,
        "quantiles": forecast.quantiles,
        "term_structure": [
            item.model_dump(mode="json") for item in forecast.term_structure
        ],
        "term_consistency": forecast.term_consistency,
    }
    if (
        forecast.direction_prob is None
        and _DIRECTION_BY_TREND[forecast.trend] is not PredictionDirection.NEUTRAL
    ):
        confidence *= _MISSING_PROBABILITY_CONFIDENCE_FACTOR
        extensions["degrade_reason"] = "missing_direction_probability"

    return Prediction(
        prediction_id=str(uuid4()),
        symbol=forecast.symbol,
        horizon=str(forecast.horizon),
        asof=datetime.now(timezone.utc),
        direction=_DIRECTION_BY_TREND[forecast.trend],
        probability=forecast.direction_prob,
        confidence=confidence,
        expected_return=forecast.forecast_return,
        model_outputs=[
            _to_model_output(model_name, payload)
            for model_name, payload in forecast.model_ensemble.items()
        ],
        model_health=forecast.model_health.copy(),
        extensions=extensions,
    )
