from __future__ import annotations

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.onchain.schema import WHALE_NEUTRAL, base_asset, whale_from_netflow

CRYPTOQUANT_BASE = "https://api.cryptoquant.com/v1"

# CryptoQuant asset slug per trading base
CQ_ASSET: dict[str, str] = {
    "BTC": "btc",
    "ETH": "eth",
}


def parse_cryptoquant_netflow(payload: object) -> float | None:
    """Extract latest netflow from CryptoQuant exchange-flows response."""
    if not isinstance(payload, dict):
        return None
    result = payload.get("result")
    if not isinstance(result, dict):
        return None
    rows = result.get("data")
    if not isinstance(rows, list) or not rows:
        return None
    row = rows[-1]
    if not isinstance(row, dict):
        return None
    for key in ("netflow_total", "netflow", "value"):
        val = row.get(key)
        if val is not None:
            try:
                return float(val)
            except (TypeError, ValueError):
                continue
    return None


class CryptoQuantClient:
    def __init__(self, api_key: str, base_url: str = CRYPTOQUANT_BASE) -> None:
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")

    @property
    def has_key(self) -> bool:
        return bool(self._api_key)

    async def get(self, path: str, params: dict | None = None) -> object:
        if not self.has_key:
            raise ValueError("missing_api_key")
        headers = {"Authorization": f"Bearer {self._api_key}", "accept": "application/json"}
        url = f"{self._base_url}{path}"
        async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=15.0) as client:
            resp = await client.get(url, params=params or {}, headers=headers)
            resp.raise_for_status()
            return resp.json()


class CryptoQuantOnChainSource:
    """Exchange netflow proxy via CryptoQuant (BTC + ETH)."""

    source_id = "cryptoquant_onchain"
    data_kind = DataKind.ONCHAIN

    def __init__(self, api_key: str = "", *, exchange: str = "all_exchange") -> None:
        self._client = CryptoQuantClient(api_key)
        self._exchange = exchange.strip() or "all_exchange"

    async def fetch(self, query: DataQuery) -> dict:
        if not self._client.has_key:
            return {"status": "fetch_failed", "reason": "missing_api_key", "source": self.source_id}

        asset = base_asset(query.symbol)
        cq_asset = CQ_ASSET.get(asset)
        if cq_asset is None:
            return {"status": "skipped", "reason": "unsupported_asset", "source": self.source_id}

        netflow = await self._fetch_netflow(cq_asset)
        if netflow is None:
            return {"status": "fetch_failed", "source": self.source_id}

        return {
            "status": "available",
            "exchange_netflow_proxy": netflow,
            "exchange_balance_change_24h_usd": netflow,
            "whale_activity": whale_from_netflow(netflow),
            "netflow_quality": "cryptoquant",
            "cryptoquant_exchange": self._exchange,
            "cryptoquant_asset": cq_asset,
            "source": self.source_id,
        }

    async def _fetch_netflow(self, cq_asset: str) -> float | None:
        path = f"/{cq_asset}/exchange-flows/netflow"
        params = {"exchange": self._exchange, "window": "day", "limit": 1}
        try:
            payload = await self._client.get(path, params)
            return parse_cryptoquant_netflow(payload)
        except Exception:
            return None
