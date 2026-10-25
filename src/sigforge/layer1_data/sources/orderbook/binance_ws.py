"""Realtime Binance Futures orderbook WebSocket feed (Sprint 3A Commit 1).

Streams ``diffDepth`` messages, normalizes them into ``OrderbookDiff`` events,
and delivers them to an injected handler with bounded-queue backpressure
(drop-oldest). Reconnect uses exponential backoff; heartbeat is provided by
the websockets library (``ping_interval``/``ping_timeout``).

Deterministic unit tests inject a fake ``connect``; no network is used.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)

# depth belongs to the /public route (the legacy /ws path still delivers it today).
FSTREAM_WS_BASE = "wss://fstream.binance.com/public/ws/"

DiffDepthHandler = Callable[[Any], Awaitable[None]]
Connect = Callable[[str], Awaitable[Any]]


@dataclass(frozen=True)
class OrderbookDiff:
    """Normalized diffDepth event (price-level changes)."""

    symbol: str
    event_ts_ms: int
    first_update_id: int
    final_update_id: int
    bids: tuple[tuple[float, float], ...]
    asks: tuple[tuple[float, float], ...]


def diff_depth_url(symbol: str) -> str:
    pair = symbol.replace("/", "").lower()
    return f"{FSTREAM_WS_BASE}{pair}@diffDepth@100ms"


def _levels(raw: Any) -> tuple[tuple[float, float], ...]:
    if not isinstance(raw, list):
        return ()
    out: list[tuple[float, float]] = []
    for row in raw:
        try:
            out.append((float(row[0]), float(row[1])))
        except (TypeError, ValueError, IndexError):
            continue
    return tuple(out)


def parse_diff_depth_message(raw: str) -> OrderbookDiff | None:
    """Parse a diffDepth message; returns None for malformed/heartbeat payloads."""
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    symbol = str(payload.get("s") or "").upper()
    if not symbol:
        return None
    try:
        first = int(payload.get("U", 0))
        final = int(payload.get("u", 0))
        event_ts = int(payload.get("E", 0))
    except (TypeError, ValueError):
        return None
    bids = _levels(payload.get("b"))
    asks = _levels(payload.get("a"))
    if not bids and not asks:
        return None
    return OrderbookDiff(
        symbol=symbol,
        event_ts_ms=event_ts,
        first_update_id=first,
        final_update_id=final,
        bids=bids,
        asks=asks,
    )


class _DropOldestQueue(asyncio.Queue):
    """Bounded queue that drops the oldest item when full (backpressure)."""

    def put_nowait(self, item: Any) -> None:
        if self.full():
            try:
                self.get_nowait()
            except asyncio.QueueEmpty:
                pass
        super().put_nowait(item)


async def _drain(handler: DiffDepthHandler, queue: asyncio.Queue) -> None:
    while True:
        item = await queue.get()
        try:
            await handler(item)
        except Exception:  # noqa: BLE001 - a handler failure must not kill the feed
            logger.exception("orderbook diff handler failed")


async def _consume_stream(
    handler: DiffDepthHandler,
    *,
    url: str,
    connect: Connect,
    max_queue_size: int = 500,
    backoff_initial: float = 1.0,
    backoff_max: float = 30.0,
) -> None:
    """Consume one diffDepth stream forever; reconnect with exponential backoff."""
    queue = _DropOldestQueue(max_queue_size)
    worker = asyncio.create_task(_drain(handler, queue))
    backoff = backoff_initial
    try:
        while True:
            try:
                ws = await connect(url)
                backoff = backoff_initial
                recv = getattr(ws, "recv", None)
                try:
                    while True:
                        message = await recv() if recv is not None else await ws.__anext__()
                        diff = parse_diff_depth_message(message)
                        if diff is not None:
                            queue.put_nowait(diff)
                finally:
                    close = getattr(ws, "close", None)
                    if close is not None:
                        try:
                            await close()
                        except Exception:  # noqa: BLE001
                            pass
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001 - reconnect and continue
                logger.warning("orderbook ws reconnect in %.0fs: %s", backoff, exc)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, backoff_max)
    finally:
        # Flush any pending diffs before tearing down the worker (Sprint 3A:
        # deterministic delivery on stream end; pending diffs survive normal
        # reconnect because the queue is only drained here, at task end).
        while not queue.empty():
            item = queue.get_nowait()
            try:
                await handler(item)
            except Exception:  # noqa: BLE001
                logger.exception("orderbook diff handler failed during flush")
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


async def _default_connect(url: str) -> Any:
    import websockets

    return await websockets.connect(url, ping_interval=20, ping_timeout=20)


_listener_tasks: dict[str, asyncio.Task] = {}


def ensure_binance_orderbook_listener(
    handler: DiffDepthHandler,
    *,
    stream_urls: tuple[str, ...] = (),
    symbols: tuple[str, ...] = (),
    max_queue_size: int = 500,
    connect: Connect | None = None,
    key: str = "default",
) -> dict[str, asyncio.Task]:
    """Start one listener task per stream URL (idempotent per key+url)."""
    connect = connect or _default_connect
    urls = tuple(stream_urls) or tuple(diff_depth_url(s) for s in symbols)
    started: dict[str, asyncio.Task] = {}
    for url in urls:
        k = f"{key}:{url}"
        task = _listener_tasks.get(k)
        if task is None or task.done():
            task = asyncio.create_task(
                _consume_stream(
                    handler,
                    url=url,
                    connect=connect,
                    max_queue_size=max_queue_size,
                )
            )
            _listener_tasks[k] = task
        started[url] = task
    return started


def stop_binance_orderbook_listener(*, key: str = "default") -> None:
    global _listener_tasks
    for k, task in list(_listener_tasks.items()):
        if k.startswith(f"{key}:"):
            task.cancel()
            del _listener_tasks[k]
