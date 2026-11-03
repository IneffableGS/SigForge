from __future__ import annotations

from decimal import Decimal

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.base import ForecastModel
from sigforge.layer2_forecast.schema import RawForecast


class EventMarketModel:
    """Forecast layer event leg — optional Polymarket-style implied probability from snapshot metadata."""

    model_id = "event-market"

    def __init__(self, *, default_prob: float = 0.5) -> None:
        self._default_prob = default_prob

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        events = snapshot.metadata.get("prediction_markets") or {}
        symbol_key = snapshot.symbol.replace("/", "").lower()
        prob = events.get(symbol_key) or events.get("btc") or events.get("default")
        if prob is None:
            price = snapshot.ohlcv[-1].close if snapshot.ohlcv else 100.0
            return RawForecast(
                model_id=self.model_id,
                forecast_price=Decimal(str(price)),
                forecast_return=0.0,
                confidence=0.0,
                volatility=0.03,
                risk_score=0.4,
                trend="flat",
                horizon=horizon,
                direction_prob=0.5,
                details={
                    "source": "unavailable",
                    "status": "skipped",
                    "reason": "no_prediction_market_data",
                },
            )
        source = "prediction_market"
        prob = float(prob)

        price = snapshot.ohlcv[-1].close if snapshot.ohlcv else 100.0
        forecast_return = (prob - 0.5) * 0.04 * (horizon / 12)
        trend = "up" if forecast_return > 0.001 else "down" if forecast_return < -0.001 else "flat"

        return RawForecast(
            model_id=self.model_id,
            forecast_price=Decimal(str(price * (1 + forecast_return))),
            forecast_return=forecast_return,
            confidence=0.45 + abs(prob - 0.5),
            volatility=0.03,
            risk_score=0.4,
            trend=trend,
            horizon=horizon,
            direction_prob=prob,
            details={"source": source, "event_prob": prob},
        )
