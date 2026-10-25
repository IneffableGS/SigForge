from __future__ import annotations

import asyncio
import json
import logging
from typing import TYPE_CHECKING

from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable

logger = logging.getLogger(__name__)

# forceOrder is served only under /market; the legacy /ws path connects but never delivers.
BINANCE_FORCE_ORDER_WS = "wss://fstream.binance.com/market/ws/!forceOrder@arr"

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
) -> None:
    backoff = 1.0
    while True:
        try:
            if connect is None:
                import websockets

                async with websockets.connect(ws_url, ping_interval=20, ping_timeout=20) as ws:
                    backoff = 1.0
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
                backoff = 1.0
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
            logger.warning("binance liquidation ws disconnected: %s; retry in %.0fs", exc, backoff)
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2, 60.0)


def ensure_binance_liquidation_listener(
    *,
    db_path: str,
    enabled: bool = True,
) -> asyncio.Task | None:
    """Start a singleton background task that feeds the rollup store."""
    global _listener_task, _listener_store_path
    if not enabled:
        return None
    if _listener_task is not None and not _listener_task.done():
        if _listener_store_path == db_path:
            return _listener_task
        _listener_task.cancel()
        _listener_task = None

    store = LiquidationRollupStore(db_path)
    _listener_store_path = db_path

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return None

    _listener_task = loop.create_task(_consume_binance_force_orders(store))
    return _listener_task
