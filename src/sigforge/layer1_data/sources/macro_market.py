from __future__ import annotations

import asyncio

import httpx

from sigforge.layer1_data.models import DataKind, DataQuery


class GlobalMacroSource:
    """BTC dominance + total crypto market cap (public API)."""

    source_id = "global_macro"
    data_kind = DataKind.MACRO

    async def fetch(self, query: DataQuery) -> dict:
        del query
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get("https://api.coingecko.com/api/v3/global")
                resp.raise_for_status()
                g = resp.json()["data"]
            return {
                "status": "available",
                "btc_dominance_pct": float(g["market_cap_percentage"]["btc"]),
                "total_market_cap_usd": float(g["total_market_cap"]["usd"]),
                "market_cap_change_24h_pct": float(g["market_cap_change_percentage_24h_usd"]),
                "source": self.source_id,
            }
        except Exception as exc:
            return {"status": "fetch_failed", "error": str(exc), "source": self.source_id}


class StaticMacroSource:
    source_id = "static_macro"
    data_kind = DataKind.MACRO

    def __init__(self, payload: dict | None = None) -> None:
        self._payload = payload or {
            "status": "available",
            "btc_dominance_pct": 52.0,
            "total_market_cap_usd": 2_500_000_000_000.0,
            "market_cap_change_24h_pct": 0.5,
            "source": "static",
        }

    async def fetch(self, query: DataQuery) -> dict:
        del query
        await asyncio.sleep(0)
        return dict(self._payload)
