from __future__ import annotations

import asyncio
from typing import Any

from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.models import DataKind, DataQuery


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
        # Constructor-recorded market identity for explicit-vs-source conflict detection.
        self.market_type = default_type
        self._exchange = exchange or create_binance_exchange(
            api_key=api_key,
            api_secret=api_secret,
            testnet=testnet,
            market_type=default_type,  # type: ignore[arg-type]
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
