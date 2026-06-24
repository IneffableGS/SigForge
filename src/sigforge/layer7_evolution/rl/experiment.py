from __future__ import annotations

from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer7_evolution.rl.trainer import GPUPositionSizingTrainer


class PositionSizingExperiment:
    """Gated RL position-sizing experiment — PPO on GPU when SB3/torch available."""

    def __init__(
        self,
        forecast_store: ForecastStore,
        *,
        min_forecasts: int = 100,
        timesteps: int = 10_000,
        device: str = "auto",
    ) -> None:
        self._store = forecast_store
        self._min = min_forecasts
        self._trainer = GPUPositionSizingTrainer(timesteps=timesteps, device=device)

    def eligible(self) -> bool:
        return self._store.record_count() >= self._min

    async def run(self) -> dict:
        if not self.eligible():
            return {
                "status": "skipped",
                "reason": f"need >= {self._min} forecast records",
                "policy": None,
            }
        dataset = str(self._store._path)
        result = await self._trainer.train(dataset)
        result["status"] = "experiment"
        result["experiment"] = "position_sizing_v0"
        return result
