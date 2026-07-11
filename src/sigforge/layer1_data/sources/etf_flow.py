"""BTC spot ETF daily net-flow source (httpx SourceProducer style).

Provider notes (2026-07)
------------------------
There is **no stable keyless public JSON** ETF-flow API. Commercial providers
(SoSoValue OpenAPI, Coinglass ETF endpoints) require API keys. This module:

1. Hits a configurable HTTP JSON URL (`EtfFlowSettings.url`) with optional
   API-key header (default ``x-soso-api-key`` for SoSoValue-compatible hosts).
2. Parses common shapes via :func:`parse_etf_flow_payload`.
3. On missing URL, disabled provider, HTTP/parse failure →
   ``etf_flow_24h_usd=None`` and ``status=degraded`` — **never** the
   ``StaticDerivativesSource`` 150M constant (test/static hubs only).

Wire through :class:`DerivativesStackSource` so PRODUCTION DERIVATIVES payloads
can carry ``etf_flow_24h_usd`` when the HTTP provider succeeds.
"""

from __future__ import annotations

from typing import Any, Literal

import httpx

from sigforge.layer1_data.models import DataKind, DataQuery

ProviderKind = Literal["auto", "http", "disabled"]


def parse_etf_flow_payload(payload: Any) -> float | None:
    """Extract latest 24h net inflow (USD) from common ETF JSON shapes."""
    if not isinstance(payload, dict):
        return None
    for key in ("etf_flow_24h_usd", "totalNetInflow", "net_inflow", "netInflow"):
        val = payload.get(key)
        if val is not None:
            try:
                return float(val)
            except (TypeError, ValueError):
                continue
    data = payload.get("data")
    if isinstance(data, list) and data:
        row = data[-1] if isinstance(data[-1], dict) else None
        if row is not None:
            return parse_etf_flow_payload(row)
    if isinstance(data, dict):
        return parse_etf_flow_payload(data)
    return None


class EtfFlowSource:
    """Fetch BTC ETF 24h net flow via configurable HTTP JSON endpoint."""

    source_id = "etf_flow"
    data_kind = DataKind.DERIVATIVES

    def __init__(
        self,
        *,
        enabled: bool = True,
        provider: ProviderKind = "auto",
        url: str = "",
        api_key: str = "",
        api_key_header: str = "x-soso-api-key",
    ) -> None:
        self._enabled = enabled
        self._provider = provider
        self._url = (url or "").strip()
        self._api_key = (api_key or "").strip()
        self._api_key_header = (api_key_header or "x-soso-api-key").strip()

    def _degraded(self, reason: str) -> dict:
        return {
            "status": "degraded",
            "etf_flow_24h_usd": None,
            "source": self.source_id,
            "reason": reason,
        }

    async def fetch(self, query: DataQuery) -> dict:
        del query
        if not self._enabled or self._provider == "disabled":
            return self._degraded("disabled")
        if not self._url:
            return self._degraded("no_url")

        headers: dict[str, str] = {"accept": "application/json"}
        if self._api_key:
            headers[self._api_key_header] = self._api_key

        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(self._url, headers=headers)
                resp.raise_for_status()
                payload = resp.json()
        except Exception as exc:  # noqa: BLE001
            return {**self._degraded("fetch_failed"), "errors": [str(exc)]}

        flow = parse_etf_flow_payload(payload)
        if flow is None:
            return self._degraded("parse_empty")
        return {
            "status": "available",
            "etf_flow_24h_usd": flow,
            "source": self.source_id,
        }
