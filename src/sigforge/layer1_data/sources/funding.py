from __future__ import annotations

import asyncio
from typing import Any

from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.models import DataKind, DataQuery


class CcxtFundingSource:
    source_id = "ccxt_funding"
    data_kind = DataKind.FUNDING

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
        funding = await asyncio.to_thread(self._exchange.fetch_funding_rate, symbol)
        rate = funding.get("fundingRate")
        if rate is None:
            rate = 0.0
        return {"funding_rate": float(rate)}


class StaticFundingSource:
    source_id = "static_funding"
    data_kind = DataKind.FUNDING

    def __init__(
        self,
        funding_rate: float = 0.0001,
        *,
        mark_price: float = 42000.0,
        index_price: float = 41980.0,
    ) -> None:
        self._rate = funding_rate
        self._mark = mark_price
        self._index = index_price

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        del query
        return {
            "funding_rate": self._rate,
            "mark_price": self._mark,
            "index_price": self._index,
        }
