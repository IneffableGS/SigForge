from __future__ import annotations

import httpx

from sigforge.layer1_data.sources.public_binance import FAPI_BASE, _futures_symbol


async def fetch_funding_history(
    symbol: str,
    *,
    limit: int = 500,
    base_url: str = FAPI_BASE,
) -> list[tuple[int, float]]:
    url = f"{base_url.rstrip('/')}/fapi/v1/fundingRate"
    params = {"symbol": _futures_symbol(symbol), "limit": min(limit, 1000)}
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        rows = resp.json()
    return [(int(row["fundingTime"]), float(row["fundingRate"])) for row in rows]


async def fetch_open_interest_history(
    symbol: str,
    *,
    period: str = "1h",
    limit: int = 500,
    base_url: str = FAPI_BASE,
) -> list[tuple[int, float]]:
    period = normalize_oi_period(period)
    url = f"{base_url.rstrip('/')}/futures/data/openInterestHist"
    params = {
        "symbol": _futures_symbol(symbol),
        "period": period,
        "limit": min(limit, 500),
    }
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        rows = resp.json()
    return [(int(row["timestamp"]), float(row["sumOpenInterest"])) for row in rows]


_OI_PERIOD_MAP = {
    "1m": "5m",
    "3m": "5m",
    "5m": "5m",
    "15m": "5m",
    "30m": "5m",
    "1h": "1h",
    "2h": "1h",
    "4h": "4h",
    "6h": "4h",
    "12h": "4h",
    "1d": "1d",
    "3d": "1d",
    "1w": "1d",
}


def normalize_oi_period(timeframe: str) -> str:
    """Map OHLCV timeframe to Binance open-interest history period."""
    return _OI_PERIOD_MAP.get(timeframe.lower(), "1h")
