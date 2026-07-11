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
