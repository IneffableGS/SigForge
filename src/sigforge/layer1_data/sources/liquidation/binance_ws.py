from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import TYPE_CHECKING

from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

# forceOrder is served only under /market; the legacy /ws path connects but never delivers.
BINANCE_FORCE_ORDER_WS = "wss://fstream.binance.com/market/ws/!forceOrder@arr"

# Through the local proxy the TLS handshake can exceed the 10 s default (same as
# the stream collector, 2026-10-25), and one 20 s ping timeout under load started
# a 3-minute reconnect loop (2026-10-26). Pings stay on: the stream is sparse, so
# they are the only liveness check.
OPEN_TIMEOUT_S = 30
PING_INTERVAL_S = 20
PING_TIMEOUT_S = 60

_listener_task: asyncio.Task | None = None
_listener_store_path: str | None = None


def _parse_force_order_message(raw: str) -> tuple[str, str, float, int] | None:
    try:
        payload = json.loads(raw)
    except json.JSONDecodeError:
        return None
    if isinstance(payload, list):
        if not payload:
            return None
        payload = payload[0]
    if not isinstance(payload, dict):
        return None
    order = payload.get("o")
    if not isinstance(order, dict):
        return None
    symbol = str(order.get("s") or "").upper()
    side = str(order.get("S") or "").upper()
    if not symbol or side not in {"BUY", "SELL"}:
        return None
    try:
        qty = float(order.get("z") or order.get("l") or order.get("q") or 0)
        price = float(order.get("ap") or order.get("p") or 0)
    except (TypeError, ValueError):
        return None
    notional = qty * price
    if notional <= 0:
        return None
    event_ts = int(order.get("T") or payload.get("E") or 0)
    return symbol, side, notional, event_ts


async def _consume_binance_force_orders(
    store: LiquidationRollupStore,
    *,
    ws_url: str = BINANCE_FORCE_ORDER_WS,
    connect: "Callable[[str], Awaitable[object]] | None" = None,
    sleep: "Callable[[float], Awaitable[object]]" = asyncio.sleep,
) -> None:
    backoff = 1.0
    down_since: float | None = None

    def _connected() -> None:
        nonlocal backoff, down_since
        backoff = 1.0
        if down_since is not None:
            # WARNING so it lands next to the disconnect lines in the collector log
            logger.warning("binance liquidation ws reconnected after %.0fs", time.monotonic() - down_since)
            down_since = None

    while True:
        try:
            if connect is None:
                import websockets

                async with websockets.connect(ws_url, open_timeout=OPEN_TIMEOUT_S, ping_interval=PING_INTERVAL_S,
                                              ping_timeout=PING_TIMEOUT_S) as ws:
                    _connected()
                    async for message in ws:
                        parsed = _parse_force_order_message(message)
                        if parsed is None:
                            continue
                        symbol, side, notional, event_ts = parsed
                        store.record_event(
                            symbol=symbol,
                            side=side,
                            notional_usd=notional,
                            event_ts_ms=event_ts,
                        )
            else:
                ws = await connect(ws_url)
                _connected()
                recv = getattr(ws, "recv", None)
                if recv is None:
                    raise RuntimeError("connect() must return an object with async recv()")
                while True:
                    message = await recv()
                    parsed = _parse_force_order_message(message)
                    if parsed is None:
                        continue
                    symbol, side, notional, event_ts = parsed
                    store.record_event(
                        symbol=symbol,
                        side=side,
                        notional_usd=notional,
                        event_ts_ms=event_ts,
                    )
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001
            if down_since is None:
                down_since = time.monotonic()
            logger.warning("binance liquidation ws disconnected: %s: %s; retry in %.0fs",
                           type(exc).__name__, exc, backoff)
            await sleep(backoff)
            backoff = min(backoff * 2, 60.0)


def ensure_binance_liquidation_listener(
    *,
    db_path: str,
    enabled: bool = True,
    retention_ms: int | None = 86_400_000,
) -> asyncio.Task | None:
    """Start a singleton background task that feeds the rollup store.

    ``retention_ms=None`` keeps every event: the stream collector's store is the
    only liquidation history (OI-38); readers only query the last 24 h.
    """
    global _listener_task, _listener_store_path
    if not enabled:
        return None
    if _listener_task is not None and not _listener_task.done():
        if _listener_store_path == db_path:
            return _listener_task
        _listener_task.cancel()
        _listener_task = None

    store = LiquidationRollupStore(db_path, retention_ms=retention_ms)
    _listener_store_path = db_path

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None

    _listener_task = loop.create_task(_consume_binance_force_orders(store))
    return _listener_task
