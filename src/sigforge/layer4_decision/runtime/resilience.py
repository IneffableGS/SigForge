"""Timeout / retry helpers for AgentRuntime (fail-safe)."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

T = TypeVar("T")


class ResiliencePolicy:
    def __init__(
        self,
        *,
        session_timeout_sec: float = 300.0,
        max_retries: int = 0,
    ) -> None:
        self.session_timeout_sec = float(session_timeout_sec)
        self.max_retries = int(max_retries)

    async def run_with_timeout(
        self,
        factory: Callable[[], Awaitable[T]],
        *,
        timeout_sec: float | None = None,
    ) -> T:
        timeout = self.session_timeout_sec if timeout_sec is None else float(timeout_sec)
        return await asyncio.wait_for(factory(), timeout=timeout)

    async def run_with_retry(
        self,
        factory: Callable[[], Awaitable[T]],
        *,
        retries: int | None = None,
    ) -> T:
        attempts = (self.max_retries if retries is None else retries) + 1
        last: BaseException | None = None
        for i in range(attempts):
            try:
                return await factory()
            except (asyncio.TimeoutError, ConnectionError, OSError) as exc:
                last = exc
                if i + 1 >= attempts:
                    raise
            except Exception:
                raise
        assert last is not None
        raise last
