"""CcxtOHLCVSource on a flaky route to Binance: one host per market type, retries on network errors only."""
from __future__ import annotations

import asyncio

import ccxt
import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources import ohlcv
from sigforge.layer1_data.sources.ohlcv import CcxtOHLCVSource


@pytest.mark.parametrize(("default_type", "types"), [("spot", ["spot"]), ("future", ["linear"]),
                                                     ("futures", ["linear"]), ("swap", ["linear"]),
                                                     ("delivery", ["inverse"])])
def test_loads_only_the_markets_of_its_own_type(default_type, types):
    # a spot fetch used to load spot + USD-M + COIN-M markets: three hosts, any one down failed the fetch
    source = CcxtOHLCVSource(testnet=False, default_type=default_type)
    assert source._exchange.options["fetchMarkets"]["types"] == types


def test_spot_loads_only_the_queried_symbol(monkeypatch):
    # the full spot exchangeInfo is ~18 MB and the route to Binance drops large downloads; ask for one symbol
    source = CcxtOHLCVSource(testnet=False, default_type="spot")
    exchange = source._exchange
    asked: list[dict] = []
    market = {"id": "BTCUSDT", "symbol": "BTC/USDT", "base": "BTC", "quote": "USDT", "baseId": "BTC",
              "quoteId": "USDT", "type": "spot", "spot": True, "precision": {}, "limits": {}}

    def fetch_markets(params=None):
        asked.append(params)
        return [market]

    monkeypatch.setattr(exchange, "fetch_markets", fetch_markets)
    monkeypatch.setattr(exchange, "fetch_ohlcv", lambda *a: [[1, 1.0, 2.0, 0.5, 1.5, 10.0]])
    asyncio.run(source.fetch(_query()))
    asyncio.run(source.fetch(_query()))  # cached: no second market request
    assert asked == [{"symbol": "BTCUSDT"}]
    assert "BTC/USDT" in exchange.markets


def test_an_injected_exchange_is_left_alone():
    exchange = ccxt.binance()
    CcxtOHLCVSource(exchange=exchange, default_type="spot")
    assert exchange.options["fetchMarkets"]["types"] == ["spot", "linear", "inverse"]


class _Flaky:
    def __init__(self, failures: list[Exception]):
        self.failures, self.calls = list(failures), 0

    def fetch_ohlcv(self, symbol, timeframe, since, limit):
        self.calls += 1
        if self.failures:
            raise self.failures.pop(0)
        return [[1, 1.0, 2.0, 0.5, 1.5, 10.0]]


def _query():
    return DataQuery(symbol="BTC/USDT", kind=DataKind.OHLCV, timeframe="1h", limit=1)


def test_network_errors_are_retried(monkeypatch):
    monkeypatch.setattr(ohlcv, "FETCH_RETRY_DELAYS_S", (0.0, 0.0))
    flaky = _Flaky([ccxt.NetworkError("ssl eof"), ccxt.RequestTimeout("timeout")])
    bars = asyncio.run(CcxtOHLCVSource(exchange=flaky).fetch(_query()))
    assert flaky.calls == 3
    assert bars[0]["close"] == 1.5


def test_retries_are_bounded(monkeypatch):
    monkeypatch.setattr(ohlcv, "FETCH_RETRY_DELAYS_S", (0.0, 0.0))
    flaky = _Flaky([ccxt.NetworkError("down")] * 5)
    with pytest.raises(ccxt.NetworkError):
        asyncio.run(CcxtOHLCVSource(exchange=flaky).fetch(_query()))
    assert flaky.calls == 3


def test_exchange_errors_are_not_retried(monkeypatch):
    monkeypatch.setattr(ohlcv, "FETCH_RETRY_DELAYS_S", (0.0, 0.0))
    flaky = _Flaky([ccxt.BadSymbol("no such market")])
    with pytest.raises(ccxt.BadSymbol):
        asyncio.run(CcxtOHLCVSource(exchange=flaky).fetch(_query()))
    assert flaky.calls == 1
