import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.binance_derivatives import BinanceDerivativesSource
from sigforge.layer1_data.sources.coinglass.client import CoinglassClient, coinglass_symbol
from sigforge.layer1_data.sources.coinglass.derivatives import CoinglassDerivativesSource
from sigforge.layer1_data.sources.coinglass.onchain import CoinglassOnChainSource
from sigforge.layer1_data.sources.onchain import DerivedOnChainSource
from sigforge.layer1_data.sources.onchain_composite import MergedOnChainSource


def test_coinglass_symbol_normalization():
    assert coinglass_symbol("BTC/USDT") == "BTC"
    assert coinglass_symbol("ETH/USDT:USDT") == "ETH"


def test_coinglass_client_requires_key():
    client = CoinglassClient("")
    assert client.has_key is False


@pytest.mark.asyncio
async def test_coinglass_onchain_without_key_fails():
    source = CoinglassOnChainSource("")
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "fetch_failed"


@pytest.mark.asyncio
async def test_coinglass_derivatives_without_key_fails():
    source = CoinglassDerivativesSource("")
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["status"] == "fetch_failed"


@pytest.mark.asyncio
async def test_merged_onchain_combines_sources(monkeypatch):
    async def fake_coingecko():
        return 54.5

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.onchain.DerivedOnChainSource._fetch_btc_dominance",
        staticmethod(fake_coingecko),
    )

    class FakeCoinglass:
        async def fetch(self, query):
            return {
                "status": "available",
                "exchange_netflow_proxy": 1000.0,
                "whale_activity": "accumulating",
                "source": "coinglass_onchain",
            }

    from sigforge.layer1_data.sources.onchain_composite import MergedOnChainSource

    merged = MergedOnChainSource(coinglass_api_key="", glassnode_api_key="")
    merged._sources = [FakeCoinglass(), DerivedOnChainSource()]  # noqa: SLF001
    result = await merged.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["btc_dominance_pct"] == 54.5
    assert result["exchange_netflow_proxy"] == 1000.0


@pytest.mark.asyncio
async def test_coinglass_onchain_with_mock(monkeypatch):
    class FakeClient:
        has_key = True

        async def get(self, path, params=None):
            if "balance" in path:
                return [{"balance": 100}, {"balance": 110}]
            if "net-position" in path:
                return [{"netPosition": 1}, {"netPosition": 5}]
            return []

    async def fake_dom():
        return 52.0

    source = CoinglassOnChainSource("test-key")
    source._client = FakeClient()  # noqa: SLF001
    monkeypatch.setattr(DerivedOnChainSource, "_fetch_btc_dominance", staticmethod(fake_dom))
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "available"
    assert result["exchange_netflow_proxy"] == 10
    assert result["whale_activity"] == "accumulating"


@pytest.mark.asyncio
async def test_coinglass_derivatives_with_mock():
    class FakeClient:
        has_key = True

        async def get(self, path, params=None):
            if "global-long-short" in path:
                return [{"longShortRatio": "1.1"}]
            if "top-long-short" in path:
                return [{"longShortRatio": "0.95"}]
            if "taker-buy-sell" in path:
                return [{"buyVolUsd": 100, "sellVolUsd": 80}]
            if "liquidation" in path:
                return [{"longLiquidationUsd": 1000, "shortLiquidationUsd": 500}]
            return []

    source = CoinglassDerivativesSource("test-key")
    source._client = FakeClient()  # noqa: SLF001
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["status"] == "available"
    assert result["long_short_ratio"] == 1.1
    assert result["liquidation_24h_usd"] == 1500


@pytest.mark.asyncio
async def test_coinglass_derivatives_phase2_fields():
    class FakeClient:
        has_key = True

        async def get(self, path, params=None):
            if "heatmap" in path:
                return {"data": [{"long": 200, "short": 800}]}
            if "etf" in path:
                return [{"flowUsd": 250_000_000}]
            if "global-long-short" in path:
                return [{"longShortRatio": "1.0"}]
            return []

    source = CoinglassDerivativesSource("key")
    source._client = FakeClient()  # noqa: SLF001
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES))
    assert result["liquidation_heatmap_bias"] == "short_squeeze_risk"
    assert result["etf_flow_24h_usd"] == 250_000_000


@pytest.mark.asyncio
async def test_binance_derivatives_with_mock(monkeypatch):
    class FakeResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return [{"longShortRatio": "1.05", "buySellRatio": "1.02"}]

    class FakeClient:
        def __init__(self, *args, **kwargs):
            pass

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return None

        async def get(self, url, params=None):
            return FakeResponse()

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.binance_derivatives.httpx.AsyncClient",
        FakeClient,
    )
    result = await BinanceDerivativesSource().fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.DERIVATIVES),
    )
    assert result["long_short_ratio"] == 1.05
    assert result["status"] in {"available", "partial"}
