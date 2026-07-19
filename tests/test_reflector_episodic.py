"""WP-M5.5: Reflector writes Episodic only (C-M5-10); not Semantic."""

from __future__ import annotations

import pytest

from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore
from sigforge.layer6_memory.facade import MemoryFacade
from sigforge.layer6_memory.layers import MemoryLayer
from sigforge.layer6_memory.policy import MemoryPolicyError
from sigforge.layer6_memory.schema import MemoryKind
from sigforge.layer7_evolution.evaluator import TradeEvaluator
from sigforge.layer7_evolution.reflection import RuleBasedReflection
from sigforge.layer7_evolution.schema import TradeOutcome
from sigforge.layer7_evolution.service import EvolutionService


def _outcome() -> TradeOutcome:
    return TradeOutcome(
        trace_id="t-ref",
        symbol="ETH/USDT",
        success=False,
        side="long",
        pnl_pct=-0.02,
        agent_votes={"tech": {"bias": "long", "confidence": 0.9}},
    )


@pytest.mark.asyncio
async def test_reflector_writes_episodic_via_facade():
    store = InMemoryMemoryStore()
    facade = MemoryFacade(store)
    ev = TradeEvaluator()
    evaluation = await ev.evaluate("t-ref", _outcome())
    reflection = await RuleBasedReflection().persist_episodic(
        evaluation,
        _outcome(),
        facade=facade,
        correlation_id="t-ref",
    )
    assert reflection.text
    docs = await facade.query(
        MemoryLayer.EPISODIC,
        "ETH",
        k=5,
        caller_role="evaluation",
        symbol="ETH/USDT",
        allowed_symbols=frozenset({"ETH/USDT"}),
    )
    assert any(d.kind is MemoryKind.REFLECTION for d in docs)
    assert any("t-ref" in str(d.metadata.get("trace_id", "")) for d in docs)


@pytest.mark.asyncio
async def test_reflector_cannot_write_semantic():
    from sigforge.layer6_memory.schema import MemoryDoc

    store = InMemoryMemoryStore()
    facade = MemoryFacade(store)
    with pytest.raises(MemoryPolicyError, match="Semantic"):
        await facade.write(
            MemoryLayer.SEMANTIC,
            MemoryDoc(kind=MemoryKind.LONG, text="should fail", symbol="ETH/USDT"),
            caller_role="reflector",
            correlation_id="t-ref",
        )


@pytest.mark.asyncio
async def test_service_flag_on_uses_episodic_not_direct_kind_bypass():
    from sigforge.core.events.base import Event
    from sigforge.core.events.catalog import EventType

    store = InMemoryMemoryStore()
    svc = EvolutionService(
        memory=store,
        agent_evaluation_enabled=True,
        optimizer_auto_apply=False,
        optimizer_dry_run=True,
    )
    await svc.handle_outcome(
        Event(
            event_type=EventType.OUTCOME,
            trace_id="t-ref",
            source="test",
            payload=_outcome().model_dump(mode="json"),
        )
    )
    # Target path: REFLECTION via Episodic mapping; EXPERIENCE via outcome role
    reflections = await store.query(MemoryKind.REFLECTION, "ETH", k=10)
    assert reflections
    assert all(d.metadata.get("memory_layer") == "episodic" for d in reflections)
    assert all(d.metadata.get("caller_role") == "reflector" for d in reflections)
    assert svc.evaluation_records
    assert svc.evaluation_records[0].correlation_id == "t-ref"


@pytest.mark.asyncio
async def test_service_flag_off_legacy_memory_writes():
    from sigforge.core.events.base import Event
    from sigforge.core.events.catalog import EventType

    store = InMemoryMemoryStore()
    svc = EvolutionService(
        memory=store,
        agent_evaluation_enabled=False,
        optimizer_auto_apply=False,
        optimizer_dry_run=True,
    )
    await svc.handle_outcome(
        Event(
            event_type=EventType.OUTCOME,
            trace_id="t-legacy",
            source="test",
            payload=_outcome().model_dump(mode="json"),
        )
    )
    experience = await store.query(MemoryKind.EXPERIENCE, "ETH", k=10)
    reflections = await store.query(MemoryKind.REFLECTION, "ETH", k=10)
    assert experience
    assert reflections
    # legacy path does not stamp memory_layer metadata
    assert all(d.metadata.get("memory_layer") is None for d in reflections)
