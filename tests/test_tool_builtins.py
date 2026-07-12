import pytest

from sigforge.intelligence.tools.types import ToolContext


@pytest.mark.asyncio
async def test_compute_indicators_tool():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from sigforge.layer1_data.models import OHLCVBar

    bars = [
        OHLCVBar(timestamp=i, open=100, high=101, low=99, close=100 + (i % 3), volume=1.0)
        for i in range(60)
    ]
    reg = build_builtin_registry()
    out = await reg.call(
        "compute_indicators",
        {"ohlcv": [b.model_dump() for b in bars]},
        ToolContext(),
    )
    assert out.ok
    assert "ma20" in out.data or "rsi" in out.data


class FakeHub:
    async def get_snapshot(self, query, **kwargs):
        from sigforge.layer1_data.models import MarketSnapshot

        return MarketSnapshot(symbol=query.symbol, timeframe=query.timeframe, ohlcv=[])

    async def fetch_kind(self, query):
        return {"symbol": query.symbol, "kind": query.kind.value}, {"cache_hit": True}

    async def refresh(self, topic):
        return {"topic": topic, "refreshed": True}


@pytest.mark.asyncio
async def test_datahub_get_snapshot_tool():
    from sigforge.intelligence.tools.builtins import build_builtin_registry

    reg = build_builtin_registry()
    out = await reg.call(
        "datahub_get_snapshot",
        {"symbol": "BTC/USDT", "timeframe": "1h"},
        ToolContext(hub=FakeHub()),
    )
    assert out.ok
    assert out.data["symbol"] == "BTC/USDT"


@pytest.mark.asyncio
async def test_datahub_get_topic_tool():
    from sigforge.intelligence.tools.builtins import build_builtin_registry

    reg = build_builtin_registry()
    out = await reg.call(
        "datahub_get_topic",
        {"topic": "crypto:ohlcv:BTC/USDT:1h:100"},
        ToolContext(hub=FakeHub()),
    )
    assert out.ok
    assert out.data["payload"]["symbol"] == "BTC/USDT"
    assert "meta" in out.data


@pytest.mark.asyncio
async def test_get_research_summary_tool_empty():
    from sigforge.intelligence.tools.builtins import build_builtin_registry

    reg = build_builtin_registry()
    out = await reg.call("get_research_summary", {}, ToolContext())
    assert out.ok
    assert out.data == {"empty": True}


@pytest.mark.asyncio
async def test_get_research_summary_tool_with_research():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from sigforge.layer3_research.schema import Research

    reg = build_builtin_registry()
    research = Research(
        symbol="BTC/USDT",
        sentiment_score=0.5,
        confidence=0.8,
        market_summary="Bullish momentum",
    )
    out = await reg.call("get_research_summary", {}, ToolContext(research=research))
    assert out.ok
    assert out.data["symbol"] == "BTC/USDT"
    assert out.data["market_summary"] == "Bullish momentum"


@pytest.mark.asyncio
async def test_get_forecast_summary_empty_and_populated():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from types import SimpleNamespace

    reg = build_builtin_registry()
    empty = await reg.call("get_forecast_summary", {}, ToolContext())
    assert empty.ok and empty.data == {"empty": True}

    fc = SimpleNamespace(trend="up", confidence=0.72, horizon=12)
    filled = await reg.call("get_forecast_summary", {}, ToolContext(forecast=fc))
    assert filled.ok
    assert filled.data["trend"] == "up"
    assert filled.data["confidence"] == 0.72


@pytest.mark.asyncio
async def test_get_scenario_and_gate_summary_empty():
    from sigforge.intelligence.tools.builtins import build_builtin_registry

    reg = build_builtin_registry()
    for name in ("get_scenario_summary", "get_alpha_gate_summary"):
        out = await reg.call(name, {}, ToolContext())
        assert out.ok and out.data == {"empty": True}


@pytest.mark.asyncio
async def test_datahub_get_funding_and_onchain_from_snapshot():
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from sigforge.layer1_data.models import MarketSnapshot

    snap = MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        funding_rate=0.0002,
        open_interest=1_000_000.0,
        onchain={"exchange_netflow_proxy": 100.0, "whale_activity": "accumulating"},
    )
    reg = build_builtin_registry()
    ctx = ToolContext(snapshot=snap, symbol="BTC/USDT")
    funding = await reg.call("datahub_get_funding", {}, ctx)
    assert funding.ok
    assert funding.data["funding_rate"] == 0.0002
    onchain = await reg.call("datahub_get_onchain", {}, ctx)
    assert onchain.ok
    assert onchain.data["exchange_netflow_proxy"] == 100.0


class FakeHubFunding:
    async def get_snapshot(self, query, **kwargs):
        from sigforge.layer1_data.models import MarketSnapshot

        return MarketSnapshot(
            symbol=query.symbol,
            timeframe=query.timeframe,
            ohlcv=[],
            funding_rate=0.0005,
            open_interest=2_500_000.0,
        )


@pytest.mark.asyncio
async def test_datahub_get_funding_hub_fills_partial_snapshot():
    """Snapshot has funding_rate but missing OI; hub should fill the gap."""
    from sigforge.intelligence.tools.builtins import build_builtin_registry
    from sigforge.layer1_data.models import MarketSnapshot

    snap = MarketSnapshot(
        symbol="BTC/USDT",
        timeframe="1h",
        funding_rate=0.0002,
        open_interest=None,
    )
    reg = build_builtin_registry()
    ctx = ToolContext(snapshot=snap, symbol="BTC/USDT", hub=FakeHubFunding())
    out = await reg.call("datahub_get_funding", {}, ctx)
    assert out.ok
    assert out.data["funding_rate"] == 0.0002  # prefer snapshot value
    assert out.data["open_interest"] == 2_500_000.0  # filled from hub


@pytest.mark.asyncio
async def test_datahub_wrappers_fail_without_hub_or_snapshot():
    from sigforge.intelligence.tools.builtins import build_builtin_registry

    reg = build_builtin_registry()
    out = await reg.call("datahub_get_funding", {}, ToolContext())
    assert out.ok is False
    assert out.error
