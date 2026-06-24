from __future__ import annotations

import math
from decimal import Decimal

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import RawForecast
from sigforge.layer2_forecast.training.extended_features import extract_extended_features
from sigforge.layer2_forecast.training.ohlcv_features import extract_ohlcv_features, features_vector
from sigforge.layer2_forecast.training.timesfm_inference import (
    TimesFmForecastResult,
    timesfm_forecast_closes,
    timesfm_to_direction_prob,
)


def build_raw_forecast_from_timesfm(
    *,
    model_id: str,
    snapshot: MarketSnapshot,
    horizon: int,
    result: TimesFmForecastResult,
    engine: str = "timesfm",
) -> RawForecast:
    closes = [b.close for b in snapshot.ohlcv or []]
    vol = 0.02
    if len(closes) > 5:
        window = closes[-20:]
        mean = sum(window) / len(window)
        variance = sum((x - mean) ** 2 for x in window) / len(window)
        vol = math.sqrt(variance) / mean if mean else 0.02

    forecast_return = result.forecast_return
    last = result.last_close
    direction_prob = timesfm_to_direction_prob(forecast_return, vol)

    if forecast_return > 0.002:
        trend = "up"
    elif forecast_return < -0.002:
        trend = "down"
    else:
        trend = "flat"

    p50 = last * (1 + forecast_return)
    band = last * vol * math.sqrt(horizon)
    confidence = min(0.9, 0.45 + abs(forecast_return) * 8)

    return RawForecast(
        forecast_price=Decimal(str(p50)),
        forecast_return=forecast_return,
        confidence=confidence,
        volatility=vol,
        risk_score=min(vol * 4, 1.0),
        trend=trend,
        horizon=horizon,
        model_id=model_id,
        direction_prob=direction_prob,
        forecast_path=result.forecast_path,
        quantiles={"p10": p50 - band, "p50": p50, "p90": p50 + band},
        details={"engine": result.engine},
    )


async def predict_with_timesfm_or_heuristic(
    *,
    model_id: str,
    snapshot: MarketSnapshot,
    horizon: int,
    heuristic_model,
    repo_id: str | None = None,
    max_context: int = 1024,
) -> RawForecast:
    from sigforge.layer2_forecast.training.timesfm_inference import DEFAULT_TIMESFM_REPO

    closes = [b.close for b in snapshot.ohlcv or []]
    tfm = timesfm_forecast_closes(
        closes,
        horizon,
        repo_id=repo_id or DEFAULT_TIMESFM_REPO,
        max_context=max_context,
    )
    if tfm is not None:
        return build_raw_forecast_from_timesfm(
            model_id=model_id,
            snapshot=snapshot,
            horizon=horizon,
            result=tfm,
            engine=tfm.engine,
        )
    from sigforge.layer2_forecast.training.timesfm_inference import timesfm_load_error

    raw = await heuristic_model.predict(snapshot, horizon)
    return raw.model_copy(
        update={
            "model_id": model_id,
            "details": {
                **raw.details,
                "engine": "heuristic_fallback",
                "timesfm_error": timesfm_load_error(),
            },
        }
    )
