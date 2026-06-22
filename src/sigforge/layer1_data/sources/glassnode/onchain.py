from __future__ import annotations

import asyncio

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.glassnode.client import GlassnodeClient, glassnode_asset


class GlassnodeOnChainSource:
    """Glassnode distribution / addresses metrics (requires API key)."""

    source_id = "glassnode_onchain"
    data_kind = DataKind.ONCHAIN

    def __init__(self, api_key: str) -> None:
        self._client = GlassnodeClient(api_key)

    async def fetch(self, query: DataQuery) -> dict:
        if not self._client.has_key:
            return {"status": "fetch_failed", "reason": "missing_api_key", "source": self.source_id}

        asset = glassnode_asset(query.symbol)
        if asset is None:
            return {"status": "fetch_failed", "reason": "unsupported_asset", "source": self.source_id}

        exchange_netflow = None
        active_addresses = None
        try:
            exchange_netflow = await self._client.metric(
                "/v1/metrics/distribution/exchange_net_position_change",
                asset,
            )
        except Exception:
            pass
        try:
            active_addresses = await self._client.metric(
                "/v1/metrics/addresses/active_count",
                asset,
            )
        except Exception:
            pass

        if exchange_netflow is None and active_addresses is None:
            return {"status": "fetch_failed", "source": self.source_id}

        whale = "neutral"
        if exchange_netflow is not None:
            if exchange_netflow > 0:
                whale = "accumulating"
            elif exchange_netflow < 0:
                whale = "distributing"

        await asyncio.sleep(0)
        return {
            "status": "available",
            "exchange_netflow_proxy": exchange_netflow,
            "exchange_balance_change_24h_usd": exchange_netflow,
            "active_addresses_24h": active_addresses,
            "whale_activity": whale,
            "glassnode_asset": asset,
            "source": self.source_id,
        }
