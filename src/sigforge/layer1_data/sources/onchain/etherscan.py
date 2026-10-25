from __future__ import annotations

from datetime import datetime, timedelta, timezone

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.onchain.schema import WHALE_NEUTRAL, base_asset

# V1 (https://api.etherscan.io/api) answers every call with "NOTOK: deprecated V1
# endpoint" since the V2 migration; V2 is one endpoint for all chains (2026-10-26).
ETHERSCAN_API = "https://api.etherscan.io/v2/api"
ETHEREUM_CHAIN_ID = "1"


class EtherscanOnChainSource:
    """ETH network activity via Etherscan free API key."""

    source_id = "etherscan_onchain"
    data_kind = DataKind.ONCHAIN

    def __init__(self, api_key: str = "") -> None:
        self._api_key = api_key.strip()

    @property
    def has_key(self) -> bool:
        return bool(self._api_key)

    async def fetch(self, query: DataQuery) -> dict:
        if base_asset(query.symbol) != "ETH":
            return {"status": "skipped", "reason": "not_eth", "source": self.source_id}

        if not self.has_key:
            return {"status": "fetch_failed", "reason": "missing_api_key", "source": self.source_id}

        daily_tx = await self._daily_tx_latest()
        gas_gwei = await self._gas_gwei()

        if daily_tx is None and gas_gwei is None:
            return {"status": "fetch_failed", "source": self.source_id}

        return {
            "status": "available",
            "active_addresses_24h": daily_tx,
            "eth_daily_tx_proxy": daily_tx,
            "gas_price_gwei": gas_gwei,
            "exchange_netflow_proxy": None,
            "whale_activity": WHALE_NEUTRAL,
            "chain": "eth",
            "source": self.source_id,
        }

    async def _daily_tx_latest(self) -> float | None:
        # Etherscan dates are UTC: a local "today" ahead of UTC is rejected.
        # stats/dailytx is an API Pro endpoint; on a free key it returns None.
        end = datetime.now(timezone.utc).date()
        start = end - timedelta(days=3)
        params = {
            "chainid": ETHEREUM_CHAIN_ID,
            "module": "stats",
            "action": "dailytx",
            "startdate": start.isoformat(),
            "enddate": end.isoformat(),
            "sort": "desc",
            "apikey": self._api_key,
        }
        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=12.0) as client:
                resp = await client.get(ETHERSCAN_API, params=params)
                resp.raise_for_status()
                payload = resp.json()
            if payload.get("status") != "1":
                return None
            rows = payload.get("result") or []
            if not rows:
                return None
            latest = rows[0]
            val = latest.get("transactionCount") or latest.get("unixTimeStamp")
            if isinstance(latest, dict) and "transactionCount" in latest:
                return float(latest["transactionCount"])
            if isinstance(latest, dict) and "value" in latest:
                return float(latest["value"])
            return float(val) if val is not None else None
        except Exception:
            return None

    async def _gas_gwei(self) -> float | None:
        params = {
            "chainid": ETHEREUM_CHAIN_ID,
            "module": "gastracker",
            "action": "gasoracle",
            "apikey": self._api_key,
        }
        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=12.0) as client:
                resp = await client.get(ETHERSCAN_API, params=params)
                resp.raise_for_status()
                payload = resp.json()
            result = payload.get("result") or {}
            propose = result.get("ProposeGasPrice") or result.get("SafeGasPrice")
            return float(propose) if propose is not None else None
        except Exception:
            return None
