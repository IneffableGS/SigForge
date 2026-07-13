"""Santiment data freshness helpers: lag days and confidence discount."""

from __future__ import annotations

from datetime import date


def compute_lag_days(as_of: date, *, today: date | None = None) -> int:
    """Return calendar days between ``as_of`` and ``today`` (defaults to UTC today)."""
    ref = today if today is not None else date.today()
    return (ref - as_of).days


def lag_confidence_multiplier(lag_days: int, *, floor: float = 0.25) -> float:
    """Linear confidence discount: 1 at lag 0, floor at lag >= 60."""
    return max(floor, 1 - lag_days / 60)
