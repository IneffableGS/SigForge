import pytest

pytest.importorskip("chromadb", reason="chromadb has no Windows ARM64 wheels; runs in the x64 .venv and in CI")

from sigforge.layer6_memory.chroma_store import ChromaMemoryStore  # noqa: E402
from sigforge.layer6_memory.embedding import FakeEmbeddingClient  # noqa: E402
from sigforge.layer6_memory.rag import format_rag_context, retrieve_context  # noqa: E402
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind  # noqa: E402


@pytest.mark.asyncio
async def test_chroma_vector_query(tmp_path):
    store = ChromaMemoryStore(embedding=FakeEmbeddingClient(), persist_dir=str(tmp_path / "chroma_q"))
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
async def test_chroma_resets_on_embedding_dim_mismatch(tmp_path):
    persist = tmp_path / "chroma"
    store_old = ChromaMemoryStore(embedding=FakeEmbeddingClient(dim=8), persist_dir=str(persist))
    await store_old.write(
        MemoryKind.RESEARCH,
        MemoryDoc(kind=MemoryKind.RESEARCH, symbol="BTC/USDT", text="old fake dim"),
    )

    store_new = ChromaMemoryStore(embedding=FakeEmbeddingClient(dim=16), persist_dir=str(persist))
    hits = await store_new.query(MemoryKind.RESEARCH, "old fake dim", k=1)
    assert hits == []


@pytest.mark.asyncio
async def test_rag_retrieve_and_format(tmp_path):
    store = ChromaMemoryStore(embedding=FakeEmbeddingClient(), persist_dir=str(tmp_path / "chroma_rag"))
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
