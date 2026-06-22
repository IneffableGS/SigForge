from __future__ import annotations

from typing import Protocol, runtime_checkable

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.schema import RawForecast


@runtime_checkable
class ForecastModel(Protocol):
    model_id: str

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast: ...
