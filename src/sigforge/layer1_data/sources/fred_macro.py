from __future__ import annotations

import asyncio

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery

FRED_OBS_URL = "https://api.stlouisfed.org/fred/series/observations"
FRANKFURTER_URL = "https://api.frankfurter.app/latest"


async def _fred_latest(series_id: str, api_key: str) -> float | None:
    params = {
        "series_id": series_id,
        "api_key": api_key,
        "file_type": "json",
        "sort_order": "desc",
        "limit": 1,
    }
    async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=12.0) as client:
        resp = await client.get(FRED_OBS_URL, params=params)
        resp.raise_for_status()
        obs = resp.json().get("observations") or []
    if not obs:
        return None
    val = obs[0].get("value")
    if val in (None, "."):
        return None
    return float(val)


async def _frankfurter_usd_strength() -> float | None:
    async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=10.0) as client:
        resp = await client.get(FRANKFURTER_URL, params={"from": "USD", "to": "EUR"})
        resp.raise_for_status()
        eur = resp.json().get("rates", {}).get("EUR")
    if not eur:
        return None
    return float(eur)


class EnhancedMacroSource:
    """CoinGecko global stats + FRED DXY/treasury (optional) + Frankfurter USD proxy."""

    source_id = "enhanced_macro"
    data_kind = DataKind.MACRO

    def __init__(self, fred_api_key: str = "") -> None:
        self._fred_key = fred_api_key.strip()

    async def fetch(self, query: DataQuery) -> dict:
        del query
        base: dict = {"source": self.source_id}
        coingecko_error: str | None = None
        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=10.0) as client:
                resp = await client.get("https://api.coingecko.com/api/v3/global")
                resp.raise_for_status()
                g = resp.json()["data"]
            base.update(
                {
                    "status": "available",
                    "total_market_cap_usd": float(g["total_market_cap"]["usd"]),
                    "market_cap_change_24h_pct": float(g["market_cap_change_percentage_24h_usd"]),
                }
            )
        except Exception as exc:  # noqa: BLE001
            coingecko_error = str(exc)

        if self._fred_key:
            try:
                dxy = await _fred_latest("DTWEXBGS", self._fred_key)
                t10y = await _fred_latest("DGS10", self._fred_key)
                if dxy is not None:
                    base["dxy_index"] = dxy
                    base["usd_strength_proxy"] = dxy
                if t10y is not None:
                    base["treasury_10y_yield_pct"] = t10y
            except Exception:
                base["fred_status"] = "partial"
        else:
            try:
                proxy = await _frankfurter_usd_strength()
                if proxy is not None:
                    base["usd_strength_proxy"] = proxy
            except Exception:
                pass

        has_macro_fields = any(
            k in base
            for k in (
                "total_market_cap_usd",
                "dxy_index",
                "usd_strength_proxy",
                "treasury_10y_yield_pct",
            )
        )
        if "status" not in base:
            if has_macro_fields:
                base["status"] = "partial" if coingecko_error else "available"
            else:
                return {
                    "status": "fetch_failed",
                    "error": coingecko_error or "no macro fields",
                    "source": self.source_id,
                }
        if coingecko_error:
            base["coingecko_status"] = "fetch_failed"
            base["coingecko_error"] = coingecko_error

        await asyncio.sleep(0)
        return base
