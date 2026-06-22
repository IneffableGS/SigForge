import pytest

from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import DataKind, DataQuery, SnapshotQuery
from sigforge.layer1_data.sources.public_binance import (
    PublicBinanceFuturesAggTradesSource,
    PublicBinanceFuturesMarkSource,
    PublicBinanceFuturesOHLCVSource,
    PublicBinanceFuturesOrderBookSource,
    _parse_futures_klines,
)
from sigforge.layer1_data.sources.static_microstructure import (
    StaticOrderBookSource,
    StaticOrderFlowSource,
)


def test_parse_futures_klines_extracts_taker_fields():
    raw = [
        [
            1_700_000_000_000,
            "42000",
            "42500",
            "41800",
            "42300",
            "100",
            1_700_000_359_999,
            "4230000",
            50,
            "60",
            "2538000",
            "0",
        ]
    ]
    rows = _parse_futures_klines(raw)
    assert rows[0]["close"] == 42300.0
    assert rows[0]["quote_volume"] == 4230000.0
    assert rows[0]["taker_buy_volume"] == 60.0
    assert rows[0]["trade_count"] == 50


@pytest.mark.asyncio
async def test_static_microstructure_sources():
    ob = StaticOrderBookSource(best_bid=100.0, best_ask=100.2, imbalance=0.1)
    flow = StaticOrderFlowSource(buy_volume=80.0, sell_volume=60.0)
    book = await ob.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ORDERBOOK))
    ticks = await flow.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.TICK))
    assert book["imbalance"] == 0.1
    assert ticks["cvd"] == 20.0


@pytest.mark.asyncio
async def test_hub_snapshot_includes_futures_microstructure():
    hub = MarketDataHub()
    hub.register(StaticOrderBookSource())
    hub.register(StaticOrderFlowSource())
    snapshot = await hub.get_snapshot(
        SnapshotQuery(symbol="BTC/USDT", timeframe="1h", market_type="future"),
        publish=False,
    )
    assert snapshot.market_type == "future"
    assert snapshot.orderbook is not None
    assert snapshot.orderflow is not None
    assert snapshot.orderflow["cvd"] == 25.0


@pytest.mark.asyncio
async def test_futures_sources_with_mocked_http(monkeypatch):
    class FakeResponse:
        def __init__(self, payload):
            self._payload = payload

        def raise_for_status(self):
            return None

        def json(self):
            return self._payload

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, params=None):
            if "klines" in url:
                return FakeResponse(
                    [
                        [
                            1,
                            "1",
                            "2",
                            "1",
                            "1.5",
                            "10",
                            2,
                            "15",
                            3,
                            "6",
                            "9",
                            "0",
                        ]
                    ]
                )
            if "premiumIndex" in url:
                return FakeResponse(
                    {
                        "lastFundingRate": "0.0001",
                        "markPrice": "42000",
                        "indexPrice": "41990",
                    }
                )
            if "depth" in url:
                return FakeResponse(
                    {
                        "bids": [["41999", "2"], ["41998", "1"]],
                        "asks": [["42001", "1.5"], ["42002", "1"]],
                    }
                )
            if "aggTrades" in url:
                return FakeResponse(
                    [
                        {"q": "1.0", "m": False},
                        {"q": "0.5", "m": True},
                    ]
                )
            raise AssertionError(f"unexpected url {url}")

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.public_binance.httpx.AsyncClient",
        FakeClient,
    )

    ohlcv = await PublicBinanceFuturesOHLCVSource().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.OHLCV, timeframe="1h", limit=5)
    )
    mark = await PublicBinanceFuturesMarkSource().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.FUNDING)
    )
    book = await PublicBinanceFuturesOrderBookSource().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.ORDERBOOK, limit=20)
    )
    flow = await PublicBinanceFuturesAggTradesSource().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.TICK, limit=100)
    )

    assert ohlcv[0]["taker_buy_volume"] == 6.0
    assert mark["mark_price"] == 42000.0
    assert book["imbalance"] != 0.0
    assert flow["cvd"] == 0.5
