"""Realtime Binance Futures trades (aggTrade) WebSocket feed (Sprint 3C Commit 1).

Mirrors the verified Sprint 3A orderbook WS paradigm: parse -> normalize ->
deliver to an injected handler with bounded-queue backpressure (drop-oldest),
reconnect with exponential backoff, heartbeat via websockets ping. CVD is
derived ONLY from the reliable ``m`` (isBuyerMaker) direction flag.

Deterministic unit tests inject a fake ``connect``; no network is used.
"""

from __future__ import annotations

import asyncio
import json
import logging
from dataclasses import dataclass
from typing import Any, Awaitable, Callable

logger = logging.getLogger(__name__)

# aggTrade is served only under /market; the legacy /ws path connects but never delivers.
FSTREAM_WS_BASE = "wss://fstream.binance.com/market/ws/"

TradesHandler = Callable[[Any], Awaitable[None]]
Connect = Callable[[str], Awaitable[Any]]


@dataclass(frozen=True)
class TradeTick:
    """Normalized aggTrade event. CVD direction comes from ``is_buyer_maker``."""

    symbol: str
    ts_ms: int
    price: float
    qty: float
    is_buyer_maker: bool
    agg_trade_id: int


def agg_trade_url(symbol: str) -> str:
    pair = symbol.replace("/", "").lower()
    return f"{FSTREAM_WS_BASE}{pair}@aggTrade"


def parse_agg_trade_message(raw: str) -> TradeTick | None:
    """Parse an aggTrade message; None for malformed payloads."""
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
        price = float(payload.get("p"))
        qty = float(payload.get("q"))
        ts = int(payload.get("E") or payload.get("T") or 0)
        agg_id = int(payload.get("a") or 0)
        maker = bool(payload.get("m"))
    except (TypeError, ValueError):
        return None
    if price <= 0 or qty < 0:
        return None
    return TradeTick(
        symbol=symbol,
        ts_ms=ts,
        price=price,
        qty=qty,
        is_buyer_maker=maker,
        agg_trade_id=agg_id,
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


async def _drain(handler: TradesHandler, queue: asyncio.Queue) -> None:
    while True:
        item = await queue.get()
        try:
            await handler(item)
        except Exception:  # noqa: BLE001 - a handler failure must not kill the feed
            logger.exception("trades handler failed")


async def _consume_stream(
    handler: TradesHandler,
    *,
    url: str,
    connect: Connect,
    max_queue_size: int = 500,
    backoff_initial: float = 1.0,
    backoff_max: float = 30.0,
) -> None:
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
                        tick = parse_agg_trade_message(message)
                        if tick is not None:
                            queue.put_nowait(tick)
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
                logger.warning("trades ws reconnect in %.0fs: %s", backoff, exc)
                await asyncio.sleep(backoff)
                backoff = min(backoff * 2.0, backoff_max)
    finally:
        while not queue.empty():
            item = queue.get_nowait()
            try:
                await handler(item)
            except Exception:  # noqa: BLE001
                logger.exception("trades handler failed during flush")
        worker.cancel()
        try:
            await worker
        except asyncio.CancelledError:
            pass


async def _default_connect(url: str) -> Any:
    import websockets

    return await websockets.connect(url, ping_interval=20, ping_timeout=20)


_listener_tasks: dict[str, asyncio.Task] = {}


def ensure_binance_trades_listener(
    handler: TradesHandler,
    *,
    stream_urls: tuple[str, ...] = (),
    symbols: tuple[str, ...] = (),
    max_queue_size: int = 500,
    connect: Connect | None = None,
    key: str = "default",
) -> dict[str, asyncio.Task]:
    connect = connect or _default_connect
    urls = tuple(stream_urls) or tuple(agg_trade_url(s) for s in symbols)
    started: dict[str, asyncio.Task] = {}
    for url in urls:
        k = f"{key}:{url}"
        task = _listener_tasks.get(k)
        if task is None or task.done():
            task = asyncio.create_task(
                _consume_stream(
                    handler, url=url, connect=connect, max_queue_size=max_queue_size
                )
            )
            _listener_tasks[k] = task
        started[url] = task
    return started


def stop_binance_trades_listener(*, key: str = "default") -> None:
    global _listener_tasks
    for k, task in list(_listener_tasks.items()):
        if k.startswith(f"{key}:"):
            task.cancel()
            del _listener_tasks[k]
