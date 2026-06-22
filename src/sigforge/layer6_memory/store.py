from __future__ import annotations

from typing import Protocol, runtime_checkable

from sigforge.layer6_memory.schema import MemoryDoc, MemoryKind


@runtime_checkable
class MemoryStore(Protocol):
    async def write(self, kind: MemoryKind, doc: MemoryDoc) -> str: ...

    async def query(self, kind: MemoryKind, text: str, k: int = 5) -> list[MemoryDoc]: ...

    async def recent(self, kind: MemoryKind, symbol: str, n: int = 10) -> list[MemoryDoc]: ...
