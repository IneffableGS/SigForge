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
    """Unauthenticated Binance klines — secondary OHLCV fallback."""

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
