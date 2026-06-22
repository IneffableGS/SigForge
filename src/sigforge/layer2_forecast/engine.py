from __future__ import annotations

from decimal import Decimal
from typing import TYPE_CHECKING

from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.core.observability.trace import new_trace_id
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.base import ForecastModel
from sigforge.layer2_forecast.schema import Forecast, RawForecast

if TYPE_CHECKING:
    from sigforge.core.event_bus.protocol import EventBus


class ForecastEngine:
    def __init__(self, bus: EventBus | None = None) -> None:
        self._models: dict[str, ForecastModel] = {}
        self._bus = bus

    def register(self, model: ForecastModel) -> None:
        self._models[model.model_id] = model

    async def forecast(
        self,
        symbol: str,
        snapshot: MarketSnapshot,
        horizon: int = 12,
        models: list[str] | None = None,
        *,
        trace_id: str | None = None,
        publish: bool = True,
    ) -> Forecast:
        selected = models or list(self._models.keys())
        if not selected:
            raise ValueError("No forecast models registered")

        raws: list[RawForecast] = []
        for model_id in selected:
            model = self._models.get(model_id)
            if model is None:
                continue
            raws.append(await model.predict(snapshot, horizon))

        if not raws:
            raise ValueError("No matching forecast models found")

        merged = self._ensemble(raws, symbol)
        trace = trace_id or new_trace_id()

        if publish and self._bus is not None:
            await self._bus.publish(
                Event(
                    event_type=EventType.FORECAST,
                    trace_id=trace,
                    source="layer2_forecast.engine",
                    payload=merged.model_dump(mode="json"),
                )
            )

        return merged

    def _ensemble(self, raws: list[RawForecast], symbol: str) -> Forecast:
        if len(raws) == 1:
            raw = raws[0]
            return Forecast(
                symbol=symbol,
                forecast_price=raw.forecast_price,
                forecast_return=raw.forecast_return,
                confidence=raw.confidence,
                volatility=raw.volatility,
                risk_score=raw.risk_score,
                trend=raw.trend,
                horizon=raw.horizon,
                model_ensemble={raw.model_id: raw.model_dump(mode="json")},
            )

        weights = [max(r.confidence, 0.01) for r in raws]
        total_w = sum(weights)
        forecast_return = sum(r.forecast_return * w for r, w in zip(raws, weights)) / total_w
        confidence = sum(r.confidence * w for r, w in zip(raws, weights)) / total_w
        volatility = sum(r.volatility * w for r, w in zip(raws, weights)) / total_w
        risk_score = sum(r.risk_score * w for r, w in zip(raws, weights)) / total_w
        price_sum = sum(float(r.forecast_price) * w for r, w in zip(raws, weights))
        forecast_price = Decimal(str(price_sum / total_w))

        trend_votes = {"up": 0.0, "down": 0.0, "flat": 0.0}
        for raw, w in zip(raws, weights):
            trend_votes[raw.trend] += w
        trend = max(trend_votes, key=trend_votes.get)

        return Forecast(
            symbol=symbol,
            forecast_price=forecast_price,
            forecast_return=forecast_return,
            confidence=confidence,
            volatility=volatility,
            risk_score=risk_score,
            trend=trend,
            horizon=raws[0].horizon,
            model_ensemble={r.model_id: r.model_dump(mode="json") for r in raws},
        )
