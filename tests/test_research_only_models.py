"""HG-AUDIT-1025-03: research-only models run and report but carry weight 0."""

from decimal import Decimal

import pytest

from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.schema import RawForecast


class _Fixed:
    def __init__(self, model_id: str, ret: float, prob: float) -> None:
        self.model_id = model_id
        self._ret, self._prob = ret, prob

    async def predict(self, snapshot, horizon):
        return RawForecast(
            forecast_price=Decimal("100"), forecast_return=self._ret, confidence=0.6, volatility=0.01,
            risk_score=0.2, trend="up" if self._ret > 0 else "down", horizon=horizon, model_id=self.model_id,
            direction_prob=self._prob, forecast_path=[100.0 * (1 + self._ret)], quantiles={"p50": 100.0},
        )


def _snapshot():
    return MarketSnapshot(symbol="BTC/USDT", timeframe="1h",
                          ohlcv=[OHLCVBar(timestamp=1, open=100, high=101, low=99, close=100, volume=1)])


def _engine(research_only=("ml-direction",)):
    engine = ForecastEngine()
    engine.register(_Fixed("heuristic", 0.01, 0.6))
    engine.register(_Fixed("structural", 0.03, 0.8))
    engine.register(_Fixed("ml-direction", -0.5, 0.01))
    engine.configure_ensemble(research_only_models=research_only)
    return engine


@pytest.mark.asyncio
async def test_research_only_model_is_reported_but_not_fused():
    fused = await _engine().forecast("BTC/USDT", _snapshot(), horizon=6, publish=False)
    baseline = await _engine(research_only=()).forecast("BTC/USDT", _snapshot(), horizon=6, publish=False)
    # Only heuristic + structural (equal confidence) are fused.
    assert fused.forecast_return == pytest.approx(0.02)
    assert fused.direction_prob == pytest.approx(0.7)
    assert fused.trend == "up"
    assert fused.forecast_path == [pytest.approx(102.0)]
    # Still visible for research and health checks.
    assert set(fused.model_ensemble) == {"heuristic", "structural", "ml-direction"}
    assert fused.model_health["ml-direction"] == "ok"
    # Without the setting ml-direction's -50% would have moved the forecast.
    assert baseline.forecast_return < 0


@pytest.mark.asyncio
async def test_only_research_only_models_fails_closed():
    engine = ForecastEngine()
    engine.register(_Fixed("ml-direction", 0.02, 0.7))
    engine.configure_ensemble(research_only_models=["ml-direction"])
    with pytest.raises(ValueError, match="No decision-eligible forecast model"):
        await engine.forecast("BTC/USDT", _snapshot(), horizon=6, publish=False)


def test_default_config_keeps_ml_direction_out_of_the_fusion():
    settings = load_sigforge_settings("config")
    # HG-BATCH-1026: retired from the default ensemble altogether (OI-11 step 5)
    assert "ml-direction" not in settings.forecast.models
    assert settings.forecast.ensemble.research_only_models == []
    assert settings.forecast.ensemble.direction_qualified_models == []
    assert "kronos-small" not in settings.forecast.models  # HG-AUDIT-1025-02
