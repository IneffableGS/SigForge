from __future__ import annotations

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context

COINGLASS_BASE = "https://open-api-v4.coinglass.com"


def coinglass_symbol(trading_symbol: str) -> str:
    base = trading_symbol.split(":")[0].split("/")[0].upper()
    return base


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
        async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=15.0) as client:
            resp = await client.get(url, params=params or {}, headers=headers)
            resp.raise_for_status()
            return resp.json()


def parse_latest_row(payload: object) -> dict | None:
    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    if isinstance(data, list) and data:
        row = data[-1]
        return row if isinstance(row, dict) else None
    if isinstance(data, dict):
        return data
    return None


def parse_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
