"""Cross-horizon IC decay and factor value percentiles.

Display evidence only. Nothing here feeds a claim, qualification, certification,
promotion or gate decision (guarded by tests/test_ic_profile_non_authoritative.py).
The two constants below are local evidence-sufficiency limits, not governance
thresholds. Insufficient data yields ``None`` plus a ``reason``, never a zero.
"""

from __future__ import annotations

import math
import re

from sigforge.layer2_factor.schema import HorizonDecay

MIN_PERCENTILE_SAMPLES = 20
MIN_DECAY_HORIZONS = 3

_HORIZON_RE = re.compile(r"^(\d+)([mhd])$")
_UNIT_HOURS = {"m": 1.0 / 60.0, "h": 1.0, "d": 24.0}


def horizon_hours(h: str) -> float:
    m = _HORIZON_RE.match(h)
    if not m:
        raise ValueError(f"invalid horizon: {h!r}")
    return int(m.group(1)) * _UNIT_HOURS[m.group(2)]


def horizon_half_life(ic_by_horizon: dict[str, float]) -> HorizonDecay:
    usable: list[tuple[float, float]] = []
    kept: dict[str, float] = {}
    for h, ic in ic_by_horizon.items():
        try:
            t = horizon_hours(h)
        except ValueError:
            continue
        if ic is None or not math.isfinite(ic) or ic == 0.0:
            continue
        usable.append((t, ic))
        kept[h] = ic
    if len(usable) < MIN_DECAY_HORIZONS:
        return HorizonDecay(
            half_life_hours=None,
            points=len(usable),
            ic_by_horizon=kept,
            reason="INSUFFICIENT_HORIZONS",
        )
    if len({ic > 0 for _t, ic in usable}) > 1:
        return HorizonDecay(
            half_life_hours=None,
            points=len(usable),
            ic_by_horizon=kept,
            reason="SIGN_FLIP",
        )
    ts = [t for t, _ in usable]
    ys = [math.log(abs(ic)) for _, ic in usable]
    n = len(ts)
    mt = sum(ts) / n
    my = sum(ys) / n
    var = sum((t - mt) ** 2 for t in ts)
    if var == 0.0:
        return HorizonDecay(
            half_life_hours=None,
            points=n,
            ic_by_horizon=kept,
            reason="INSUFFICIENT_HORIZONS",
        )
    slope = sum((t - mt) * (y - my) for t, y in zip(ts, ys)) / var
    lam = -slope
    half = -1.0 if lam <= 0 else math.log(2) / lam
    return HorizonDecay(half_life_hours=half, points=n, ic_by_horizon=kept)


def value_percentiles(values: list[float]) -> dict[str, float] | None:
    vals = sorted(float(v) for v in values if v is not None and math.isfinite(v))
    if len(vals) < MIN_PERCENTILE_SAMPLES:
        return None

    def pct(q: float) -> float:
        pos = (len(vals) - 1) * q
        lo = int(math.floor(pos))
        hi = min(lo + 1, len(vals) - 1)
        return vals[lo] + (vals[hi] - vals[lo]) * (pos - lo)

    return {
        "p5": pct(0.05),
        "p25": pct(0.25),
        "p50": pct(0.50),
        "p75": pct(0.75),
        "p95": pct(0.95),
        "min": vals[0],
        "max": vals[-1],
    }
