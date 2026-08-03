from __future__ import annotations

from typing import Any


def standardize_macro(payload: dict[str, Any], *, provider_id: str) -> dict[str, Any]:
    """Normalize macro payloads to SigForge snapshot fields."""
    return {
        "provider": provider_id,
        "usd_strength_proxy": payload.get("usd_strength_proxy"),
        "treasury_10y_yield_pct": payload.get("treasury_10y_yield_pct"),
        "market_cap_change_24h_pct": payload.get("market_cap_change_24h_pct"),
        "raw": payload,
    }
