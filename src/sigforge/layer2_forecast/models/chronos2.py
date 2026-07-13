from __future__ import annotations

import math
from decimal import Decimal

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.schema import RawForecast
from sigforge.layer2_forecast.training.chronos_inference import (
    DEFAULT_CHRONOS2_REPO,
    chronos2_forecast_closes,
    chronos_load_error,
    chronos_to_direction_prob,
)


class Chronos2ForecastModel:
    """Amazon Chronos-2 zero-shot forecast (``chronos-forecasting`` package)."""

    model_id = "chronos-2"

    def __init__(
        self,
        *,
        repo_id: str = DEFAULT_CHRONOS2_REPO,
        device: str = "cpu",
        max_context: int = 512,
        fallback: HeuristicForecastModel | None = None,
    ) -> None:
        self._repo_id = repo_id
        self._device = device
        self._max_context = max_context
        self._fallback = fallback or HeuristicForecastModel()

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        closes = [float(b.close) for b in snapshot.ohlcv or []]
        result = chronos2_forecast_closes(
            closes,
            horizon,
            repo_id=self._repo_id,
            device=self._device,
            max_context=self._max_context,
        )
        if result is None:
            raw = await self._fallback.predict(snapshot, horizon)
            return raw.model_copy(
                update={
                    "model_id": self.model_id,
                    "details": {
                        **raw.details,
                        "engine": "heuristic_fallback",
                        "fallback": True,
                        "chronos_error": chronos_load_error(),
                    },
                }
            )

        vol = 0.02
        if len(closes) > 5:
            window = closes[-20:]
            mean = sum(window) / len(window)
            variance = sum((x - mean) ** 2 for x in window) / len(window)
            vol = math.sqrt(variance) / mean if mean else 0.02

        forecast_return = result.forecast_return
        last = result.last_close
        direction_prob = chronos_to_direction_prob(forecast_return, vol)
        if forecast_return > 0.002:
            trend = "up"
        elif forecast_return < -0.002:
            trend = "down"
        else:
            trend = "flat"

        p50 = last * (1 + forecast_return)
        band = last * vol * math.sqrt(max(horizon, 1))
        confidence = min(0.9, 0.45 + abs(forecast_return) * 8)
        quantiles = result.quantiles or {
            "p10": p50 - band,
            "p50": p50,
            "p90": p50 + band,
        }

        return RawForecast(
            forecast_price=Decimal(str(p50)),
            forecast_return=forecast_return,
            confidence=confidence,
            volatility=vol,
            risk_score=min(vol * 4, 1.0),
            trend=trend,
            horizon=horizon,
            model_id=self.model_id,
            direction_prob=direction_prob,
            forecast_path=result.forecast_path,
            quantiles=quantiles,
            details={"engine": result.engine},
        )
