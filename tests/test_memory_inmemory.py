import pytest

from sigforge.layer6_memory.embedding import FakeEmbeddingClient
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind
from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore


@pytest.mark.asyncio
async def test_inmemory_write_and_recent():
    store = InMemoryMemoryStore()
    doc = MemoryDoc(kind=MemoryKind.SHORT, symbol="BTC/USDT", text="context A")
    doc_id = await store.write(MemoryKind.SHORT, doc)
    recent = await store.recent(MemoryKind.SHORT, "BTC/USDT", n=5)
    assert recent[-1].doc_id == doc_id
    assert recent[-1].text == "context A"
