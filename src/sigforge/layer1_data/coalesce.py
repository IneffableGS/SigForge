from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class InFlightCoalescer:
    def __init__(self) -> None:
        self._inflight: dict[str, asyncio.Task[T]] = {}

    async def do(self, key: str, factory: Callable[[], Awaitable[T]]) -> T:
        value, _ = await self.do_with_meta(key, factory)
        return value

    async def do_with_meta(
        self, key: str, factory: Callable[[], Awaitable[T]]
    ) -> tuple[T, bool]:
        existing = self._inflight.get(key)
        if existing is not None:
            return await existing, True
        task = asyncio.create_task(factory())
        self._inflight[key] = task
        try:
            return await task, False
        finally:
            if self._inflight.get(key) is task:
                del self._inflight[key]
