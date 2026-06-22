from __future__ import annotations

import asyncio

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.coinglass.client import CoinglassClient, coinglass_symbol
from sigforge.layer1_data.sources.onchain import DerivedOnChainSource


def _whale_activity(netflow: float | None) -> str:
    if netflow is None:
        return "neutral"
    if netflow > 0:
        return "accumulating"
    if netflow < 0:
        return "distributing"
    return "neutral"


class CoinglassOnChainSource:
    source_id = "coinglass_onchain"
    data_kind = DataKind.ONCHAIN

    def __init__(self, api_key: str) -> None:
        self._client = CoinglassClient(api_key)

    async def fetch(self, query: DataQuery) -> dict:
        if not self._client.has_key:
            return {"status": "fetch_failed", "reason": "missing_api_key", "source": self.source_id}

        coin = coinglass_symbol(query.symbol)
        derived = DerivedOnChainSource()
        dominance = await derived._fetch_btc_dominance()  # noqa: SLF001

        balance_change = None
        netflow = None
        try:
            balance_raw = await self._client.get(
                "/api/exchange/balance/chart",
                {"symbol": coin, "interval": "1d"},
            )
            if isinstance(balance_raw, list) and len(balance_raw) >= 2:
                latest = balance_raw[-1]
                prev = balance_raw[-2]
                if isinstance(latest, dict) and isinstance(prev, dict):
                    balance_change = float(latest.get("balance", 0)) - float(prev.get("balance", 0))
                    netflow = balance_change
            elif isinstance(balance_raw, dict):
                balance_change = balance_raw.get("balanceChange24h")
                netflow = balance_raw.get("netFlow24h", balance_change)
        except Exception:
            pass

        if netflow is None:
            try:
                net_raw = await self._client.get(
                    "/api/futures/v2/net-position/history",
                    {"symbol": coin, "interval": "1h", "limit": 2},
                )
                if isinstance(net_raw, list) and len(net_raw) >= 2:
                    netflow = float(net_raw[-1].get("netPosition", 0)) - float(
                        net_raw[-2].get("netPosition", 0),
                    )
            except Exception:
                pass

        status = "available" if netflow is not None else "partial"
        whale_alerts = 0
        try:
            hl_raw = await self._client.get("/api/hyperliquid/whale-alert", {"limit": 20})
            if isinstance(hl_raw, list):
                whale_alerts = len(hl_raw)
        except Exception:
            pass

        await asyncio.sleep(0)
        return {
            "status": status,
            "btc_dominance_pct": dominance,
            "exchange_balance_change_24h_usd": balance_change,
            "exchange_netflow_proxy": netflow,
            "whale_activity": _whale_activity(
                float(netflow) if netflow is not None else None,
            ),
            "hyperliquid_whale_alerts": whale_alerts,
            "source": self.source_id,
        }
