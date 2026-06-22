from __future__ import annotations

from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind
from sigforge.layer6_memory.store import MemoryStore


async def retrieve_context(
    store: MemoryStore,
    *,
    symbol: str,
    query: str,
    kinds: list[MemoryKind] | None = None,
    k: int = 3,
) -> list[MemoryDoc]:
    kinds = kinds or [MemoryKind.EXPERIENCE, MemoryKind.RESEARCH, MemoryKind.REFLECTION]
    results: list[MemoryDoc] = []
    for kind in kinds:
        hits = await store.query(kind, query, k=k)
        for doc in hits:
            if not symbol or doc.symbol == symbol or not doc.symbol:
                results.append(doc)
    return results[: k * len(kinds)]


def format_rag_context(docs: list[MemoryDoc]) -> str:
    if not docs:
        return ""
    lines = ["Historical context:"]
    for doc in docs:
        lines.append(f"- [{doc.kind.value}] {doc.text}")
    return "\n".join(lines)
