from __future__ import annotations

import asyncio

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery


class DerivedOnChainSource:
    """CoinGecko global metrics — BTC dominance (no API key)."""

    source_id = "derived_onchain"
    data_kind = DataKind.ONCHAIN

    async def fetch(self, query: DataQuery) -> dict:
        del query
        btc_dom = await self._fetch_btc_dominance()
        return {
            "status": "partial",
            "btc_dominance_pct": btc_dom,
            "exchange_balance_change_24h_usd": None,
            # No invented netflow — consumers must see unavailable vs cryptoquant.
            "exchange_netflow_proxy": None,
            "netflow_quality": "unavailable",
            "whale_activity": "neutral",
            "source": self.source_id,
        }

    @staticmethod
    async def _fetch_btc_dominance() -> float | None:
        url = "https://api.coingecko.com/api/v3/global"
        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=10.0) as client:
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
            "exchange_balance_change_24h_usd": 5_000_000.0,
            "exchange_netflow_proxy": 2_500_000.0,
            "whale_activity": "accumulating",
            "active_addresses_24h": 950_000.0,
            "hyperliquid_whale_alerts": 3,
            "source": "static",
        }

    async def fetch(self, query: DataQuery) -> dict:
        del query
        await asyncio.sleep(0)
        return dict(self._payload)
