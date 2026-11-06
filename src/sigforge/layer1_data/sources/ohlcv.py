from __future__ import annotations

import asyncio
from typing import Any

from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.models import DataKind, DataQuery

SERVER_TIME_UNAVAILABLE = "VENUE_SERVER_TIME_UNAVAILABLE"
FETCH_RETRY_DELAYS_S = (2.0, 5.0)  # CcxtOHLCVSource.fetch: 3 attempts on ccxt.NetworkError only
_MARKET_TYPES = {"spot": ["spot"], "future": ["linear"], "swap": ["linear"], "delivery": ["inverse"]}


class ServerTimeUnavailableError(RuntimeError):
    """The venue clock could not be obtained (never substituted with local time)."""


class StaticOHLCVSource:
    """In-memory OHLCV source for tests and offline demos."""

    source_id = "static_ohlcv"
    data_kind = DataKind.OHLCV

    def __init__(self, bars: list[dict[str, Any]] | None = None) -> None:
        self._bars = bars or []

    async def fetch(self, query: DataQuery) -> list[dict[str, Any]]:
        return self._bars[: query.limit]


class CcxtOHLCVSource:
    """Fetch OHLCV via ccxt (Binance spot/futures)."""

    source_id = "ccxt_ohlcv"
    data_kind = DataKind.OHLCV

    def __init__(
        self,
        exchange: Any | None = None,
        *,
        api_key: str = "",
        api_secret: str = "",
        testnet: bool = True,
        default_type: str = "spot",
    ) -> None:
        self.market_type: str = str(default_type or "spot")
        _factory_type = str(default_type or "spot")
        if _factory_type.strip().lower() == "futures":
            _factory_type = "future"
        types = None
        if exchange is None:
            exchange = create_binance_exchange(
                api_key=api_key,
                api_secret=api_secret,
                testnet=testnet,
                market_type=_factory_type,  # type: ignore[arg-type]
            )
            # ccxt loads spot, USD-M and COIN-M markets (three hosts) before any fetch; one host down failed it
            types = _MARKET_TYPES.get(_factory_type.strip().lower())
            if types:
                exchange.options["fetchMarkets"] = {**exchange.options.get("fetchMarkets", {}), "types": types}
        # spot exchangeInfo is ~18 MB and the route to Binance drops large downloads; it takes a symbol
        # filter (USD-M ignores one and is ~1 MB), so a spot source it built loads only the queried markets
        self._per_symbol_markets = types == ["spot"]
        self._exchange = exchange

    def _fetch_ohlcv(self, symbol: str, timeframe: str, since: Any, limit: Any) -> list:
        exchange = self._exchange
        if self._per_symbol_markets and symbol not in (exchange.markets or {}):
            found = exchange.fetch_markets({"symbol": symbol.split(":")[0].replace("/", "")})
            exchange.set_markets(list((exchange.markets or {}).values()) + list(found))
        return exchange.fetch_ohlcv(symbol, timeframe, since, limit)

    async def fetch(self, query: DataQuery) -> list[dict[str, Any]]:
        import ccxt

        timeframe = query.timeframe or "1h"
        for delay in (*FETCH_RETRY_DELAYS_S, None):
            try:
                raw = await asyncio.to_thread(
                    self._fetch_ohlcv,
                    query.symbol,
                    timeframe,
                    query.since,
                    query.limit,
                )
                break
            except ccxt.NetworkError:  # read-only public data: a dropped connection is retried, nothing else
                if delay is None:
                    raise
                await asyncio.sleep(delay)
        return [
            {
                "timestamp": row[0],
                "open": row[1],
                "high": row[2],
                "low": row[3],
                "close": row[4],
                "volume": row[5],
            }
            for row in raw
        ]

    async def fetch_server_time_ms(self) -> int:
        """Venue-authoritative server time (ms).

        Closed-candle admission depends on this instant, so an unavailable venue
        clock is a hard failure: there is deliberately NO local-clock fallback.
        """
        try:
            raw = await asyncio.to_thread(self._exchange.fetch_time)
        except Exception as exc:  # noqa: BLE001 - any venue failure fails closed
            raise ServerTimeUnavailableError(
                f"{SERVER_TIME_UNAVAILABLE}:{type(exc).__name__}"
            ) from exc
        if raw is None or isinstance(raw, bool):
            raise ServerTimeUnavailableError(SERVER_TIME_UNAVAILABLE)
        try:
            return int(raw)
        except (TypeError, ValueError) as exc:
            raise ServerTimeUnavailableError(SERVER_TIME_UNAVAILABLE) from exc


class CcxtExchangeOHLCVSource:
    """Fetch OHLCV via ccxt for any supported exchange (e.g. okx)."""

    data_kind = DataKind.OHLCV

    def __init__(
        self,
        exchange_id: str = "okx",
        *,
        market_type: str = "spot",
        testnet: bool = False,
    ) -> None:
        from sigforge.core.exchange.ccxt_factory import create_market_data_exchange
        from sigforge.layer1_data.sources.funding import _resolve_ccxt_market_type

        resolved = _resolve_ccxt_market_type(exchange_id, market_type)
        self.source_id = f"ccxt_{exchange_id}_{resolved}_ohlcv"
        self._exchange = create_market_data_exchange(
            exchange_id,
            testnet=testnet,
            market_type=resolved,  # type: ignore[arg-type]
        )

    async def fetch(self, query: DataQuery) -> list[dict[str, Any]]:
        timeframe = query.timeframe or "1h"
        raw = await asyncio.to_thread(
            self._exchange.fetch_ohlcv,
            query.symbol,
            timeframe,
            query.since,
            query.limit,
        )
        return [
            {
                "timestamp": row[0],
                "open": row[1],
                "high": row[2],
                "low": row[3],
                "close": row[4],
                "volume": row[5],
            }
            for row in raw
        ]
