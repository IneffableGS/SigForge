import pytest

from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.sources.funding import StaticFundingSource
from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
from sigforge.layer1_data.sources.open_interest import StaticOpenInterestSource
from sigforge.layer1_data.sources.social import StaticSocialSource
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.models.heuristic import HeuristicForecastModel
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_research.plugins.rule_based import RuleBasedCognitionPlugin
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore
from sigforge.persistence.event_store import SQLiteEventStore


@pytest.mark.asyncio
async def test_l1_to_l4_end_to_end_replay(tmp_path):
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    memory = InMemoryMemoryStore()

    bars = [
        {
            "timestamp": 1_700_000_000_000 + i * 3_600_000,
            "open": 100 + i,
            "high": 102 + i,
            "low": 99 + i,
            "close": 101 + i,
            "volume": 10.0,
        }
        for i in range(60)
    ]

    hub = MarketDataHub(bus=bus)
    hub.register(StaticOHLCVSource(bars))
    hub.register(StaticSocialSource(fear_greed_index=28))
    hub.register(StaticFundingSource(0.0001))
    hub.register(StaticOpenInterestSource(2_000_000.0))

    forecast_engine = ForecastEngine(bus=bus)
    forecast_engine.register(HeuristicForecastModel())

    research_engine = ResearchEngine(bus=bus, memory=memory)
    research_engine.register(RuleBasedCognitionPlugin())

    decision = DecisionOrchestrator(bus=bus, memory=memory)

    trace_id = "m2-e2e-analyze"
    snapshot = await hub.get_snapshot(SnapshotQuery(symbol="BTC/USDT"), trace_id=trace_id)
    forecast = await forecast_engine.forecast("BTC/USDT", snapshot, horizon=6, trace_id=trace_id)
    research = await research_engine.research("BTC/USDT", snapshot, trace_id=trace_id)
    state, intent = await decision.analyze(
        "BTC/USDT",
        snapshot,
        forecast,
        research,
        trace_id=trace_id,
    )

    assert state["decision"] is not None
    replayed = await bus.replay(trace_id)
    event_types = {e.event_type for e in replayed}
    assert EventType.MARKET_DATA in event_types
    assert EventType.FORECAST in event_types
    assert EventType.RESEARCH in event_types
    assert EventType.ANALYST_REPORT in event_types
    assert EventType.TRADE_INTENT in event_types or state["decision"].action == "hold"
