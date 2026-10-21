from __future__ import annotations

import httpx

from sigforge.layer1_data.http_client import market_data_http_client, shared_ssl_context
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
    async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=20.0) as client:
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
    async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=20.0) as client:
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


async def fetch_open_interest_history_paginated(
    symbol: str,
    *,
    period: str = "4h",
    start_utc_ms: int,
    end_utc_ms: int,
    page_limit: int = 100,
    max_pages: int = 80,
    pause_s: float = 0.25,
    client_factory=None,
) -> tuple[list[tuple[int, float]], str]:
    """OI-only research unit: deterministic Gate historical pagination.

    Walks Gate ``contract_stats`` backward from ``end_utc_ms`` using ``to``-only
    windows (no ``from``): Gate's public endpoint silently ignores/clamps
    ``to`` when a deep ``from`` is supplied, but honors ``to`` reliably when
    ``from`` is omitted. The client keeps a lower bound at ``start_utc_ms`` so
    only the requested window is collected. Rows are deduplicated by timestamp
    and returned as a stable ascending series. Gate fallback only (Binance 451
    in this environment); provenance string is always "gate". Bounded by
    ``max_pages`` so a server that stops honouring the window fails closed
    instead of looping.
    """
    import asyncio

    interval = _GATE_OI_INTERVALS.get(normalize_oi_period(period), "1h")
    contract = _gate_futures_symbol(symbol)
    collected: dict[int, float] = {}
    cursor_s = end_utc_ms // 1000
    start_s = start_utc_ms // 1000
    pages = 0

    async def _get(params: dict):
        if client_factory is not None:
            async with client_factory() as client:
                return await client.get(
                    f"{GATE_API_BASE}/api/v4/futures/usdt/contract_stats",
                    params=params,
                )
        async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=20.0) as client:
            return await client.get(
                f"{GATE_API_BASE}/api/v4/futures/usdt/contract_stats",
                params=params,
            )

    while cursor_s > start_s and pages < max_pages:
        pages += 1
        resp = await _get(
            {
                "contract": contract,
                "interval": interval,
                "limit": page_limit,
                "to": cursor_s,
            }
        )
        resp.raise_for_status()
        rows = resp.json()
        if not isinstance(rows, list) or not rows:
            break
        window: list[tuple[int, float]] = []
        for row in rows:
            ts = int(row["time"]) * 1000
            if start_s * 1000 <= ts <= cursor_s * 1000:
                collected[ts] = float(row["open_interest"])
                window.append((ts, float(row["open_interest"])))
        if not window:
            break
        earliest = min(t for t, _ in window)
        cursor_s = (earliest // 1000) - 1
        if pause_s:
            await asyncio.sleep(pause_s)

    ordered = sorted(collected.items())
    return [(t, v) for t, v in ordered], "gate"
