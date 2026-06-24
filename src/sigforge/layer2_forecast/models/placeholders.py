from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.models.timegpt import TimeGPTForecastModel
from sigforge.layer2_forecast.models.timesfm_runtime import predict_with_timesfm_or_heuristic
from sigforge.layer2_forecast.schema import RawForecast


class TimesFmHeuristicAliasModel:
    """TimesFM wrapper — NOT Amazon Chronos. Use model_id ``timesfm`` or enable ``macro-timesfm``."""

    model_id = "timesfm"

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        return await predict_with_timesfm_or_heuristic(
            model_id=self.model_id,
            snapshot=snapshot,
            horizon=horizon,
            heuristic_model=HeuristicForecastModel(),
        )


class ChronosForecastModel(TimesFmHeuristicAliasModel):
    """Deprecated alias — this is **not** Amazon Chronos; it delegates to TimesFM/heuristic."""

    model_id = "chronos"


class TimesFMForecastModel(TimesFmHeuristicAliasModel):
    """Explicit TimesFM/heuristic alias (same runtime as ``TimesFmHeuristicAliasModel``)."""

    model_id = "timesfm"
