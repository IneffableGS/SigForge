from __future__ import annotations

import httpx

from sigforge.layer1_data.http_client import market_data_http_client
from sigforge.layer1_data.sources.public_binance import FAPI_BASE, _futures_symbol

# Data-source provenance strings (also written to snapshot metadata).
SOURCE_BINANCE = "binance"
SOURCE_GATE = "gate"

# Gate.io futures endpoints (free public API; reachable when Binance returns HTTP 451).
GATE_API_BASE = "https://api.gateio.ws"

# Binance OI history period -> Gate contract_stats interval (both 5m/1h/4h/1d).
_GATE_OI_INTERVALS = {
    "5m": "5m",
    "1h": "1h",
    "4h": "4h",
    "1d": "1d",
}


def _gate_futures_symbol(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.replace("/", "_").upper()


async def _binance_funding_history(
    symbol: str,
    *,
    limit: int,
    base_url: str,
) -> list[tuple[int, float]]:
    url = f"{base_url.rstrip('/')}/fapi/v1/fundingRate"
    params = {"symbol": _futures_symbol(symbol), "limit": min(limit, 1000)}
    async with httpx.AsyncClient(timeout=20.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        rows = resp.json()
    out = [(int(row["fundingTime"]), float(row["fundingRate"])) for row in rows]
    out.sort(key=lambda item: item[0])
    return out


async def _gate_funding_history(
    symbol: str,
    *,
    limit: int,
) -> list[tuple[int, float]]:
    url = f"{GATE_API_BASE}/api/v4/futures/usdt/funding_rate"
    params = {"contract": _gate_futures_symbol(symbol), "limit": min(limit, 500)}
    async with market_data_http_client(timeout=20.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        rows = resp.json()
    if not isinstance(rows, list) or not rows:
        raise RuntimeError(f"gate funding history empty for {symbol}")
    # Gate returns newest first, timestamps in seconds -> ms to match OHLCV bars.
    out = [(int(row["t"]) * 1000, float(row["r"])) for row in rows]
    out.sort(key=lambda item: item[0])
    return out


async def fetch_funding_history_with_source(
    symbol: str,
    *,
    limit: int = 500,
    base_url: str = FAPI_BASE,
) -> tuple[list[tuple[int, float]], str]:
    """Funding history with provenance. Binance preferred; Gate.io fallback."""
    try:
        return await _binance_funding_history(symbol, limit=limit, base_url=base_url), SOURCE_BINANCE
    except Exception as binance_err:  # noqa: BLE001
        try:
            return await _gate_funding_history(symbol, limit=limit), SOURCE_GATE
        except Exception as gate_err:  # noqa: BLE001
            raise RuntimeError(
                f"funding history unavailable (binance={binance_err}; gate={gate_err})"
            ) from binance_err


async def _binance_open_interest_history(
    symbol: str,
    *,
    period: str,
    limit: int,
    base_url: str,
) -> list[tuple[int, float]]:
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
    out = [(int(row["timestamp"]), float(row["sumOpenInterest"])) for row in rows]
    out.sort(key=lambda item: item[0])
    return out


async def _gate_open_interest_history(
    symbol: str,
    *,
    interval: str,
    limit: int,
) -> list[tuple[int, float]]:
    url = f"{GATE_API_BASE}/api/v4/futures/usdt/contract_stats"
    params = {
        "contract": _gate_futures_symbol(symbol),
        "interval": interval,
        "limit": min(limit, 100),
    }
    async with market_data_http_client(timeout=20.0) as client:
        resp = await client.get(url, params=params)
        resp.raise_for_status()
        rows = resp.json()
    if not isinstance(rows, list) or not rows:
        raise RuntimeError(f"gate open interest history empty for {symbol}")
    # Gate contract_stats time is in seconds -> ms to match OHLCV bars.
    out = [(int(row["time"]) * 1000, float(row["open_interest"])) for row in rows]
    out.sort(key=lambda item: item[0])
    return out


async def fetch_open_interest_history_with_source(
    symbol: str,
    *,
    period: str = "1h",
    limit: int = 500,
    base_url: str = FAPI_BASE,
) -> tuple[list[tuple[int, float]], str]:
    """OI history with provenance. Binance preferred; Gate.io fallback."""
    period = normalize_oi_period(period)
    try:
        return (
            await _binance_open_interest_history(symbol, period=period, limit=limit, base_url=base_url),
            SOURCE_BINANCE,
        )
    except Exception as binance_err:  # noqa: BLE001
        interval = _GATE_OI_INTERVALS.get(period, "1h")
        try:
            return (
                await _gate_open_interest_history(symbol, interval=interval, limit=limit),
                SOURCE_GATE,
            )
        except Exception as gate_err:  # noqa: BLE001
            raise RuntimeError(
                f"open interest history unavailable (binance={binance_err}; gate={gate_err})"
            ) from binance_err


async def fetch_funding_history(
    symbol: str,
    *,
    limit: int = 500,
    base_url: str = FAPI_BASE,
) -> list[tuple[int, float]]:
    """Funding history (Binance preferred, Gate.io fallback). Provenance available via *_with_source."""
    series, _ = await fetch_funding_history_with_source(
        symbol, limit=limit, base_url=base_url
    )
    return series


async def fetch_open_interest_history(
    symbol: str,
    *,
    period: str = "1h",
    limit: int = 500,
    base_url: str = FAPI_BASE,
) -> list[tuple[int, float]]:
    """OI history (Binance preferred, Gate.io fallback). Provenance available via *_with_source."""
    series, _ = await fetch_open_interest_history_with_source(
        symbol, period=period, limit=limit, base_url=base_url
    )
    return series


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
