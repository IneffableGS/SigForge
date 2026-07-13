"""Santiment on-chain cache reader (disk only; no SanAPI in hot path)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from sigforge.layer1_data.models import DataKind, DataQuery
from sigforge.layer1_data.sources.onchain.schema import base_asset

SLUG_BY_BASE: dict[str, str] = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
}

METRIC_INFLOW = "exchange_inflow"
METRIC_OUTFLOW = "exchange_outflow"
METRIC_WHALE = "whale_transaction_volume_100k_usd_to_inf"


def symbol_to_santiment_slug(symbol: str) -> str | None:
    """Map trading symbol to Santiment slug; None if unsupported (e.g. HYPE)."""
    return SLUG_BY_BASE.get(base_asset(symbol))


def _load_metric(cache_dir: Path, slug: str, metric: str) -> dict[str, Any] | None:
    path = cache_dir / slug / f"{metric}.json"
    if not path.is_file():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError, TypeError, ValueError):
        return None
    return payload if isinstance(payload, dict) else None


def _metric_value(payload: dict[str, Any] | None) -> float | None:
    if not payload:
        return None
    val = payload.get("value")
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _metric_lag(payload: dict[str, Any] | None) -> int | None:
    if not payload:
        return None
    lag = payload.get("lag_days")
    if lag is None:
        return None
    try:
        return int(lag)
    except (TypeError, ValueError):
        return None


class SantimentOnChainSource:
    """Read Santiment exchange/whale metrics from local cache into ONCHAIN fields."""

    source_id = "santiment_onchain"
    data_kind = DataKind.ONCHAIN

    def __init__(
        self,
        cache_dir: Path | str = "",
        *,
        max_lag_days_for_primary: int = 0,
    ) -> None:
        self._cache_dir = Path(cache_dir) if cache_dir else Path()
        self._max_lag_days_for_primary = int(max_lag_days_for_primary)

    async def fetch(self, query: DataQuery) -> dict:
        slug = symbol_to_santiment_slug(query.symbol)
        if slug is None:
            return {"status": "skipped", "reason": "unsupported_asset", "source": self.source_id}

        inflow_payload = _load_metric(self._cache_dir, slug, METRIC_INFLOW)
        outflow_payload = _load_metric(self._cache_dir, slug, METRIC_OUTFLOW)
        whale_payload = _load_metric(self._cache_dir, slug, METRIC_WHALE)

        inflow = _metric_value(inflow_payload)
        outflow = _metric_value(outflow_payload)
        whale = _metric_value(whale_payload)

        if inflow is None and outflow is None and whale is None:
            return {"status": "fetch_failed", "reason": "missing_cache", "source": self.source_id}

        lags = [
            lag
            for lag in (
                _metric_lag(inflow_payload),
                _metric_lag(outflow_payload),
                _metric_lag(whale_payload),
            )
            if lag is not None
        ]
        lag_days = max(lags) if lags else 0

        out: dict[str, Any] = {
            "source": self.source_id,
            "lag_days": lag_days,
            "max_lag_days_for_primary": self._max_lag_days_for_primary,
            "santiment_slug": slug,
        }
        if inflow is not None:
            out["santiment_exchange_inflow"] = inflow
        if outflow is not None:
            out["santiment_exchange_outflow"] = outflow
        if whale is not None:
            out["santiment_whale_volume_usd"] = whale

        if (
            inflow is not None
            and outflow is not None
            and lag_days <= self._max_lag_days_for_primary
        ):
            out["exchange_netflow_proxy"] = inflow - outflow
            out["status"] = "available"
        else:
            out["status"] = "degraded" if lag_days > self._max_lag_days_for_primary else "available"

        return out
