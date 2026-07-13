"""Unit tests for Chronos-2 adapter (no heavy weight download)."""

from __future__ import annotations

import pytest

from sigforge.core.config.settings import Chronos2Settings, ForecastSettings
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.chronos2 import Chronos2ForecastModel
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer2_forecast.training.chronos_inference import reset_chronos_runtime_for_tests


def _snap(n: int = 40) -> MarketSnapshot:
    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        ohlcv=[
            OHLCVBar(
                timestamp=1_700_000_000_000 + i * 3_600_000,
                open=100.0 + i,
                high=101.0 + i,
                low=99.0 + i,
                close=100.5 + i,
                volume=10.0,
            )
            for i in range(n)
        ],
    )


@pytest.mark.asyncio
async def test_chronos2_falls_back_without_package(monkeypatch):
    reset_chronos_runtime_for_tests()

    def _boom(*_a, **_k):
        raise ImportError("no chronos")

    monkeypatch.setattr(
        "sigforge.layer2_forecast.training.chronos_inference._get_pipeline",
        lambda *_a, **_k: None,
    )
    raw = await Chronos2ForecastModel().predict(_snap(), 6)
    assert raw.model_id == "chronos-2"
    assert raw.details.get("engine") == "heuristic_fallback"


def test_register_chronos2_when_enabled():
    engine = ForecastEngine()
    hints = register_forecast_models(
        engine,
        ForecastSettings(
            models=["chronos-2"],
            chronos2=Chronos2Settings(enabled=True),
        ),
    )
    assert "chronos-2" in engine._models
    # hint optional if package installed
    assert isinstance(hints, list)
