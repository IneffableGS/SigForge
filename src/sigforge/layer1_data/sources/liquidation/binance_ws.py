from __future__ import annotations

import asyncio
import json
import logging
import re
import time
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sigforge.layer1_data.sources.liquidation.rollup_store import LiquidationRollupStore

if TYPE_CHECKING:
    from collections.abc import Awaitable, Callable, Mapping

logger = logging.getLogger(__name__)

# forceOrder is served only under /market; the legacy /ws path connects but never delivers.
# It carries COIN-M (dapi) contracts as well as USDⓈ-M ones.
BINANCE_FORCE_ORDER_WS = "wss://fstream.binance.com/market/ws/!forceOrder@arr"

# COIN-M quantities are contracts, each worth ``contractSize`` USD (100 for BTC, 10 for the
# others in the 2026-11-10 listing), so their notional is qty × contractSize, not qty × price.
COIN_M_EXCHANGE_INFO_URL = "https://dapi.binance.com/dapi/v1/exchangeInfo"
# dapi names every contract <BASE>USD_PERP or <BASE>USD_<yymmdd>; no USDⓈ-M symbol has this
# shape (fapi 942 / dapi 30 symbols, 2026-11-10). USD1-, U- and BTC-quoted USDⓈ-M contracts
# (BTCUSD1, BTCU, ETHBTC) are linear: qty is the base asset, as for USDT.
_COIN_M_SYMBOL = re.compile(r"[A-Z0-9]+USD_(?:PERP|\d{6})")
# An unknown COIN-M symbol (a new delivery contract) refreshes the listing at most this often.
CONTRACT_SIZE_RETRY_S = 300.0
# The start-up load retries a failed fetch after this delay, doubling up to CONTRACT_SIZE_RETRY_S.
WARM_RETRY_S = 30.0
WARM_TASK_NAME = "binance_liquidations_contract_sizes"

# Through the local proxy the TLS handshake can exceed the 10 s default (same as
# the stream collector, 2026-10-25), and one 20 s ping timeout under load started
# a 3-minute reconnect loop (2026-10-26). Pings stay on: the stream is sparse, so
# they are the only liveness check.
OPEN_TIMEOUT_S = 30
PING_INTERVAL_S = 20
PING_TIMEOUT_S = 60

_listener_task: asyncio.Task | None = None
_listener_store_path: str | None = None


def is_coin_m_symbol(symbol: str) -> bool:
    return bool(_COIN_M_SYMBOL.fullmatch(str(symbol).upper()))


@dataclass(frozen=True)
class ForceOrder:
    symbol: str
    side: str
    qty: float  # base asset for USDⓈ-M, contracts for COIN-M
    price: float
    event_ts_ms: int


def _parse_force_order(raw: str) -> ForceOrder | None:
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
        event_ts = int(order.get("T") or payload.get("E") or 0)
    except (TypeError, ValueError):
        return None
    return ForceOrder(symbol, side, qty, price, event_ts)


def force_order_notional_usd(order: ForceOrder, contract_size_usd: float | None = None) -> float | None:
    """USD notional of one forceOrder, or None when it cannot be stated.

    USDⓈ-M: qty × price (unchanged). COIN-M: contracts × ``contract_size_usd`` from dapi
    exchangeInfo; without it the event has no USD value and is skipped, never estimated.
    """
    if is_coin_m_symbol(order.symbol):
        if contract_size_usd is None or contract_size_usd <= 0:
            return None
        notional = order.qty * contract_size_usd
    else:
        notional = order.qty * order.price
    return notional if notional > 0 else None


def _valued(order: ForceOrder, contract_size_usd: float | None) -> tuple[str, str, float, int] | None:
    notional = force_order_notional_usd(order, contract_size_usd)
    if notional is None:
        if contract_size_usd is None and order.qty > 0 and is_coin_m_symbol(order.symbol):
            logger.warning("binance liquidation skipped: no dapi contractSize for %s (%s %s contracts at %s, T=%d)",
                           order.symbol, order.side, order.qty, order.price, order.event_ts_ms)
        return None
    return order.symbol, order.side, notional, order.event_ts_ms


def _parse_force_order_message(
    raw: str, contract_sizes: "Mapping[str, float] | None" = None,
) -> tuple[str, str, float, int] | None:
    """(symbol, side, notional_usd, event_ts_ms); COIN-M needs its contract size in ``contract_sizes``."""
    order = _parse_force_order(raw)
    if order is None:
        return None
    return _valued(order, (contract_sizes or {}).get(order.symbol))


def coin_m_contract_sizes(exchange_info: object) -> dict[str, float]:
    """dapi exchangeInfo -> {symbol: contractSize in USD}; entries without a positive size are left out."""
    out: dict[str, float] = {}
    symbols = exchange_info.get("symbols") if isinstance(exchange_info, dict) else None
    for row in symbols or []:
        try:
            symbol = str(row["symbol"]).upper()
            size = float(row["contractSize"])
        except (KeyError, TypeError, ValueError):
            continue
        if symbol and size > 0:
            out[symbol] = size
    odd = sorted(s for s in out if not is_coin_m_symbol(s))
    if odd:
        # such a contract would be valued as linear (qty × price): the symbol pattern needs updating
        logger.warning("dapi contracts outside the COIN-M symbol pattern: %s", ", ".join(odd))
    return out


async def fetch_coin_m_contract_sizes(url: str = COIN_M_EXCHANGE_INFO_URL) -> dict[str, float]:
    from sigforge.layer1_data.http_client import market_data_http_client

    async with market_data_http_client(timeout=15.0) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        return coin_m_contract_sizes(resp.json())


class CoinMContractSizes:
    """Per-process cache of dapi contract sizes.

    The listener loads it at start (``warm``) so that a transient network error does not
    cost the first COIN-M events: the collector's first fetch on 2026-11-10 failed once with
    ConnectError while 8 of 8 later fetches from the same host succeeded. Listed sizes do not
    change, so a symbol once known stays known; an unknown symbol refreshes the listing at
    most every ``retry_s``.
    """

    def __init__(
        self,
        fetch: "Callable[[], Awaitable[Mapping[str, float]]]" = fetch_coin_m_contract_sizes,
        *,
        retry_s: float = CONTRACT_SIZE_RETRY_S,
        clock: "Callable[[], float]" = time.monotonic,
    ) -> None:
        self._fetch = fetch
        self._retry_s = retry_s
        self._clock = clock
        self._sizes: dict[str, float] = {}
        self._attempted_at: float | None = None

    async def refresh(self) -> bool:
        """Fetch the listing once; False (and a warning) when it fails or lists nothing."""
        self._attempted_at = self._clock()
        try:
            fresh = await self._fetch()
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - COIN-M events are skipped until a fetch succeeds
            logger.warning("dapi exchangeInfo unavailable: %s: %s; COIN-M liquidations are skipped until it loads",
                           type(exc).__name__, exc)
            return False
        if not fresh:
            logger.warning("dapi exchangeInfo listed no contract sizes; COIN-M liquidations are skipped")
            return False
        self._sizes.update(fresh)
        return True

    async def warm(self, *, first_retry_s: float = WARM_RETRY_S,
                   sleep: "Callable[[float], Awaitable[object]]" = asyncio.sleep) -> None:
        """Load the listing, retrying after ``first_retry_s`` (doubling up to ``retry_s``) until it loads."""
        delay = first_retry_s
        while not await self.refresh():
            await sleep(delay)
            delay = min(delay * 2, self._retry_s)

    async def lookup(self, symbol: str) -> float | None:
        symbol = symbol.upper()
        if symbol not in self._sizes:
            now = self._clock()
            if self._attempted_at is None or now - self._attempted_at >= self._retry_s:
                await self.refresh()
        return self._sizes.get(symbol)


async def _record_force_order(store: LiquidationRollupStore, raw: str, sizes: CoinMContractSizes) -> None:
    order = _parse_force_order(raw)
    if order is None:
        return
    size = await sizes.lookup(order.symbol) if is_coin_m_symbol(order.symbol) else None
    valued = _valued(order, size)
    if valued is not None:
        symbol, side, notional, event_ts_ms = valued
        store.record_event(symbol=symbol, side=side, notional_usd=notional, event_ts_ms=event_ts_ms)


async def _consume_binance_force_orders(
    store: LiquidationRollupStore,
    *,
    ws_url: str = BINANCE_FORCE_ORDER_WS,
    connect: "Callable[[str], Awaitable[object]] | None" = None,
    sleep: "Callable[[float], Awaitable[object]]" = asyncio.sleep,
    contract_sizes: CoinMContractSizes | None = None,
    warm_contract_sizes: bool = False,
) -> None:
    sizes = contract_sizes or CoinMContractSizes()
    warm = (asyncio.get_running_loop().create_task(sizes.warm(), name=WARM_TASK_NAME)
            if warm_contract_sizes else None)
    try:
        await _consume_force_order_stream(store, sizes, ws_url=ws_url, connect=connect, sleep=sleep)
    finally:
        if warm is not None:
            warm.cancel()  # the listener's cancellation (collector shutdown) ends the start-up load too


async def _consume_force_order_stream(
    store: LiquidationRollupStore,
    sizes: CoinMContractSizes,
    *,
    ws_url: str,
    connect: "Callable[[str], Awaitable[object]] | None",
    sleep: "Callable[[float], Awaitable[object]]",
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
                        await _record_force_order(store, message, sizes)
            else:
                ws = await connect(ws_url)
                _connected()
                recv = getattr(ws, "recv", None)
                if recv is None:
                    raise RuntimeError("connect() must return an object with async recv()")
                while True:
                    await _record_force_order(store, await recv(), sizes)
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

    _listener_task = loop.create_task(_consume_binance_force_orders(store, warm_contract_sizes=True))
    return _listener_task
