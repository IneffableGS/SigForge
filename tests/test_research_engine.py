import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer1_data.models import MarketSnapshot, NewsItem
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_research.plugins.llm import LLMCognitionPlugin
from sigforge.layer3_research.plugins.rule_based import RuleBasedCognitionPlugin
from sigforge.layer6_memory.chroma_store import ChromaMemoryStore
from sigforge.layer6_memory.embedding import FakeEmbeddingClient
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind
from sigforge.persistence.event_store import SQLiteEventStore


@pytest.fixture
def snapshot():
    return MarketSnapshot(
        symbol="BTC/USDT",
        fear_greed_index=30,
        news=[NewsItem(title="Whale accumulation", source="test")],
    )


@pytest.mark.asyncio
async def test_research_engine_rule_based(snapshot):
    engine = ResearchEngine()
    engine.register(RuleBasedCognitionPlugin())
    research = await engine.research("BTC/USDT", snapshot, publish=False)
    assert research.symbol == "BTC/USDT"
    assert research.sentiment_score > 0


@pytest.mark.asyncio
async def test_research_engine_llm_fallback_without_key(snapshot):
    engine = ResearchEngine()
    engine.register(LLMCognitionPlugin(api_key=""))
    research = await engine.research("BTC/USDT", snapshot, plugins=["llm"], publish=False)
    assert "fallback" in research.market_summary.lower() or research.confidence > 0


@pytest.mark.asyncio
async def test_research_with_rag_and_event_replay(snapshot, tmp_path):
    pytest.importorskip("chromadb", reason="chromadb has no Windows ARM64 wheels; runs in the x64 .venv and in CI")
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    memory = ChromaMemoryStore(embedding=FakeEmbeddingClient(), persist_dir=str(tmp_path / "chroma"))
    await memory.write(
        MemoryKind.EXPERIENCE,
        MemoryDoc(
            kind=MemoryKind.EXPERIENCE,
            symbol="BTC/USDT",
            text="Past fear dip recovered within 48h",
        ),
    )

    engine = ResearchEngine(bus=bus, memory=memory)
    engine.register(RuleBasedCognitionPlugin())

    trace_id = "research-trace-001"
    research = await engine.research("BTC/USDT", snapshot, trace_id=trace_id, use_rag=True)
    assert research.market_summary

    events = await bus.replay(trace_id)
    assert len(events) == 1
    assert events[0].event_type == EventType.RESEARCH

    stored = await memory.recent(MemoryKind.RESEARCH, "BTC/USDT", n=5)
    assert len(stored) >= 1
