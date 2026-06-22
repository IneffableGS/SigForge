from __future__ import annotations

import asyncio

import httpx

from sigforge.layer1_data.models import DataKind, DataQuery

_INTERVAL_MAP = {
    "1m": "1m",
    "5m": "5m",
    "15m": "15m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
}


class PublicBinanceOHLCVSource:
    """Unauthenticated Binance mainnet klines."""

    source_id = "binance_public_ohlcv"
    data_kind = DataKind.OHLCV

    def __init__(self, base_url: str = "https://api.binance.com") -> None:
        self._base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> list[dict]:
        symbol = query.symbol.replace("/", "").upper()
        interval = _INTERVAL_MAP.get(query.timeframe or "1h", "1h")
        url = f"{self._base_url}/api/v3/klines"
        params = {"symbol": symbol, "interval": interval, "limit": query.limit}

        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            raw = resp.json()

        return [
            {
                "timestamp": int(row[0]),
                "open": float(row[1]),
                "high": float(row[2]),
                "low": float(row[3]),
                "close": float(row[4]),
                "volume": float(row[5]),
            }
            for row in raw
        ]


def _futures_symbol(symbol: str) -> str:
    return symbol.replace("/", "").upper()


class PublicBinanceFundingSource:
    """Binance USDT-M mainnet funding rate (no API key)."""

    source_id = "binance_public_funding"
    data_kind = DataKind.FUNDING

    def __init__(self, base_url: str = "https://fapi.binance.com") -> None:
        self._base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        url = f"{self._base_url}/fapi/v1/premiumIndex"
        params = {"symbol": _futures_symbol(query.symbol)}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        rate = data.get("lastFundingRate", 0.0)
        return {"funding_rate": float(rate)}


class PublicBinanceOpenInterestSource:
    """Binance USDT-M mainnet open interest (no API key)."""

    source_id = "binance_public_open_interest"
    data_kind = DataKind.OPEN_INTEREST

    def __init__(self, base_url: str = "https://fapi.binance.com") -> None:
        self._base_url = base_url.rstrip("/")

    async def fetch(self, query: DataQuery) -> dict[str, float]:
        url = f"{self._base_url}/fapi/v1/openInterest"
        params = {"symbol": _futures_symbol(query.symbol)}
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
        return {"open_interest": float(data.get("openInterest", 0.0))}


class PublicBinanceNewsSource:
    """Minimal headline fallback when RSS feeds fail."""

    source_id = "binance_announcements_stub"
    data_kind = DataKind.NEWS

    async def fetch(self, query: DataQuery) -> list[dict]:
        del query
        await asyncio.sleep(0)
        return [
            {
                "title": "Market data fallback active — configure news_feeds for live headlines",
                "url": "",
                "published_at": None,
                "source": "sigforge_fallback",
            }
        ]
