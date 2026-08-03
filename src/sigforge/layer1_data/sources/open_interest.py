from __future__ import annotations

import asyncio
from typing import Any

from sigforge.core.exchange.ccxt_factory import create_binance_exchange
from sigforge.layer1_data.http_client import market_data_http_client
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


class GateOpenInterestSource:
    """Open interest via Gate.io public API (usable when Binance fapi returns HTTP 451)."""

    source_id = "gate_open_interest"
    data_kind = DataKind.OPEN_INTEREST
    base_url = "https://api.gateio.ws"

    def __init__(self, base_url: str | None = None) -> None:
        if base_url is not None:
            self.base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        from sigforge.layer1_data.sources.funding import _gate_futures_symbol

        contract = _gate_futures_symbol(query.symbol)
        url = f"{self.base_url}/api/v4/futures/usdt/contract_stats"
        async with market_data_http_client(timeout=15.0) as client:
            resp = await client.get(url, params={"contract": contract, "limit": 1})
            resp.raise_for_status()
            rows = resp.json()
        if not isinstance(rows, list) or not rows:
            raise RuntimeError(f"gate open interest empty for {contract}")
        value = rows[0].get("open_interest")
        if value is None:
            raise RuntimeError(f"gate open interest missing for {contract}")
        return {"open_interest": float(value)}


class StaticOpenInterestSource:
    source_id = "static_open_interest"
    data_kind = DataKind.OPEN_INTEREST

    def __init__(self, open_interest: float = 1_000_000.0) -> None:
        self._oi = open_interest

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        del query
        return {"open_interest": self._oi}
