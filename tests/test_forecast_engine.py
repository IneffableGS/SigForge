import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer1_data.models import MarketSnapshot, OHLCVBar
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer2_forecast.models.kronos import KronosForecastModel
from sigforge.layer2_forecast.models.structural import StructuralForecastModel


@pytest.fixture
def snapshot():
    return MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        ohlcv=[
            OHLCVBar(
                timestamp=1,
                open=100.0,
                high=101.0,
                low=99.0,
                close=100.5,
                volume=1.0,
            )
        ],
    )


@pytest.mark.asyncio
async def test_forecast_engine_single_model(snapshot):
    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    result = await engine.forecast("BTC/USDT", snapshot, horizon=5, publish=False)
    assert result.symbol == "BTC/USDT"
    assert "heuristic" in result.model_ensemble


@pytest.mark.asyncio
async def test_forecast_engine_ensemble(snapshot):
    engine = ForecastEngine()
    engine.register(HeuristicForecastModel())
    engine.register(StructuralForecastModel())
    result = await engine.forecast(
        "BTC/USDT",
        snapshot,
        horizon=5,
        models=["heuristic", "structural"],
        publish=False,
    )
    assert len(result.model_ensemble) == 2


@pytest.mark.asyncio
async def test_forecast_engine_publishes_event(snapshot):
    bus = InProcessEventBus()
    captured = []

    async def handler(event):
        captured.append(event)

    bus.subscribe(EventType.FORECAST, handler)
    engine = ForecastEngine(bus=bus)
    engine.register(HeuristicForecastModel())
    await engine.forecast("BTC/USDT", snapshot, trace_id="fc-001")
    assert captured[0].event_type == EventType.FORECAST
    assert captured[0].trace_id == "fc-001"


@pytest.mark.asyncio
async def test_kronos_falls_back_without_model_code(snapshot):
    model = KronosForecastModel(repo_path="__missing__", auto_clone=False)
    raw = await model.predict(snapshot, horizon=3)
    assert raw.model_id == "kronos-small"
    assert raw.details.get("fallback") is True
