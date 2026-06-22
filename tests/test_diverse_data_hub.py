import pytest

from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import DataKind, SnapshotQuery
from sigforge.layer1_data.sources.fallback import FallbackDataSource
from sigforge.layer1_data.sources.onchain import DerivedOnChainSource, StaticOnChainSource
from sigforge.layer1_data.sources.static_alt_data import StaticDefiSource, StaticDerivativesSource


@pytest.mark.asyncio
async def test_hub_snapshot_includes_diverse_blocks():
    hub = MarketDataHub()
    hub.register(
        FallbackDataSource(
            [StaticOnChainSource()],
            source_id="fallback_onchain",
            data_kind=DataKind.ONCHAIN,
        )
    )
    hub.register(StaticDerivativesSource())
    hub.register(StaticDefiSource())
    snapshot = await hub.get_snapshot(
        SnapshotQuery(symbol="BTC/USDT", timeframe="1h"),
        publish=False,
    )
    assert snapshot.onchain is not None
    assert snapshot.derivatives is not None
    assert snapshot.defi is not None
    assert snapshot.defi["chains"]["solana"]["tvl_usd"] == 8_000_000_000.0
    assert "derivatives" in snapshot.metadata["sources"]
    assert snapshot.metadata["data_quality"]["score"] > 0


def test_onchain_agent_distributing_bias():
    from sigforge.layer1_data.models import MarketSnapshot
    from sigforge.layer4_decision.agents.analysts import OnChainAgent

    agent = OnChainAgent()
    snapshot = MarketSnapshot(
        symbol="BTC/USDT",
        onchain={
            "status": "available",
            "exchange_netflow_proxy": -5_000_000,
            "whale_activity": "distributing",
        },
    )
    report = agent.analyze(snapshot)
    assert report.bias == "short"
