from __future__ import annotations

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.onchain.schema import (
    WHALE_NEUTRAL,
    base_asset,
    whale_from_mempool_fees,
)

MEMPOOL_FEES_URL = "https://mempool.space/api/v1/fees/recommended"
MEMPOOL_STATS_URL = "https://mempool.space/api/mempool"
BLOCKCHAIN_ACTIVE_URL = "https://api.blockchain.info/charts/n-unique-addresses"


class MempoolBtcOnChainSource:
    """BTC network signals via mempool.space + blockchain.com active addresses (no API key)."""

    source_id = "mempool_btc_onchain"
    data_kind = DataKind.ONCHAIN

    async def fetch(self, query: DataQuery) -> dict:
        if base_asset(query.symbol) != "BTC":
            return {"status": "skipped", "reason": "not_btc", "source": self.source_id}

        fastest_fee = None
        mempool_tx_count = None
        errors: list[str] = []

        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=12.0) as client:
                fee_resp, pool_resp = await client.get(MEMPOOL_FEES_URL), await client.get(MEMPOOL_STATS_URL)
                fee_resp.raise_for_status()
                pool_resp.raise_for_status()
                fees = fee_resp.json()
                pool = pool_resp.json()
            fastest_fee = float(fees.get("fastestFee", 0) or 0) or None
            if isinstance(pool, dict):
                mempool_tx_count = pool.get("count")
        except Exception as exc:  # noqa: BLE001
            errors.append(str(exc))

        active_addresses = await self._btc_unique_addresses()

        if fastest_fee is None and active_addresses is None:
            return {"status": "fetch_failed", "source": self.source_id, "errors": errors}

        whale = whale_from_mempool_fees(fastest_fee) if fastest_fee is not None else WHALE_NEUTRAL
        return {
            "status": "partial" if errors else "available",
            "active_addresses_24h": active_addresses,
            "mempool_fastest_fee_sat_vb": fastest_fee,
            "mempool_tx_count": mempool_tx_count,
            "whale_activity": whale,
            "chain": "btc",
            "source": self.source_id,
        }

    @staticmethod
    async def _btc_unique_addresses() -> float | None:
        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=12.0) as client:
                resp = await client.get(
                    BLOCKCHAIN_ACTIVE_URL,
                    params={"timespan": "2days", "format": "json", "sampled": "true"},
                )
                resp.raise_for_status()
                data = resp.json()
            values = data.get("values") or []
            if not values:
                return None
            latest = values[-1]
            return float(latest.get("y", 0) or 0) or None
        except Exception:
            return None
