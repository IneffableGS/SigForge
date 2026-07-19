"""MemoryFacade — Working / Episodic / Semantic over MemoryStore (C-M5-10 / C-M5-20b)."""

from __future__ import annotations

from sigforge.layer6_memory.kind_map import (
    default_kind_for_layer,
    layer_to_kinds,
)
from sigforge.layer6_memory.layers import MemoryLayer
from sigforge.layer6_memory.policy import assert_read_allowed, assert_write_allowed
from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind
from sigforge.layer6_memory.store import MemoryStore


def semantic_as_risk_authority(docs: list[MemoryDoc]) -> bool:
    """Semantic recall is context only — never Risk / fact authority (C-M5-20b)."""
    del docs
    return False


class MemoryFacade:
    """Target Memory API; underlying store remains MemoryKind-keyed."""

    def __init__(self, store: MemoryStore) -> None:
        self._store = store

    async def write(
        self,
        layer: MemoryLayer,
        doc: MemoryDoc,
        *,
        caller_role: str,
        session_id: str | None = None,
        correlation_id: str | None = None,
        symbol: str | None = None,
        source_agent_id: str | None = None,
    ) -> str:
        assert_write_allowed(layer, caller_role=caller_role)
        if layer is MemoryLayer.WORKING and not session_id:
            from sigforge.layer6_memory.policy import MemoryPolicyError

            raise MemoryPolicyError("Working write requires session_id")

        kind = _coerce_kind(layer, doc.kind)
        meta = dict(doc.metadata or {})
        if session_id:
            meta["session_id"] = session_id
        if correlation_id:
            meta["correlation_id"] = correlation_id
        if source_agent_id:
            meta["source_agent_id"] = source_agent_id
        meta["memory_layer"] = layer.value
        meta["caller_role"] = (caller_role or "").strip().lower()

        updated = doc.model_copy(
            update={
                "kind": kind,
                "symbol": symbol if symbol is not None else doc.symbol,
                "metadata": meta,
            }
        )
        return await self._store.write(kind, updated)

    async def query(
        self,
        layer: MemoryLayer,
        text: str,
        *,
        k: int = 5,
        caller_role: str,
        session_id: str | None = None,
        symbol: str | None = None,
        allowed_symbols: frozenset[str] | None = None,
    ) -> list[MemoryDoc]:
        assert_read_allowed(
            layer,
            caller_role=caller_role,
            session_id=session_id,
            symbol=symbol,
            allowed_symbols=allowed_symbols,
        )
        docs: list[MemoryDoc] = []
        for kind in layer_to_kinds(layer):
            docs.extend(await self._store.query(kind, text, k=k))
        docs = _filter_docs(docs, layer=layer, session_id=session_id, symbol=symbol)
        return docs[-k:] if k > 0 else []

    async def recent(
        self,
        layer: MemoryLayer,
        symbol: str,
        *,
        n: int = 10,
        caller_role: str,
        session_id: str | None = None,
        allowed_symbols: frozenset[str] | None = None,
    ) -> list[MemoryDoc]:
        assert_read_allowed(
            layer,
            caller_role=caller_role,
            session_id=session_id,
            symbol=symbol,
            allowed_symbols=allowed_symbols,
        )
        docs: list[MemoryDoc] = []
        for kind in layer_to_kinds(layer):
            docs.extend(await self._store.recent(kind, symbol, n=n))
        docs = _filter_docs(docs, layer=layer, session_id=session_id, symbol=symbol)
        return docs[-n:] if n > 0 else []


def _coerce_kind(layer: MemoryLayer, kind: MemoryKind) -> MemoryKind:
    allowed = layer_to_kinds(layer)
    if kind in allowed:
        # Working writes always persist as SHORT (even if caller passed EXPERIENCE)
        if layer is MemoryLayer.WORKING:
            return MemoryKind.SHORT
        return kind
    return default_kind_for_layer(layer)


def _filter_docs(
    docs: list[MemoryDoc],
    *,
    layer: MemoryLayer,
    session_id: str | None,
    symbol: str | None,
) -> list[MemoryDoc]:
    out: list[MemoryDoc] = []
    for doc in docs:
        if layer is MemoryLayer.WORKING:
            if not session_id or doc.metadata.get("session_id") != session_id:
                continue
        if symbol and doc.symbol and doc.symbol != symbol:
            continue
        out.append(doc)
    return out
