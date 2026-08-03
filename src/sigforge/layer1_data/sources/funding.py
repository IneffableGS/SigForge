from __future__ import annotations

import asyncio
from typing import Any

from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.http_client import market_data_http_client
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


class CcxtExchangeFundingSource:
    """Fetch funding via ccxt for any supported exchange (e.g. okx, bybit)."""

    data_kind = DataKind.FUNDING

    def __init__(
        self,
        exchange_id: str = "okx",
        *,
        market_type: str = "swap",
    ) -> None:
        from sigforge.core.exchange.ccxt_factory import create_market_data_exchange

        resolved = _resolve_ccxt_market_type(exchange_id, market_type)
        self.source_id = f"ccxt_{exchange_id}_{resolved}_funding"
        self._exchange = create_market_data_exchange(
            exchange_id,
            market_type=resolved,  # type: ignore[arg-type]
        )

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        symbol = _ccxt_perp_symbol(query.symbol)
        funding = await asyncio.to_thread(self._exchange.fetch_funding_rate, symbol)
        rate = funding.get("fundingRate")
        if rate is None:
            rate = 0.0
        mark = funding.get("markPrice") or funding.get("info", {}).get("markPrice")
        index = funding.get("indexPrice") or funding.get("info", {}).get("indexPrice")
        out: dict[str, float] = {"funding_rate": float(rate)}
        if mark is not None:
            out["mark_price"] = float(mark)
        if index is not None:
            out["index_price"] = float(index)
        return out


def _ccxt_perp_symbol(symbol: str) -> str:
    if ":" in symbol:
        return symbol
    if "/" in symbol:
        return f"{symbol}:USDT"
    return symbol


def _resolve_ccxt_market_type(exchange_id: str, market_type: str) -> str:
    exchange_id = exchange_id.lower()
    if exchange_id == "bybit" and market_type in ("future", "swap"):
        return "linear"
    if exchange_id == "okx" and market_type == "future":
        return "swap"
    return market_type


class GateFundingSource:
    """Funding rate via Gate.io public API (usable when Binance fapi returns HTTP 451)."""

    source_id = "gate_funding"
    data_kind = DataKind.FUNDING
    base_url = "https://api.gateio.ws"

    def __init__(self, base_url: str | None = None) -> None:
        if base_url is not None:
            self.base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        contract = _gate_futures_symbol(query.symbol)
        url = f"{self.base_url}/api/v4/futures/usdt/funding_rate"
        async with market_data_http_client(timeout=15.0) as client:
            resp = await client.get(url, params={"contract": contract})
            resp.raise_for_status()
            rows = resp.json()
        if not isinstance(rows, list) or not rows:
            raise RuntimeError(f"gate funding empty for {contract}")
        rate = rows[0].get("r")
        if rate is None:
            raise RuntimeError(f"gate funding missing rate for {contract}")
        return {"funding_rate": float(rate)}


def _gate_futures_symbol(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.replace("/", "_").upper()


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
