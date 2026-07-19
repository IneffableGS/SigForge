"""WP-M5.2: Orchestrator MemoryFacade wiring under MEMORY_LAYERS."""

from __future__ import annotations

import pytest

from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore
from sigforge.layer6_memory.schema import MemoryKind


def _snapshot(symbol: str = "BTC/USDT") -> MarketSnapshot:
    return MarketSnapshot(symbol=symbol, timeframe="1h", ohlcv=[])


@pytest.mark.asyncio
async def test_flag_off_still_writes_experience_kind():
    store = InMemoryMemoryStore()
    orch = DecisionOrchestrator(
        memory=store,
        agent_runtime_enabled=False,
        memory_layers_enabled=False,
    )
    await orch.analyze("BTC/USDT", _snapshot(), publish=False, publish_intent=False)
    docs = await store.query(MemoryKind.EXPERIENCE, "BTC", k=10)
    assert docs, "legacy path should write EXPERIENCE"


@pytest.mark.asyncio
async def test_flag_on_mid_pipeline_writes_working_not_experience():
    store = InMemoryMemoryStore()
    orch = DecisionOrchestrator(
        memory=store,
        agent_runtime_enabled=True,
        memory_layers_enabled=True,
    )
    await orch.analyze("BTC/USDT", _snapshot(), publish=False, publish_intent=False)
    experience = await store.query(MemoryKind.EXPERIENCE, "BTC", k=10)
    assert experience == []
    short = await store.query(MemoryKind.SHORT, "BTC", k=20)
    assert short, "MEMORY_LAYERS path should coerce mid-pipeline notes to Working/SHORT"
    assert all(d.metadata.get("session_id") for d in short)
    assert all(d.metadata.get("memory_layer") == "working" for d in short)
