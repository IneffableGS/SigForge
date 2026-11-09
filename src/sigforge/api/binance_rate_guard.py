"""Shared guard for the /api bridge's Binance requests (2026-11-09: IP banned with HTTP 418).

Every open browser tab polled tickers (24hr + premiumIndex, ~50 weight), the signed account
(~40 weight) and funding rates every 3-5 s, and each poll went to Binance: a few tabs passed the
2400/min IP limit, Binance answered 429 and then 418 ("banned until ..."), and the polls kept
going during the ban, which Binance answers by extending it. Two rules now hold for the bridge:

- ``TtlCache``: one upstream request per key and TTL, shared by every tab; concurrent callers
  wait for the request in flight instead of sending their own;
- ``RateGuard``: after a 418 or 429 nothing is sent to Binance until the time Binance named
  (``banned until <ms>``, else ``Retry-After``, else a fixed hold); callers get
  ``BinanceRateLimited`` at once.

Cached values are served only within their TTL; nothing stale is presented as current.
"""
from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable, Hashable
from datetime import datetime, timezone
from typing import Any

_BANNED_UNTIL_RE = re.compile(r"banned until (\d{12,14})", re.IGNORECASE)
HOLD_AFTER_429_S = 60.0  # no Retry-After header: wait a minute (the weight window)
HOLD_AFTER_418_S = 300.0  # a ban without a stated end: five minutes


class BinanceRateLimited(Exception):
    """Binance limited this IP; the bridge sends nothing before ``until`` (epoch seconds)."""

    def __init__(self, until: float, reason: str) -> None:
        self.until = until
        self.reason = reason
        at = datetime.fromtimestamp(until, timezone.utc).isoformat(timespec="seconds")
        super().__init__(f"RATE_LIMITED until {at}: {reason}")


class RateGuard:
    def __init__(self, clock: Callable[[], float] = time.time) -> None:
        self._clock = clock
        self.blocked_until = 0.0
        self.reason: str | None = None

    def check(self) -> None:
        if self._clock() < self.blocked_until:
            raise BinanceRateLimited(self.blocked_until, self.reason or "")

    def blocked(self) -> bool:
        return self._clock() < self.blocked_until

    def note(self, status: int | None, body: str | None = None, retry_after: str | None = None) -> None:
        """Record a reply; a 418 or 429 holds every further request until the time it names."""
        if status not in (418, 429):
            return
        now = self._clock()
        until = None
        match = _BANNED_UNTIL_RE.search(body or "")
        if match:
            until = int(match.group(1)) / 1000.0
        elif retry_after:
            try:
                until = now + float(retry_after)
            except ValueError:
                until = None
        if until is None or until <= now:
            until = now + (HOLD_AFTER_418_S if status == 418 else HOLD_AFTER_429_S)
        if until > self.blocked_until:
            self.blocked_until = until
            self.reason = f"http_{status}: {(body or '').strip()[:300]}"

    def reset(self) -> None:
        self.blocked_until = 0.0
        self.reason = None


class TtlCache:
    """Async value cache with a per-call TTL and in-flight coalescing (failures are not cached)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._values: dict[Hashable, tuple[float, Any]] = {}
        self._inflight: dict[Hashable, asyncio.Future] = {}

    async def get(self, key: Hashable, ttl: float, fetch: Callable[[], Awaitable[Any]]) -> Any:
        hit = self._values.get(key)
        if hit is not None and self._clock() - hit[0] < ttl:
            return hit[1]
        pending = self._inflight.get(key)
        if pending is not None:
            return await asyncio.shield(pending)
        future: asyncio.Future = asyncio.get_running_loop().create_future()
        self._inflight[key] = future
        try:
            value = await fetch()
        except BaseException as exc:
            if not future.done():
                future.set_exception(exc)
                future.exception()  # retrieved: waiters re-raise it, nobody else needs to
            raise
        else:
            self._values[key] = (self._clock(), value)
            future.set_result(value)
            return value
        finally:
            self._inflight.pop(key, None)

    def clear(self) -> None:
        self._values.clear()
        self._inflight.clear()


GUARD = RateGuard()
