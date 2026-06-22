from __future__ import annotations

import httpx

COINGLASS_BASE = "https://open-api-v4.coinglass.com"


def coinglass_symbol(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.split("/")[0].upper()


def binance_futures_symbol(symbol: str) -> str:
    base = symbol.split(":")[0] if ":" in symbol else symbol
    return base.replace("/", "").upper()


class CoinglassClient:
    def __init__(self, api_key: str, base_url: str = COINGLASS_BASE) -> None:
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")

    @property
    def has_key(self) -> bool:
        return bool(self._api_key)

    async def get(self, path: str, params: dict | None = None) -> object:
        if not self.has_key:
            raise ValueError("missing_api_key")
        headers = {"CG-API-KEY": self._api_key, "accept": "application/json"}
        url = f"{self._base_url}{path}"
        async with httpx.AsyncClient(timeout=15.0) as client:
            resp = await client.get(url, params=params or {}, headers=headers)
            resp.raise_for_status()
            payload = resp.json()
        if isinstance(payload, dict) and "data" in payload:
            return payload["data"]
        return payload
