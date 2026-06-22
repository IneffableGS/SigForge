import pytest

from sigforge.layer6_memory.chroma_store import ChromaMemoryStore
from sigforge.layer6_memory.embedding import FakeEmbeddingClient
from sigforge.layer6_memory.rag import format_rag_context, retrieve_context
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind


@pytest.mark.asyncio
async def test_chroma_vector_query():
    store = ChromaMemoryStore(embedding=FakeEmbeddingClient())
    await store.write(
        MemoryKind.RESEARCH,
        MemoryDoc(
            kind=MemoryKind.RESEARCH,
            symbol="BTC/USDT",
            text="BTC ETF inflows surge after halving",
        ),
    )
    await store.write(
        MemoryKind.EXPERIENCE,
        MemoryDoc(
            kind=MemoryKind.EXPERIENCE,
            symbol="ETH/USDT",
            text="ETH staking yield declined",
        ),
    )
    hits = await store.query(MemoryKind.RESEARCH, "ETF inflows BTC", k=1)
    assert len(hits) == 1
    assert "ETF" in hits[0].text


@pytest.mark.asyncio
async def test_rag_retrieve_and_format():
    store = ChromaMemoryStore(embedding=FakeEmbeddingClient())
    await store.write(
        MemoryKind.EXPERIENCE,
        MemoryDoc(
            kind=MemoryKind.EXPERIENCE,
            symbol="BTC/USDT",
            text="Previous long failed due to macro shock",
        ),
    )
    docs = await retrieve_context(store, symbol="BTC/USDT", query="macro shock", k=1)
    context = format_rag_context(docs)
    assert "Historical context" in context
    assert "macro shock" in context
