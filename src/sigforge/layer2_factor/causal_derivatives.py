"""Features formed from versioned market observations visible at a decision."""
from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class DerivativePoint:
    instrument_id: str
    event_ms: int
    available_ms: int
    version: str
    value: float
    kind: str

    def __post_init__(self) -> None:
        if (self.kind not in ("SETTLED_FUNDING", "PERPETUAL_PRICE", "SPOT_PRICE")
                or not self.instrument_id or not self.version
                or type(self.event_ms) is not int or type(self.available_ms) is not int
                or not 0 <= self.event_ms <= self.available_ms
                or isinstance(self.value, bool) or not math.isfinite(self.value)):
            raise ValueError("INVALID_DERIVATIVE_POINT")


def visible_points(
    points: Iterable[DerivativePoint], *, instrument_id: str, decision_ms: int,
) -> dict[int, DerivativePoint]:
    """Latest visible revision per event clock. Tied conflicting revisions fail closed."""
    if type(decision_ms) is not int or decision_ms < 0 or not instrument_id:
        raise ValueError("INVALID_DERIVATIVE_CLOCK")
    visible = {}
    versions = {}
    for point in points:
        if point.instrument_id != instrument_id:
            raise ValueError("DERIVATIVE_INSTRUMENT_MISMATCH")
        if point.available_ms > decision_ms:
            continue
        key = (point.event_ms, point.available_ms)
        if versions.setdefault(key, point) != point:
            raise ValueError("AMBIGUOUS_DERIVATIVE_REVISION")
        prev = visible.get(point.event_ms)
        if prev is None or point.available_ms > prev.available_ms:
            visible[point.event_ms] = point
    return visible


def _recent(points, instrument_id, decision_ms, max_age_ms, kind):
    if type(max_age_ms) is not int or max_age_ms < 0:
        raise ValueError("INVALID_DERIVATIVE_FRESHNESS")
    visible = visible_points(points, instrument_id=instrument_id, decision_ms=decision_ms)
    if any(point.kind != kind for point in visible.values()):
        raise ValueError("DERIVATIVE_SERIES_KIND_MISMATCH")
    return {t: point for t, point in visible.items() if decision_ms - t <= max_age_ms}


def settled_funding(
    events: Iterable[DerivativePoint], *, perpetual_id: str, decision_ms: int, max_age_ms: int,
) -> DerivativePoint | None:
    """Consume settled observations exclusively. Estimates require a separate series."""
    points = _recent(events, perpetual_id, decision_ms, max_age_ms, "SETTLED_FUNDING")
    return points[max(points)] if points else None


def perpetual_basis(
    perpetual: Iterable[DerivativePoint], spot: Iterable[DerivativePoint], *,
    perpetual_id: str, spot_id: str, decision_ms: int, max_age_ms: int,
) -> tuple[float, DerivativePoint, DerivativePoint] | None:
    """Same-event prices for an upstream-verified base, quote and price convention."""
    if perpetual_id == spot_id:
        raise ValueError("BASIS_REQUIRES_DISTINCT_INSTRUMENTS")
    p = _recent(perpetual, perpetual_id, decision_ms, max_age_ms, "PERPETUAL_PRICE")
    s = _recent(spot, spot_id, decision_ms, max_age_ms, "SPOT_PRICE")
    clocks = p.keys() & s.keys()
    if not clocks:
        return None
    t = max(clocks)
    if p[t].value <= 0 or s[t].value <= 0:
        raise ValueError("INVALID_BASIS_PRICE")
    basis = (p[t].value - s[t].value) / s[t].value
    if not math.isfinite(basis):
        raise ValueError("INVALID_BASIS")
    return basis, p[t], s[t]


def minute_cvd(ts, base_volume, taker_buy_base_volume):
    """Signed base-volume delta and CVD at minute closes, starting from zero.

    This proxy has no ordering inside a minute. The caller supplies closed,
    visible minutes from a single contract and must reset on source gaps.
    """
    import numpy as np

    from sigforge.indicators.series import MINUTE_MS

    ts, base, buy = np.asarray(ts), np.asarray(base_volume), np.asarray(taker_buy_base_volume)
    if (ts.ndim != 1 or not ts.size or ts.dtype.kind not in "iu" or base.shape != ts.shape or buy.shape != ts.shape
            or np.any(ts % MINUTE_MS) or np.any(np.diff(ts) != MINUTE_MS) or base.dtype.kind not in "fiu"
            or buy.dtype.kind not in "fiu" or not np.all(np.isfinite(base)) or not np.all(np.isfinite(buy))
            or np.any(buy < 0) or np.any(buy > base)):
        raise ValueError("INVALID_OR_GAPPED_MINUTE_CVD_INPUT")
    delta = buy.astype(np.float64) - (base.astype(np.float64) - buy.astype(np.float64))
    cumulative = np.cumsum(delta)
    if not np.all(np.isfinite(cumulative)):
        raise ValueError("NONFINITE_MINUTE_CVD")
    return delta, cumulative
