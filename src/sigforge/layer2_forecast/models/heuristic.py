from __future__ import annotations

import math
from decimal import Decimal

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import RawForecast


class HeuristicForecastModel:
    """CPU-friendly baseline — momentum + volatility from OHLCV (tests + fallback)."""

    model_id = "heuristic"

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        if not snapshot.ohlcv:
            return RawForecast(
                forecast_price=Decimal("0"),
                forecast_return=0.0,
                confidence=0.0,
                volatility=0.0,
                risk_score=0.5,
                trend="flat",
                horizon=horizon,
                model_id=self.model_id,
                details={"reason": "no_ohlcv"},
            )

        closes = [bar.close for bar in snapshot.ohlcv]
        last = closes[-1]
        window = closes[-min(len(closes), 20) :]
        mean = sum(window) / len(window)
        variance = sum((x - mean) ** 2 for x in window) / len(window)
        volatility = math.sqrt(variance) / mean if mean else 0.0

        ret = (last - window[0]) / window[0] if window[0] else 0.0
        forecast_return = ret * (horizon / max(len(window), 1))
        forecast_price = Decimal(str(last * (1 + forecast_return)))

        if forecast_return > 0.005:
            trend = "up"
        elif forecast_return < -0.005:
            trend = "down"
        else:
            trend = "flat"

        confidence = min(0.85, 0.4 + abs(forecast_return) * 10)
        risk_score = min(1.0, volatility * 5 + (0.2 if abs(forecast_return) > 0.05 else 0.0))
        direction_prob = max(min(0.5 + forecast_return * 5, 0.95), 0.05)
        step = forecast_return / max(horizon, 1)
        forecast_path = [last * (1 + step * (i + 1)) for i in range(horizon)]
        band = last * volatility * math.sqrt(horizon) if volatility else last * 0.01
        p50 = last * (1 + forecast_return)
        quantiles = {"p10": p50 - band, "p50": p50, "p90": p50 + band}

        return RawForecast(
            forecast_price=forecast_price,
            forecast_return=forecast_return,
            confidence=confidence,
            volatility=volatility,
            risk_score=risk_score,
            trend=trend,
            horizon=horizon,
            model_id=self.model_id,
            direction_prob=direction_prob,
            forecast_path=forecast_path,
            quantiles=quantiles,
            details={"last_close": last, "window": len(window)},
        )
