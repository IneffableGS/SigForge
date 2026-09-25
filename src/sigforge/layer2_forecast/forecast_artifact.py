"""Canonical ForecastArtifact (RCS-14b, D1' approved).

A ForecastArtifact is a MODEL-AGNOSTIC forecast output object.

FORBIDDEN (must never appear on this object): position, side, order,
venue routing, capital, risk limits, trade intent, promotion semantics.
Forecast -> Decision -> Evidence -> Qualification -> Candidate ->
Certification -> Authority.  Anything else is a governance violation.

PT chain (frozen, RCS-14b §13):
    T_exchange <= T_available <= T_forecast_created <= T_entry
Input rows with availability > as_of are LOOK-AHEAD and fail closed.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

FORBIDDEN_FIELDS = frozenset(
    {
        "position",
        "position_size",
        "order",
        "order_type",
        "side_for_execution",
        "entry_price_for_order",
        "stop_loss",
        "take_profit",
        "leverage",
        "capital_allocation",
        "venue_routing",
        "trade_intent",
        "promotion_to_candidate",
        "promotion_to_production",
    }
)


def canonical(payload: Any) -> str:
    """RUAC-style canonical serialization (sorted keys, tight separators)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def input_fingerprint(
    *,
    symbol: str,
    venue: str,
    as_of: str,
    availability_boundary: str,
    frequency: str,
    input_window_start: str,
    input_window_end: str,
    rows: list[list[float]],
) -> str:
    """Fingerprint the forecast input window.

    rows = [[exchange_timestamp_ms, value], ...] sorted ascending.
    Binds symbol/venue/as_of/availability/frequency/window and every row;
    any change to a row, to as_of or to the availability boundary changes
    the fingerprint.
    """
    payload = {
        "kind": "forecast_input",
        "symbol": symbol,
        "venue": venue,
        "as_of": as_of,
        "availability_boundary": availability_boundary,
        "frequency": frequency,
        "input_window": {"start": input_window_start, "end": input_window_end},
        "rows": rows,
    }
    return sha256_text(canonical(payload))


def validate_no_trading_semantics(fields: dict[str, Any]) -> None:
    """Fail closed if a forecast artifact carries trading semantics."""
    bad = sorted(FORBIDDEN_FIELDS & set(fields))
    if bad:
        raise ValueError(f"FORECAST_ARTIFACT_TRADING_SEMANTICS_FORBIDDEN:{bad}")


def forecast_fingerprint(artifact: dict[str, Any]) -> str:
    """Self-excluding fingerprint over the full canonical ForecastArtifact."""
    if "forecast_fingerprint" in artifact:
        raise ValueError("forecast_fingerprint must be computed self-excluding")
    validate_no_trading_semantics(artifact)
    return sha256_text(canonical(artifact))
