from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.schema import RawForecast


class ChronosForecastModel:
    model_id = "chronos"

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        raw = await HeuristicForecastModel().predict(snapshot, horizon)
        return raw.model_copy(
            update={"model_id": self.model_id, "details": {**raw.details, "status": "placeholder"}}
        )


class TimesFMForecastModel:
    model_id = "timesfm"

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        raw = await HeuristicForecastModel().predict(snapshot, horizon)
        return raw.model_copy(
            update={"model_id": self.model_id, "details": {**raw.details, "status": "placeholder"}}
        )


class TimeGPTForecastModel:
    model_id = "timegpt"

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        raw = await HeuristicForecastModel().predict(snapshot, horizon)
        return raw.model_copy(
            update={"model_id": self.model_id, "details": {**raw.details, "status": "placeholder"}}
        )
