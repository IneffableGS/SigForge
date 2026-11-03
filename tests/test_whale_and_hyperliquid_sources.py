"""Tests for execution layer whale-flow aggTrades and Hyperliquid public sources."""

import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.hyperliquid import (
    HyperliquidFundingSource,
    HyperliquidOpenInterestSource,
    _hyperliquid_asset,
)
from sigforge.layer1_data.sources.public_binance import (
    PublicBinanceFuturesAggTradesSource,
)


def _aggtrades_rows():
    return [
        {"q": "2", "p": "60000", "m": False},  # buy, 120k -> whale
        {"q": "1", "p": "60000", "m": True},  # sell, 60k
        {"q": "0.5", "p": "60000", "m": True},  # sell, 30k
    ]


def _patch_http(monkeypatch, module, json_payload):
    class _FakeResp:
        def raise_for_status(self):
            return None

        def json(self):
            return json_payload

    class _FakeClient:
        async def __aenter__(self):
            return self

        async def __aexit__(self, *exc):
            return False

        async def get(self, url, params=None):
            return _FakeResp()

        async def post(self, url, json=None):
            return _FakeResp()

    monkeypatch.setattr(module, "market_data_http_client", lambda timeout=15.0: _FakeClient())


@pytest.mark.asyncio
async def test_aggtrades_whale_stats(monkeypatch):
    from sigforge.layer1_data.sources import public_binance as mod

    _patch_http(monkeypatch, mod, _aggtrades_rows())
    src = PublicBinanceFuturesAggTradesSource(whale_threshold_usdt=100_000.0)
    out = await src.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.TICK))
    assert out["whale_trade_count"] == 1
    assert out["whale_buy_notional"] == pytest.approx(120_000.0)
    assert out["whale_sell_notional"] == 0.0
    assert out["whale_imbalance"] == pytest.approx(1.0)
    assert out["cvd"] == pytest.approx(2.0 - 1.5)
    assert out["taker_buy_notional"] == pytest.approx(120_000.0)


@pytest.mark.asyncio
async def test_aggtrades_rejects_nonpositive_threshold():
    with pytest.raises(ValueError):
        PublicBinanceFuturesAggTradesSource(whale_threshold_usdt=0)


def test_hyperliquid_symbol_mapping():
    assert _hyperliquid_asset("BTC/USDT") == "BTC"
    assert _hyperliquid_asset("ETH/USDT:USDT") == "ETH"


@pytest.mark.asyncio
async def test_hyperliquid_funding_and_oi(monkeypatch):
    from sigforge.layer1_data.sources import hyperliquid as mod

    payload = [
        {"universe": []},
        [{"coin": "BTC", "funding": "0.0000125", "openInterest": "1234.5", "markPx": "60000"}],
    ]
    _patch_http(monkeypatch, mod, payload)
    funding = await HyperliquidFundingSource().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.FUNDING)
    )
    oi = await HyperliquidOpenInterestSource().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.OPEN_INTEREST)
    )
    assert funding["funding_rate"] == pytest.approx(0.0000125)
    assert funding["mark_price"] == pytest.approx(60000.0)
    assert oi["open_interest"] == pytest.approx(1234.5)
