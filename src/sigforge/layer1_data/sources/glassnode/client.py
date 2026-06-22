from __future__ import annotations

import httpx

GLASSNODE_BASE = "https://api.glassnode.com"

_GLASSNODE_ASSETS = {"BTC", "ETH", "SOL", "BNB", "DOGE", "XRP", "TRX"}


def glassnode_asset(symbol: str) -> str | None:
    base = symbol.split(":")[0].split("/")[0].upper()
    return base if base in _GLASSNODE_ASSETS else None


def _latest_value(rows: object) -> float | None:
    if not isinstance(rows, list) or not rows:
        return None
    last = rows[-1]
    if isinstance(last, dict):
        val = last.get("v")
        if val is not None:
            return float(val)
    return None


class GlassnodeClient:
    def __init__(self, api_key: str, base_url: str = GLASSNODE_BASE) -> None:
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")

    @property
    def has_key(self) -> bool:
        return bool(self._api_key)

    async def metric(self, path: str, asset: str, *, interval: str = "24h") -> float | None:
        if not self.has_key:
            raise ValueError("missing_api_key")
        params = {"a": asset, "i": interval, "api_key": self._api_key}
        url = f"{self._base_url}{path}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return _latest_value(resp.json())
