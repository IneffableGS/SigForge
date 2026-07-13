from __future__ import annotations

import logging
from collections import defaultdict, deque
from typing import Deque

from sigforge.layer6_memory.embedding import EmbeddingClient
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind
from sigforge.layer6_memory.store import MemoryStore

logger = logging.getLogger(__name__)


class InMemoryMemoryStore:
    """Simple store for unit tests and short-term memory."""

    def __init__(self) -> None:
        self._docs: dict[str, MemoryDoc] = {}
        self._by_kind: dict[MemoryKind, list[str]] = defaultdict(list)

    async def write(self, kind: MemoryKind, doc: MemoryDoc) -> str:
        doc = doc.model_copy(update={"kind": kind})
        self._docs[doc.doc_id] = doc
        self._by_kind[kind].append(doc.doc_id)
        return doc.doc_id

    async def query(self, kind: MemoryKind, text: str, k: int = 5) -> list[MemoryDoc]:
        del text
        ids = self._by_kind.get(kind, [])
        return [self._docs[i] for i in ids[-k:]]

    async def recent(self, kind: MemoryKind, symbol: str, n: int = 10) -> list[MemoryDoc]:
        docs = [self._docs[i] for i in self._by_kind.get(kind, []) if self._docs[i].symbol == symbol or not symbol]
        return docs[-n:]


class ChromaMemoryStore:
    """Vector memory backed by ChromaDB."""

    VECTOR_KINDS = {
        MemoryKind.LONG,
        MemoryKind.EXPERIENCE,
        MemoryKind.REFLECTION,
        MemoryKind.RESEARCH,
        MemoryKind.STRATEGY,
    }

    def __init__(
        self,
        persist_dir: str | None = None,
        embedding: EmbeddingClient | None = None,
    ) -> None:
        import chromadb

        self._embedding = embedding
        self._short: dict[MemoryKind, Deque[MemoryDoc]] = defaultdict(deque)
        self._client = chromadb.PersistentClient(path=persist_dir) if persist_dir else chromadb.EphemeralClient()
        self._collections: dict[str, object] = {}

    def _vector_enabled(self) -> bool:
        return self._embedding is not None

    async def _expected_dim(self) -> int:
        assert self._embedding is not None
        vectors = await self._embedding.embed(["sigforge_dim_probe"])
        return len(vectors[0])

    async def _get_collection(self, kind: MemoryKind):
        name = f"memory_{kind.value}"
        if name in self._collections:
            return self._collections[name]

        want_dim = await self._expected_dim()
        collection = self._client.get_or_create_collection(name=name)
        if collection.count() > 0:
            sample = collection.get(include=["embeddings"], limit=1)
            embeddings = sample.get("embeddings")
            if embeddings is not None and len(embeddings) > 0 and embeddings[0] is not None:
                have_dim = len(embeddings[0])
                if have_dim != want_dim:
                    logger.warning(
                        "Chroma %s embedding dim mismatch (%s vs %s); resetting collection",
                        name,
                        have_dim,
                        want_dim,
                    )
                    self._client.delete_collection(name)
                    collection = self._client.get_or_create_collection(name=name)

        self._collections[name] = collection
        return collection

    async def write(self, kind: MemoryKind, doc: MemoryDoc) -> str:
        doc = doc.model_copy(update={"kind": kind})
        if not self._vector_enabled() or kind not in self.VECTOR_KINDS:
            self._short[kind].append(doc)
            while len(self._short[kind]) > 500:
                self._short[kind].popleft()
            return doc.doc_id

        vectors = await self._embedding.embed([doc.text])
        collection = await self._get_collection(kind)
        collection.add(
            ids=[doc.doc_id],
            documents=[doc.text],
            embeddings=vectors,
            metadatas=[
                {
                    "symbol": doc.symbol,
                    "kind": kind.value,
                    "created_at": doc.created_at.isoformat(),
                    **{k: str(v) for k, v in doc.metadata.items()},
                }
            ],
        )
        return doc.doc_id

    async def query(self, kind: MemoryKind, text: str, k: int = 5) -> list[MemoryDoc]:
        if not self._vector_enabled() or kind not in self.VECTOR_KINDS:
            scored = [d for d in self._short[kind] if text.lower() in d.text.lower()]
            return scored[-k:]

        vectors = await self._embedding.embed([text])
        collection = await self._get_collection(kind)
        result = collection.query(query_embeddings=vectors, n_results=k)
        docs: list[MemoryDoc] = []
        for idx, doc_id in enumerate(result["ids"][0]):
            docs.append(
                MemoryDoc(
                    doc_id=doc_id,
                    kind=kind,
                    text=result["documents"][0][idx],
                    symbol=(result["metadatas"][0][idx] or {}).get("symbol", ""),
                    metadata=dict(result["metadatas"][0][idx] or {}),
                )
            )
        return docs

    async def recent(self, kind: MemoryKind, symbol: str, n: int = 10) -> list[MemoryDoc]:
        if not self._vector_enabled() or kind not in self.VECTOR_KINDS:
            items = [d for d in self._short[kind] if not symbol or d.symbol == symbol]
            return items[-n:]
        collection = await self._get_collection(kind)
        data = collection.get(include=["documents", "metadatas"])
        docs: list[MemoryDoc] = []
        for doc_id, text, meta in zip(data["ids"], data["documents"], data["metadatas"]):
            meta = meta or {}
            if symbol and meta.get("symbol") != symbol:
                continue
            docs.append(
                MemoryDoc(
                    doc_id=doc_id,
                    kind=kind,
                    text=text,
                    symbol=str(meta.get("symbol", "")),
                    metadata=dict(meta),
                )
            )
        return docs[-n:]
