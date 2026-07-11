import pytest

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.onchain import (
    DerivedOnChainSource,
    EtherscanOnChainSource,
    FreeOnChainStack,
    MempoolBtcOnChainSource,
    merge_onchain,
)
from sigforge.layer1_data.sources.onchain.merge import build_onchain_sources
from sigforge.core.config.settings import OnChainProviderSettings


@pytest.mark.asyncio
async def test_mempool_skips_non_btc():
    result = await MempoolBtcOnChainSource().fetch(DataQuery(symbol="ETH/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "skipped"


@pytest.mark.asyncio
async def test_etherscan_skips_non_eth():
    result = await EtherscanOnChainSource("key").fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "skipped"


@pytest.mark.asyncio
async def test_etherscan_requires_key():
    result = await EtherscanOnChainSource("").fetch(DataQuery(symbol="ETH/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "fetch_failed"


@pytest.mark.asyncio
async def test_free_stack_btc_merge(monkeypatch):
    async def fake_dom():
        return 55.0

    monkeypatch.setattr(DerivedOnChainSource, "_fetch_btc_dominance", staticmethod(fake_dom))

    class FakeMempool:
        source_id = "mempool_btc_onchain"
        data_kind = DataKind.ONCHAIN

        async def fetch(self, query):
            return {
                "status": "available",
                "active_addresses_24h": 800_000.0,
                "mempool_fastest_fee_sat_vb": 55.0,
                "whale_activity": "accumulating",
                "source": "mempool_btc_onchain",
            }

    stack = FreeOnChainStack([DerivedOnChainSource(), FakeMempool()])
    result = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result["status"] == "degraded"
    assert result["btc_dominance_pct"] == 55.0
    assert result["active_addresses_24h"] == 800_000.0
    assert result["exchange_netflow_proxy"] == 0.5
    assert result["netflow_quality"] == "proxy"
    assert result["netflow_source"] == "mempool_btc_onchain"


@pytest.mark.asyncio
async def test_free_stack_eth_merge(monkeypatch):
    async def fake_dom():
        return 52.0

    monkeypatch.setattr(DerivedOnChainSource, "_fetch_btc_dominance", staticmethod(fake_dom))

    class FakeEth:
        source_id = "etherscan_onchain"
        data_kind = DataKind.ONCHAIN

        async def fetch(self, query):
            return {
                "status": "available",
                "active_addresses_24h": 500_000.0,
                "gas_price_gwei": 12.0,
                "source": "etherscan_onchain",
            }

    stack = FreeOnChainStack([DerivedOnChainSource(), FakeEth()])
    result = await stack.fetch(DataQuery(symbol="ETH/USDT", kind=DataKind.ONCHAIN))
    assert result["active_addresses_24h"] == 500_000.0
    assert result["btc_dominance_pct"] == 52.0


def test_merge_onchain_prefers_first_non_null():
    merged = merge_onchain(
        [
            {"status": "partial", "btc_dominance_pct": 51.0, "source": "a"},
            {"status": "available", "active_addresses_24h": 1.0, "source": "b"},
        ]
    )
    assert merged["btc_dominance_pct"] == 51.0
    assert merged["active_addresses_24h"] == 1.0
    assert merged["status"] == "available"


def test_build_onchain_sources_from_config():
    sources = build_onchain_sources(
        OnChainProviderSettings(providers=["derived", "mempool"]),
        etherscan_api_key="",
    )
    assert len(sources) == 2


@pytest.mark.asyncio
async def test_free_stack_without_cq_no_fee_signal_netflow_unavailable(monkeypatch):
    async def fake_dom():
        return 55.0

    monkeypatch.setattr(DerivedOnChainSource, "_fetch_btc_dominance", staticmethod(fake_dom))

    stack = FreeOnChainStack([DerivedOnChainSource()])
    result = await stack.fetch(DataQuery(symbol="BTC/USDT", kind=DataKind.ONCHAIN))
    assert result.get("exchange_netflow_proxy") is None
    assert result["netflow_quality"] == "unavailable"
    assert result["netflow_source"] is None


def test_merge_derives_proxy_from_mempool_fees():
    merged = merge_onchain(
        [
            {
                "status": "partial",
                "btc_dominance_pct": 55.0,
                "netflow_quality": "unavailable",
                "source": "derived_onchain",
            },
            {
                "status": "available",
                "mempool_fastest_fee_sat_vb": 60.0,
                "whale_activity": "accumulating",
                "source": "mempool_btc_onchain",
            },
        ]
    )
    assert merged["exchange_netflow_proxy"] == 0.5
    assert merged["status"] == "degraded"
    assert merged["netflow_source"] == "mempool_btc_onchain"
    assert merged["netflow_quality"] == "proxy"


def test_merge_without_cryptoquant_sets_degraded_proxy():
    merged = merge_onchain(
        [
            {
                "status": "partial",
                "btc_dominance_pct": 55.0,
                "exchange_netflow_proxy": None,
                "netflow_quality": "unavailable",
                "source": "derived_onchain",
            },
            {
                "status": "available",
                "exchange_netflow_proxy": 100.0,
                "source": "mempool_btc_onchain",
            },
        ]
    )
    assert merged["exchange_netflow_proxy"] == 100.0
    assert merged["status"] == "degraded"
    assert merged["netflow_source"] == "mempool_btc_onchain"
    assert merged["netflow_quality"] == "proxy"
    assert "cryptoquant" not in merged["netflow_source"]


def test_merge_with_cryptoquant_source_tag():
    merged = merge_onchain(
        [
            {
                "status": "partial",
                "btc_dominance_pct": 54.0,
                "netflow_quality": "unavailable",
                "source": "derived_onchain",
            },
            {
                "status": "available",
                "exchange_netflow_proxy": 2500.0,
                "source": "cryptoquant_onchain",
            },
        ]
    )
    assert merged["exchange_netflow_proxy"] == 2500.0
    assert "cryptoquant" in merged["source"]
    assert merged["netflow_source"] == "cryptoquant_onchain"
    assert merged["netflow_quality"] == "cryptoquant"
    assert merged["status"] == "available"
