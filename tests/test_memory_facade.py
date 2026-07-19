"""WP-M5.2: MemoryFacade over MemoryStore."""

from __future__ import annotations

import pytest

from sigforge.contracts.research import ResearchEvidence
from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore
from sigforge.layer6_memory.facade import MemoryFacade
from sigforge.layer6_memory.layers import MemoryLayer
from sigforge.layer6_memory.policy import MemoryPolicyError
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind


@pytest.fixture
def facade() -> MemoryFacade:
    return MemoryFacade(InMemoryMemoryStore())


@pytest.mark.asyncio
async def test_agent_cannot_write_semantic(facade: MemoryFacade):
    doc = MemoryDoc(kind=MemoryKind.RESEARCH, text="note", symbol="BTC/USDT")
    with pytest.raises(MemoryPolicyError):
        await facade.write(
            MemoryLayer.SEMANTIC,
            doc,
            caller_role="agent",
            session_id="s1",
            correlation_id="c1",
        )


@pytest.mark.asyncio
async def test_runtime_writes_working_scoped_to_session(facade: MemoryFacade):
    doc = MemoryDoc(kind=MemoryKind.SHORT, text="working note", symbol="BTC/USDT")
    await facade.write(
        MemoryLayer.WORKING,
        doc,
        caller_role="runtime",
        session_id="sess-a",
        correlation_id="c1",
        symbol="BTC/USDT",
    )
    same = await facade.recent(
        MemoryLayer.WORKING,
        "BTC/USDT",
        n=5,
        caller_role="runtime",
        session_id="sess-a",
    )
    assert len(same) == 1
    other = await facade.recent(
        MemoryLayer.WORKING,
        "BTC/USDT",
        n=5,
        caller_role="runtime",
        session_id="sess-b",
    )
    assert other == []


@pytest.mark.asyncio
async def test_evaluation_can_write_episodic(facade: MemoryFacade):
    doc = MemoryDoc(kind=MemoryKind.REFLECTION, text="lesson", symbol="BTC/USDT")
    doc_id = await facade.write(
        MemoryLayer.EPISODIC,
        doc,
        caller_role="evaluation",
        correlation_id="c1",
        symbol="BTC/USDT",
    )
    assert doc_id
    docs = await facade.query(
        MemoryLayer.EPISODIC,
        "lesson",
        k=3,
        caller_role="runtime",
        session_id="s1",
        symbol="BTC/USDT",
        allowed_symbols=frozenset({"BTC/USDT"}),
    )
    assert any(d.text == "lesson" for d in docs)


@pytest.mark.asyncio
async def test_semantic_recall_is_context_not_research_evidence(facade: MemoryFacade):
    doc = MemoryDoc(kind=MemoryKind.RESEARCH, text="semantic ctx", symbol="BTC/USDT")
    await facade.write(
        MemoryLayer.SEMANTIC,
        doc,
        caller_role="evolution",
        correlation_id="c1",
        symbol="BTC/USDT",
    )
    docs = await facade.query(
        MemoryLayer.SEMANTIC,
        "semantic",
        caller_role="runtime",
        session_id="s1",
        symbol="BTC/USDT",
    )
    assert docs
    assert not isinstance(docs[0], ResearchEvidence)
    assert isinstance(docs[0], MemoryDoc)


@pytest.mark.asyncio
async def test_semantic_must_not_feed_risk_authority_helper():
    """Facade marks semantic reads as context-only; Risk must not treat as facts."""
    from sigforge.layer6_memory.facade import semantic_as_risk_authority

    assert semantic_as_risk_authority([]) is False
    facade = MemoryFacade(InMemoryMemoryStore())
    doc = MemoryDoc(kind=MemoryKind.LONG, text="x", symbol="BTC/USDT")
    await facade.write(
        MemoryLayer.SEMANTIC,
        doc,
        caller_role="evolution",
        correlation_id="c1",
    )
    docs = await facade.query(
        MemoryLayer.SEMANTIC,
        "x",
        caller_role="runtime",
        session_id="s1",
    )
    assert semantic_as_risk_authority(docs) is False


@pytest.mark.asyncio
async def test_mid_pipeline_experience_coerced_to_working_kind():
    """EXPERIENCE docs written via WORKING persist as SHORT (C-M5-10 migration)."""
    facade = MemoryFacade(InMemoryMemoryStore())
    doc = MemoryDoc(kind=MemoryKind.EXPERIENCE, text="analyst note", symbol="BTC/USDT")
    await facade.write(
        MemoryLayer.WORKING,
        doc,
        caller_role="runtime",
        session_id="sess-1",
        correlation_id="c1",
    )
    docs = await facade.recent(
        MemoryLayer.WORKING,
        "BTC/USDT",
        n=5,
        caller_role="runtime",
        session_id="sess-1",
    )
    assert len(docs) == 1
    assert docs[0].kind is MemoryKind.SHORT
