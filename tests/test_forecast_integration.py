import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from sigforge.layer1_data.sources.social import StaticSocialSource
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.persistence.event_store import SQLiteEventStore


@pytest.mark.asyncio
async def test_l1_to_l2_forecast_pipeline_replay(tmp_path):
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)

    hub = MarketDataHub(bus=bus)
    bars = [
        {
            "timestamp": 1_700_000_000_000 + i * 3_600_000,
            "open": 100 + i,
            "high": 101 + i,
            "low": 99 + i,
            "close": 100.5 + i,
            "volume": 10.0,
        }
        for i in range(25)
    ]
    hub.register(StaticOHLCVSource(bars))
    hub.register(StaticSocialSource(fear_greed_index=50))

    engine = ForecastEngine(bus=bus)
    engine.register(HeuristicForecastModel())

    trace_id = "pipeline-l1-l2"
    snapshot = await hub.get_snapshot(SnapshotQuery(symbol="BTC/USDT"), trace_id=trace_id)
    forecast = await engine.forecast("BTC/USDT", snapshot, horizon=6, trace_id=trace_id)

    assert forecast.symbol == "BTC/USDT"
    events = await bus.replay(trace_id)
    types = [e.event_type for e in events]
    assert EventType.MARKET_DATA in types
    assert EventType.FORECAST in types
