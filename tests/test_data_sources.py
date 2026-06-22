import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.funding import StaticFundingSource
from sigforge.layer1_data.sources.news import StaticNewsSource
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from sigforge.layer1_data.sources.open_interest import StaticOpenInterestSource
from sigforge.layer1_data.sources.placeholder import (
    macro_placeholder,
    onchain_placeholder,
    orderbook_placeholder,
    tick_placeholder,
)
from sigforge.layer1_data.sources.social import StaticSocialSource


@pytest.fixture
def sample_bars():
    return [
        {
            "timestamp": 1_700_000_000_000,
            "open": 42000.0,
            "high": 42500.0,
            "low": 41800.0,
            "close": 42300.0,
            "volume": 100.0,
        }
    ]


@pytest.mark.asyncio
async def test_static_ohlcv_source(sample_bars):
    source = StaticOHLCVSource(sample_bars)
    query = DataQuery(symbol="BTC/USDT", kind=DataKind.OHLCV, timeframe="1h", limit=10)
    data = await source.fetch(query)
    assert len(data) == 1
    assert data[0]["close"] == 42300.0


@pytest.mark.asyncio
async def test_static_social_source():
    source = StaticSocialSource(fear_greed_index=20, event_risk=True)
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.SOCIAL))
    assert result["fear_greed_index"] == 20
    assert result["event_risk"] is True


@pytest.mark.asyncio
async def test_static_funding_and_open_interest():
    funding = StaticFundingSource(0.00015)
    oi = StaticOpenInterestSource(2_500_000.0)
    f = await funding.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.FUNDING))
    o = await oi.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.OPEN_INTEREST))
    assert f["funding_rate"] == 0.00015
    assert o["open_interest"] == 2_500_000.0


@pytest.mark.asyncio
async def test_static_news_source():
    source = StaticNewsSource(
        [{"title": "BTC rally", "url": "https://example.com/a", "source": "test"}]
    )
    items = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.NEWS, limit=5))
    assert items[0]["title"] == "BTC rally"


@pytest.mark.asyncio
async def test_placeholder_sources_return_stub_payload():
    tick = await tick_placeholder().fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.TICK))
    book = await orderbook_placeholder().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.ORDERBOOK)
    )
    onchain = await onchain_placeholder().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN)
    )
    macro = await macro_placeholder().fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.MACRO))
    assert tick == []
    assert book == []
    assert onchain["status"] == "placeholder"
    assert macro["kind"] == "macro"
