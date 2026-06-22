import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.sources.funding import StaticFundingSource
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from sigforge.layer1_data.sources.social import StaticSocialSource
from sigforge.persistence.event_store import SQLiteEventStore


@pytest.mark.asyncio
async def test_market_data_event_replay(tmp_path):
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    hub = MarketDataHub(bus=bus)
    hub.register(
        StaticOHLCVSource(
            [
                {
                    "timestamp": 1,
                    "open": 1.0,
                    "high": 2.0,
                    "low": 0.5,
                    "close": 1.5,
                    "volume": 10.0,
                }
            ]
        )
    )
    hub.register(StaticSocialSource(fear_greed_index=55))
    hub.register(StaticFundingSource())

    trace_id = "integration-trace-001"
    await hub.get_snapshot(SnapshotQuery(symbol="BTC/USDT"), trace_id=trace_id)

    replayed = await bus.replay(trace_id)
    assert len(replayed) == 1
    assert replayed[0].event_type == EventType.MARKET_DATA
    assert replayed[0].payload["fear_greed_index"] == 55
