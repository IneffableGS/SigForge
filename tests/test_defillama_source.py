import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.defillama import DefiLlamaSource


@pytest.mark.asyncio
async def test_defillama_filters_configured_chains(monkeypatch):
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

        async def get(self, url):
            if "stablecoins" in url:
                return FakeResponse(
                    {
                        "totalCirculatingUSD": {"peggedUSD": 150_000_000_000},
                        "peggedAssets": [{"circulatingPrevWeekUSD": 149_000_000_000}],
                    }
                )
            return FakeResponse(
                [
                    {"name": "Ethereum", "tvl": 50e9, "change_7d": 1.2},
                    {"name": "Solana", "tvl": 8e9, "change_7d": 2.5},
                    {"name": "Avalanche", "tvl": 1e9, "change_7d": 0.1},
                ]
            )

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.defillama.httpx.AsyncClient",
        FakeClient,
    )
    source = DefiLlamaSource(chains=["ethereum", "solana"])
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.DEFI))
    assert result["status"] == "degraded"  # 24h from 7d/7 proxy
    assert "ethereum" in result["chains"]
    assert "solana" in result["chains"]
    assert "arbitrum" not in result["chains"]
    assert result["chains"]["ethereum"]["tvl_usd"] == 50e9
    assert result["stablecoin_mcap_usd"] == 150_000_000_000
    assert result["stablecoin_change_24h_pct"] == pytest.approx(
        result["stablecoin_change_7d_pct"] / 7.0
    )
    assert result["stablecoin_change_24h_degraded"] is True


@pytest.mark.asyncio
async def test_stablecoin_change_24h_from_prev_day(monkeypatch):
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

        async def get(self, url):
            if "stablecoins" in url:
                return FakeResponse(
                    {
                        "totalCirculatingUSD": {"peggedUSD": 100.0},
                        "peggedAssets": [
                            {
                                "circulatingPrevDayUSD": 80.0,
                                "circulatingPrevWeekUSD": 70.0,
                            }
                        ],
                    }
                )
            return FakeResponse([])

    monkeypatch.setattr(
        "sigforge.layer1_data.sources.defillama.httpx.AsyncClient",
        FakeClient,
    )
    source = DefiLlamaSource(chains=["ethereum"])
    result = await source.fetch(DataQuery(symbol="ETH/USDT", kind=DataKind.DEFI))
    assert result["status"] == "available"
    assert result["stablecoin_change_24h_pct"] == pytest.approx(25.0)
    assert result.get("stablecoin_change_24h_degraded") is not True
