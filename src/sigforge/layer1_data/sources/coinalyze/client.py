from __future__ import annotations

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context

COINALYZE_BASE = "https://api.coinalyze.net/v1"


class CoinalyzeClient:
    def __init__(self, api_key: str, base_url: str = COINALYZE_BASE) -> None:
        self._api_key = api_key.strip()
        self._base_url = base_url.rstrip("/")

    @property
    def has_key(self) -> bool:
        return bool(self._api_key)

    async def get(self, path: str, params: dict | None = None) -> object:
        if not self.has_key:
            raise ValueError("missing_api_key")
        headers = {"api_key": self._api_key, "accept": "application/json"}
        url = f"{self._base_url}/{path.lstrip('/')}"
        async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=20.0) as client:
            resp = await client.get(url, params=params or {}, headers=headers)
            resp.raise_for_status()
            return resp.json()


def parse_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
