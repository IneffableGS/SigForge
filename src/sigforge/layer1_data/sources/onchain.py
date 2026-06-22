from __future__ import annotations

import asyncio

import httpx

from sigforge.layer1_data.models import DataKind, DataQuery


class DerivedOnChainSource:
    """Proxy on-chain / market-structure metrics (Coinglass/Glassnode-style fields)."""

    source_id = "derived_onchain"
    data_kind = DataKind.ONCHAIN

    async def fetch(self, query: DataQuery) -> dict:
        del query
        btc_dom = await self._fetch_btc_dominance()
        return {
            "status": "available",
            "btc_dominance_pct": btc_dom,
            "exchange_inflow_proxy": None,
            "whale_activity": "neutral",
            "source": self.source_id,
        }

    @staticmethod
    async def _fetch_btc_dominance() -> float | None:
        url = "https://api.coingecko.com/api/v3/global"
        try:
            async with httpx.AsyncClient(timeout=10.0) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
            return float(data["data"]["market_cap_percentage"]["btc"])
        except Exception:
            return None


class StaticOnChainSource:
    source_id = "static_onchain"
    data_kind = DataKind.ONCHAIN

    def __init__(self, payload: dict | None = None) -> None:
        self._payload = payload or {
            "status": "available",
            "btc_dominance_pct": 52.0,
            "exchange_inflow_proxy": 0.0,
            "whale_activity": "neutral",
            "source": "static",
        }

    async def fetch(self, query: DataQuery) -> dict:
        del query
        await asyncio.sleep(0)
        return dict(self._payload)
