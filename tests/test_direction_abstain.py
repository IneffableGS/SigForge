"""OI-11 step 2: the fused direction probability abstains without qualified models."""

from __future__ import annotations

import asyncio
from decimal import Decimal

from sigforge.core.config.settings import ForecastEnsembleSettings
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.schema import RawForecast


class _Model:
    def __init__(self, model_id: str, prob: float | None) -> None:
        self.model_id = model_id
        self._prob = prob

    async def predict(self, snapshot, horizon):
        return RawForecast(model_id=self.model_id, symbol=snapshot.symbol, forecast_price=Decimal("101"),
                           forecast_return=0.01, confidence=0.6, volatility=0.02, risk_score=0.3,
                           trend="up", horizon=horizon, direction_prob=self._prob)


def _snapshot() -> MarketSnapshot:
    bars = [OHLCVBar(timestamp=1_700_000_000_000 + i * 3_600_000, open=100, high=101, low=99, close=100,
                     volume=1) for i in range(60)]
    return MarketSnapshot(symbol="BTC/USDT", ohlcv=bars)


def _engine(qualified) -> ForecastEngine:
    engine = ForecastEngine()
    engine.register(_Model("heuristic", 0.7))
    engine.register(_Model("ml-direction", 0.4))
    engine.set_direction_qualified_models(qualified)
    return engine


def _fc(engine):
    return asyncio.run(engine.forecast("BTC/USDT", _snapshot(), horizon=12))


def test_default_setting_abstains() -> None:
    assert ForecastEnsembleSettings().direction_qualified_models == []
    fc = _fc(_engine([]))
    assert fc.direction_prob is None
    assert fc.direction_prob_status == "abstain: no model with qualified direction skill"
    assert fc.trend == "up" and fc.forecast_return  # the rest of the forecast is unaffected


def test_only_qualified_models_contribute() -> None:
    fc = _fc(_engine(["ml-direction"]))
    assert fc.direction_prob == 0.4 and fc.direction_prob_status == "qualified: ml-direction"


def test_no_gating_keeps_the_legacy_average() -> None:
    fc = _fc(_engine(None))
    assert fc.direction_prob is not None and 0.4 < fc.direction_prob < 0.7
    assert fc.direction_prob_status is None
