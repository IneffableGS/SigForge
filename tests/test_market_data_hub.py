import asyncio

import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import DataKind, DataQuery, SnapshotQuery
from sigforge.layer1_data.sources.funding import StaticFundingSource
from sigforge.layer1_data.sources.news import StaticNewsSource
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from sigforge.layer1_data.sources.open_interest import StaticOpenInterestSource
from sigforge.layer1_data.sources.social import StaticSocialSource
from sigforge.layer1_data.topics import make_topic


class CountingSocialSource:
    source_id = "counting_social"
    data_kind = DataKind.SOCIAL

    def __init__(self) -> None:
        self.calls = 0

    async def fetch(self, query: DataQuery):
        self.calls += 1
        await asyncio.sleep(0.05)
        return {"fear_greed_index": 7}


@pytest.fixture
def hub_with_static_sources():
    bars = [
        {
            "timestamp": 1_700_000_000_000,
            "open": 100.0,
            "high": 105.0,
            "low": 99.0,
            "close": 104.0,
            "volume": 50.0,
        }
    ]
    hub = MarketDataHub()
    hub.register(StaticOHLCVSource(bars))
    hub.register(StaticSocialSource(fear_greed_index=35))
    hub.register(StaticFundingSource(0.0001))
    hub.register(StaticOpenInterestSource(1_000_000.0))
    hub.register(
        StaticNewsSource([{"title": "Market update", "url": "https://x.com", "source": "test"}])
    )
    return hub


@pytest.mark.asyncio
async def test_get_snapshot_aggregates_registered_sources(hub_with_static_sources):
    snapshot = await hub_with_static_sources.get_snapshot(
        SnapshotQuery(symbol="BTC/USDT", timeframe="1h"),
        publish=False,
    )
    assert snapshot.symbol == "BTC/USDT"
    assert len(snapshot.ohlcv) == 1
    assert snapshot.fear_greed_index == 35
    assert snapshot.funding_rate == 0.0001
    assert snapshot.open_interest == 1_000_000.0
    assert snapshot.news[0].title == "Market update"


@pytest.mark.asyncio
async def test_get_snapshot_still_aggregates_with_gather(hub_with_static_sources):
    snap = await hub_with_static_sources.get_snapshot(
        SnapshotQuery(symbol="BTC/USDT", timeframe="1h"),
        publish=False,
    )
    assert snap.funding_rate == 0.0001
    assert snap.fear_greed_index == 35
    assert len(snap.ohlcv) == 1
    ohlcv_meta = snap.metadata["sources"]["ohlcv"]
    assert "topic" in ohlcv_meta or ohlcv_meta.get("skipped")


@pytest.mark.asyncio
async def test_fetch_kind_uses_cache(hub_with_static_sources):
    query = DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL)
    payload1, meta1 = await hub_with_static_sources.fetch_kind(query)
    payload2, meta2 = await hub_with_static_sources.fetch_kind(query)
    assert payload1 == payload2
    assert meta1["cache_hit"] is False
    assert meta2["cache_hit"] is True


@pytest.mark.asyncio
async def test_fetch_kind_coalesces_inflight_requests():
    hub = MarketDataHub()
    src = CountingSocialSource()
    hub.register(src)
    q = DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL)
    (p1, m1), (p2, m2) = await asyncio.gather(hub.fetch_kind(q), hub.fetch_kind(q))
    assert p1 == p2
    assert p1["fear_greed_index"] == 7
    assert src.calls == 1
    assert sorted([m1["coalesced"], m2["coalesced"]]) == [False, True]
    assert m1["topic"].startswith("crypto:social:")
    assert "ttl_sec" in m1


@pytest.mark.asyncio
async def test_get_snapshot_publishes_market_data_event(hub_with_static_sources):
    bus = InProcessEventBus()
    events: list = []

    async def capture(event):
        events.append(event)

    bus.subscribe(EventType.MARKET_DATA, capture)
    hub_with_static_sources._bus = bus  # noqa: SLF001

    trace_id = "trace-market-data-001"
    await hub_with_static_sources.get_snapshot(
        SnapshotQuery(symbol="ETH/USDT", timeframe="4h"),
        trace_id=trace_id,
    )
    assert len(events) == 1
    assert events[0].event_type == EventType.MARKET_DATA
    assert events[0].trace_id == trace_id
    assert events[0].payload["symbol"] == "ETH/USDT"


@pytest.mark.asyncio
async def test_subscribe_delivers_cached_first_frame():
    hub = MarketDataHub()
    hub.register(StaticSocialSource(fear_greed_index=9))
    q = DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL)
    await hub.fetch_kind(q)
    topic = make_topic(q)
    seen = []

    def cb(payload, meta):
        seen.append((payload, meta))

    hub.subscribe(topic, cb)
    assert len(seen) == 1
    assert seen[0][0]["fear_greed_index"] == 9


@pytest.mark.asyncio
async def test_subscribe_receives_publish_after_refresh():
    hub = MarketDataHub()
    hub.register(StaticSocialSource(fear_greed_index=3))
    q = DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL)
    topic = make_topic(q)
    seen = []

    def cb(p, m):
        seen.append(p)

    hub.subscribe(topic, cb)
    assert seen == []
    await hub.refresh(topic)
    assert len(seen) == 1
    assert seen[0]["fear_greed_index"] == 3
    hub.unsubscribe(topic, cb)
    await hub.refresh(topic)
    assert len(seen) == 1


@pytest.mark.asyncio
async def test_publish_emits_data_topic_event():
    bus = InProcessEventBus()
    events: list = []

    async def capture(event):
        events.append(event)

    bus.subscribe(EventType.DATA_TOPIC, capture)
    hub = MarketDataHub(bus=bus)
    topic = "crypto:social:BTC/USDT"
    payload = {"fear_greed_index": 42}
    await hub.publish(topic, payload, meta={"source": "test"})

    assert len(events) == 1
    assert events[0].event_type == EventType.DATA_TOPIC
    assert events[0].payload["topic"] == topic
    assert events[0].payload["data"] == payload
    assert events[0].payload["meta"]["topic"] == topic
    assert events[0].payload["meta"]["source"] == "test"


@pytest.mark.asyncio
async def test_subscriber_error_does_not_break_others():
    hub = MarketDataHub()
    topic = "crypto:social:BTC/USDT"
    ok = []

    def bad(payload, meta):
        raise RuntimeError("nope")

    def good(payload, meta):
        ok.append(payload)

    hub.subscribe(topic, bad)
    hub.subscribe(topic, good)
    await hub.publish(topic, {"fear_greed_index": 1}, meta={})
    assert ok == [{"fear_greed_index": 1}]
