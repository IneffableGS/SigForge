"""BTC spot ETF daily net-flow source (file cache + httpx).

Provider notes (2026-07)
------------------------
There is **no stable keyless public JSON** ETF-flow API. Commercial providers
(SoSoValue OpenAPI, Coinglass ETF endpoints) require API keys. This module:

1. Optionally loads Farside-synced JSON under ``dir_path`` (``{asset}.json``).
2. Hits a configurable HTTP JSON URL (`EtfFlowSettings.url`) with optional
   API-key header (default ``x-soso-api-key`` for SoSoValue-compatible hosts).
3. Parses common shapes via :func:`parse_etf_flow_payload`.
4. On missing URL/file, disabled provider, HTTP/parse failure, or stale
   ``as_of`` → ``etf_flow_24h_usd`` may still be set but ``status=degraded`` —
   **never** the ``StaticDerivativesSource`` 150M constant (test/static hubs only).

Wire through :class:`DerivativesStackSource` so PRODUCTION DERIVATIVES payloads
can carry ``etf_flow_24h_usd`` when the file or HTTP provider succeeds.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

import httpx

from sigforge.layer1_data.http_client import shared_ssl_context
from sigforge.layer1_data.models import DataKind, DataQuery

ProviderKind = Literal["auto", "http", "disabled", "farside_file"]

_ASSET_BY_BASE = {"BTC": "btc", "ETH": "eth", "SOL": "sol", "HYPE": "hype"}


def symbol_to_etf_asset(symbol: str) -> str | None:
    """Map trading symbol to Farside cache asset key (btc/eth/sol/hype)."""
    base = symbol.split(":")[0].split("/")[0].upper()
    return _ASSET_BY_BASE.get(base)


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


def _weekdays_between(start: date, end: date) -> int:
    """Mon-Fri days in (start, end]; 0 when end <= start."""
    days = (end - start).days
    if days <= 0:
        return 0
    full_weeks, rest = divmod(days, 7)
    count = full_weeks * 5
    for offset in range(1, rest + 1):
        if (start.weekday() + offset) % 7 < 5:
            count += 1
    return count


def _as_of_is_stale(as_of: str | None, max_age_days: int, *, today: date | None = None) -> bool:
    """ETF flows are published per US trading day, so age counts weekdays only:
    a Friday row read on Monday is 1 day old, not 3. US market holidays are
    not modelled (they can make a row look one day older, never fresher)."""
    if not as_of:
        return True
    try:
        as_of_date = date.fromisoformat(str(as_of)[:10])
    except ValueError:
        return True
    ref = today or datetime.now(timezone.utc).date()
    return _weekdays_between(as_of_date, ref) > max_age_days


class EtfFlowSource:
    """Fetch ETF 24h net flow from local Farside cache and/or HTTP JSON."""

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
        dir_path: str = "",
        max_age_days: int = 3,
    ) -> None:
        self._enabled = enabled
        self._provider = provider
        self._url = (url or "").strip()
        self._api_key = (api_key or "").strip()
        self._api_key_header = (api_key_header or "x-soso-api-key").strip()
        self._dir_path = (dir_path or "").strip()
        self._max_age_days = max(1, int(max_age_days))

    def _degraded(self, reason: str, *, etf_flow_24h_usd: float | None = None) -> dict:
        return {
            "status": "degraded",
            "etf_flow_24h_usd": etf_flow_24h_usd,
            "source": self.source_id,
            "reason": reason,
        }

    def _load_file(self, query: DataQuery) -> dict | None:
        """Load mapped asset JSON if present; None means fall through to HTTP."""
        if not self._dir_path:
            return None
        asset = symbol_to_etf_asset(query.symbol)
        if asset is None:
            return None
        path = Path(self._dir_path) / f"{asset}.json"
        if not path.is_file():
            return None
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except Exception as exc:  # noqa: BLE001
            return {**self._degraded("fetch_failed"), "errors": [str(exc)]}

        flow = parse_etf_flow_payload(payload)
        if flow is None:
            return self._degraded("parse_empty")

        as_of = payload.get("as_of") if isinstance(payload, dict) else None
        if _as_of_is_stale(as_of if isinstance(as_of, str) else None, self._max_age_days):
            return self._degraded("stale", etf_flow_24h_usd=flow)

        return {
            "status": "available",
            "etf_flow_24h_usd": flow,
            "source": self.source_id,
        }

    async def _fetch_http(self) -> dict:
        headers: dict[str, str] = {"accept": "application/json"}
        if self._api_key:
            headers[self._api_key_header] = self._api_key

        try:
            async with httpx.AsyncClient(verify=shared_ssl_context(), timeout=15.0) as client:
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

    async def fetch(self, query: DataQuery) -> dict:
        if not self._enabled or self._provider == "disabled":
            return self._degraded("disabled")

        use_file = self._provider in ("auto", "farside_file")
        use_http = self._provider in ("auto", "http")

        if use_file:
            file_result = self._load_file(query)
            if file_result is not None:
                return file_result
            if self._provider == "farside_file":
                return self._degraded("no_file")

        if use_http and self._url:
            return await self._fetch_http()

        return self._degraded("no_url")
