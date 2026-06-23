from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from sigforge.layer1_data.models import DataKind, DataQuery


@runtime_checkable
class DataProvider(Protocol):
    """OpenBB-style provider contract for L1 data sources."""

    provider_id: str
    data_kind: DataKind

    async def fetch(self, query: DataQuery) -> dict[str, Any]: ...


def standardize_macro(payload: dict[str, Any], *, provider_id: str) -> dict[str, Any]:
    """Normalize macro payloads to SigForge snapshot fields."""
    return {
        "provider": provider_id,
        "usd_strength_proxy": payload.get("usd_strength_proxy"),
        "treasury_10y_yield_pct": payload.get("treasury_10y_yield_pct"),
        "market_cap_change_24h_pct": payload.get("market_cap_change_24h_pct"),
        "raw": payload,
    }
