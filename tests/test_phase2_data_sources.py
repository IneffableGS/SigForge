import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.defillama import resolve_defi_chains
from sigforge.layer1_data.sources.fred_macro import EnhancedMacroSource
from sigforge.layer1_data.sources.glassnode.onchain import GlassnodeOnChainSource


def test_resolve_defi_chains_prioritizes_sol_for_sol_symbol():
    chains = resolve_defi_chains(
        "SOL/USDT",
        ["ethereum", "solana", "arbitrum"],
        symbol_aware=True,
    )
    assert chains[0] == "solana"
    assert "ethereum" in chains


def test_resolve_defi_chains_btc_uses_config_order():
    chains = resolve_defi_chains(
        "BTC/USDT",
        ["ethereum", "solana"],
        symbol_aware=True,
    )
    assert chains == ["ethereum", "solana"]


@pytest.mark.asyncio
async def test_glassnode_without_key_fails():
    source = GlassnodeOnChainSource("")
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "fetch_failed"


@pytest.mark.asyncio
async def test_glassnode_with_mock(monkeypatch):
    class FakeClient:
        has_key = True

        async def metric(self, path, asset, interval="24h"):
            if "exchange_net" in path:
                return -500.0
            return 800_000.0

    source = GlassnodeOnChainSource("gn-key")
    source._client = FakeClient()  # noqa: SLF001
    result = await source.fetch(DataQuery(symbol="ETH/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "available"
    assert result["exchange_netflow_proxy"] == -500.0
    assert result["whale_activity"] == "distributing"


@pytest.mark.asyncio
async def test_enhanced_macro_with_fred_mock(monkeypatch):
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
            if "coingecko" in url:
                return FakeResponse(
                    {
                        "data": {
                            "total_market_cap": {"usd": 2e12},
                            "market_cap_change_percentage_24h_usd": 1.5,
                        }
                    }
                )
            if "fred" in url:
                series = params.get("series_id")
                val = "105.0" if series == "DTWEXBGS" else "4.3"
                return FakeResponse({"observations": [{"value": val}]})
            raise AssertionError(url)

    monkeypatch.setattr("sigforge.layer1_data.sources.fred_macro.httpx.AsyncClient", FakeClient)
    result = await EnhancedMacroSource("fred-key").fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.MACRO),
    )
    assert result["status"] == "available"
    assert result["dxy_index"] == 105.0
    assert result["treasury_10y_yield_pct"] == 4.3
