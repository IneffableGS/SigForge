from __future__ import annotations

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.models.timesfm_runtime import predict_with_timesfm_or_heuristic
from sigforge.layer2_forecast.schema import RawForecast


class TimesFmHeuristicAliasModel:
    """TimesFM wrapper — prefer registry id ``macro-timesfm`` with ``timesfm.enabled``."""

    model_id = "timesfm"

    async def predict(self, snapshot: MarketSnapshot, horizon: int) -> RawForecast:
        return await predict_with_timesfm_or_heuristic(
            model_id=self.model_id,
            snapshot=snapshot,
            horizon=horizon,
            heuristic_model=HeuristicForecastModel(),
        )


class TimesFMForecastModel(TimesFmHeuristicAliasModel):
    """Explicit TimesFM/heuristic alias (same runtime as ``TimesFmHeuristicAliasModel``)."""

    model_id = "timesfm"
