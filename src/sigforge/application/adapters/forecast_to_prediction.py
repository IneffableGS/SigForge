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


def _expected_drawdown(forecast: Forecast) -> tuple[float | None, str | None]:
    q = forecast.quantiles or {}
    p50 = q.get("p50")
    if p50 in (None, 0):
        return None, "drawdown_unavailable"
    if forecast.trend == "up":
        p_lo = q.get("p10")
        if p_lo is None:
            return None, "drawdown_unavailable"
        downside = p50 - p_lo
        if downside <= 0:
            return None, "drawdown_unavailable"
        return downside / p50, None
    if forecast.trend == "down":
        p_hi = q.get("p90")
        if p_hi is None:
            return None, "drawdown_unavailable"
        downside = p_hi - p50
        if downside <= 0:
            return None, "drawdown_unavailable"
        return downside / p50, None
    return None, "drawdown_unavailable"


def expected_drawdown_from_forecast(forecast: Forecast) -> float | None:
    """Public drawdown magnitude used by the production AlphaGate path (S1-B).

    Same quantile derivation as ``_expected_drawdown``; returns only the
    magnitude (None when unavailable). Defensive: never raises, so the gate
    path can never break analysis. Additive — no behavior change.
    """
    try:
        value, _reason = _expected_drawdown(forecast)
        return value
    except (AttributeError, TypeError, ValueError):
        return None


def _regime_probability(regime: str | None) -> tuple[dict[str, float], str | None]:
    if regime is None:
        return {"unknown": 1.0}, "missing_regime"
    return {regime: 1.0}, None


def _append_degrade_reason(extensions: dict, reason: str) -> None:
    reasons = extensions.setdefault("degrade_reasons", [])
    if reason not in reasons:
        reasons.append(reason)


def to_prediction(
    forecast: Forecast,
    *,
    regime: str | None = None,
    regime_probability: dict[str, float] | None = None,
    sentiment: dict | None = None,
    event_shock: dict | None = None,
) -> Prediction:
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
        _append_degrade_reason(extensions, "missing_direction_probability")

    drawdown, drawdown_flag = _expected_drawdown(forecast)
    if drawdown_flag:
        _append_degrade_reason(extensions, drawdown_flag)
    if regime_probability:
        regime_prob, regime_flag = regime_probability, None
    else:
        regime_prob, regime_flag = _regime_probability(regime)
    if regime_flag:
        _append_degrade_reason(extensions, regime_flag)

    if sentiment is not None:
        extensions["sentiment_assessment"] = sentiment
    if event_shock is not None:
        extensions["event_shock"] = event_shock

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
        expected_drawdown=drawdown,
        regime_probability=regime_prob,
        extensions=extensions,
    )
