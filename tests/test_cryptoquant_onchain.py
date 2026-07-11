import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.onchain.cryptoquant import (
    CryptoQuantClient,
    CryptoQuantOnChainSource,
    parse_cryptoquant_netflow,
)
from sigforge.layer1_data.sources.onchain import DerivedOnChainSource, FreeOnChainStack


def test_parse_cryptoquant_netflow():
    payload = {
        "status": {"code": 200},
        "result": {"window": "day", "data": [{"date": "2024-01-01", "netflow_total": -150.5}]},
    }
    assert parse_cryptoquant_netflow(payload) == -150.5


def test_cryptoquant_client_requires_key():
    assert CryptoQuantClient("").has_key is False


@pytest.mark.asyncio
async def test_cryptoquant_without_key_fails():
    result = await CryptoQuantOnChainSource("").fetch(
        DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN),
    )
    assert result["status"] == "fetch_failed"
    assert result["reason"] == "missing_api_key"


@pytest.mark.asyncio
async def test_cryptoquant_skips_unsupported_asset():
    result = await CryptoQuantOnChainSource("cq-key").fetch(
        DataQuery(symbol="SOL/USDT", kind=DataKind.ONCHAIN),
    )
    assert result["status"] == "skipped"


@pytest.mark.asyncio
async def test_cryptoquant_btc_netflow_mock(monkeypatch):
    class FakeClient:
        has_key = True

        async def get(self, path, params=None):
            assert path == "/btc/exchange-flows/netflow"
            assert params["exchange"] == "binance"
            return {
                "result": {
                    "data": [{"netflow_total": 2500.0}],
                },
            }

    source = CryptoQuantOnChainSource("key", exchange="binance")
    source._client = FakeClient()  # noqa: SLF001
    result = await source.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "available"
    assert result["exchange_netflow_proxy"] == 2500.0
    assert result["whale_activity"] == "accumulating"


@pytest.mark.asyncio
async def test_stack_merges_cryptoquant_netflow(monkeypatch):
    async def fake_dom():
        return 54.5

    monkeypatch.setattr(DerivedOnChainSource, "_fetch_btc_dominance", staticmethod(fake_dom))

    class FakeCq:
        source_id = "cryptoquant_onchain"
        data_kind = DataKind.ONCHAIN

        async def fetch(self, query):
            return {
                "status": "available",
                "exchange_netflow_proxy": 1000.0,
                "whale_activity": "accumulating",
                "source": "cryptoquant_onchain",
            }

    stack = FreeOnChainStack([DerivedOnChainSource(), FakeCq()])
    result = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["btc_dominance_pct"] == 54.5
    assert result["exchange_netflow_proxy"] == 1000.0
    assert result["netflow_source"] == "cryptoquant_onchain"
    assert result["netflow_quality"] == "cryptoquant"
    assert result["status"] == "available"
