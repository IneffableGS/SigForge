from __future__ import annotations

import time

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context

XOOMAR_BASE = "https://xoomar.com"


class XoomarClient:
    def __init__(self, base_url: str = XOOMAR_BASE) -> None:
        self._base_url = base_url.rstrip("/")
        self._cache_payload: dict | None = None
        self._cache_ts: float = 0.0
        self._cache_ttl_sec: float = 60.0

    async def get_market_liquidations(self) -> dict:
        now = time.monotonic()
        if self._cache_payload is not None and (now - self._cache_ts) < self._cache_ttl_sec:
            return self._cache_payload

        url = f"{self._base_url}/api/markets/liquidations"
        async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=20.0) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            envelope = resp.json()

        data = envelope.get("data") if isinstance(envelope, dict) else None
        if not isinstance(data, dict):
            raise ValueError("invalid_xoomar_payload")

        self._cache_payload = data
        self._cache_ts = now
        return data


def parse_float(value: object) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
