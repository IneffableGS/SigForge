from __future__ import annotations

import asyncio
from typing import Any

from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.models import DataKind, DataQuery


class CcxtOpenInterestSource:
    source_id = "ccxt_open_interest"
    data_kind = DataKind.OPEN_INTEREST

    def __init__(
        self,
        exchange: Any | None = None,
        *,
        api_key: str = "",
        api_secret: str = "",
        testnet: bool = True,
    ) -> None:
        self._exchange = exchange or create_binance_exchange(
            api_key=api_key,
            api_secret=api_secret,
            testnet=testnet,
            market_type="future",
        )

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        symbol = query.symbol
        if ":USDT" not in symbol and "/" in symbol:
            symbol = f"{symbol}:USDT"
        oi = await asyncio.to_thread(self._exchange.fetch_open_interest, symbol)
        value = oi.get("openInterestAmount") or oi.get("openInterest") or 0.0
        return {"open_interest": float(value)}


class CcxtExchangeOpenInterestSource:
    """Fetch open interest via ccxt for any supported exchange (e.g. okx, bybit)."""

    data_kind = DataKind.OPEN_INTEREST

    def __init__(
        self,
        exchange_id: str = "okx",
        *,
        market_type: str = "swap",
    ) -> None:
        from sigforge.core.exchange.ccxt_factory import create_market_data_exchange
        from sigforge.layer1_data.sources.funding import _resolve_ccxt_market_type

        resolved = _resolve_ccxt_market_type(exchange_id, market_type)
        self.source_id = f"ccxt_{exchange_id}_{resolved}_open_interest"
        self._exchange = create_market_data_exchange(
            exchange_id,
            market_type=resolved,  # type: ignore[arg-type]
        )

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        from sigforge.layer1_data.sources.funding import _ccxt_perp_symbol

        symbol = _ccxt_perp_symbol(query.symbol)
        oi = await asyncio.to_thread(self._exchange.fetch_open_interest, symbol)
        value = oi.get("openInterestAmount") or oi.get("openInterest") or 0.0
        return {"open_interest": float(value)}


class StaticOpenInterestSource:
    source_id = "static_open_interest"
    data_kind = DataKind.OPEN_INTEREST

    def __init__(self, open_interest: float = 1_000_000.0) -> None:
        self._oi = open_interest

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        del query
        return {"open_interest": self._oi}
