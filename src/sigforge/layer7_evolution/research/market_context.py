"""Observable, independent market dimensions. No learned regime or trading switch."""
from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass

import numpy as np

from sigforge.indicators.series import MINUTE_MS
from sigforge.indicators.volatility_trend import atr

from .gianluca_wave_expectancy.regime import (
    BayesianChangePointDetector, classify_volatility_bucket, compute_causal_atr_percentile,
)
from .market_snapshot import ClosedBars, UniverseSnapshot


@dataclass(frozen=True)
class Context:
    as_of_ms: int
    last_close_ms: int
    source_sha256: str
    contiguous_bars: int
    atr14: float | None
    percentile: float | None
    volatility: str
    signed_er: float | None
    run_age: int | None
    recent_probability: float | None
    k: int
    status: str
    version: str = "atr14-p200-er24-bocpd/1"


def market_context(source: ClosedBars, *, as_of_ms: int, k: int = 3) -> Context:
    """Closed hourly bars only. Reset at every gap and never smooth backwards.

    NIG prior (mu, kappa, alpha, beta) = (0, 1, 2, 1e-4), constant hazard
    1/100 on log returns. Discard run lengths >240 and renormalize at each step.
    """
    b = source.bars
    h = 60 * MINUTE_MS
    if (type(as_of_ms) is not int or type(k) is not int or not 0 <= k <= 240
            or b.timeframe_minutes != 60 or source.available_at_ms.shape != b.ts.shape):
        raise ValueError("INVALID_CONTEXT_CLOCK")
    end = as_of_ms // h * h
    if (not len(b) or b.ts[-1] != end - h or np.any(source.available_at_ms > as_of_ms)
            or np.any(source.available_at_ms < b.ts + h) or np.any(np.diff(b.ts) <= 0)):
        raise ValueError("STALE_OR_INVISIBLE_CLOCK")
    gaps = np.flatnonzero(np.diff(b.ts) != h)
    start = int(gaps[-1]) + 1 if gaps.size else 0
    close = b.close[start:]
    if not np.isfinite(close).all() or np.any(close <= 0):
        raise ValueError("INVALID_MARKET_PRICE")
    a = atr(b.high[start:], b.low[start:], close, 14)
    latest = float(a[-1]) if len(a) and np.isfinite(a[-1]) and a[-1] > 0 else None
    pct = float(compute_causal_atr_percentile(a[-200:], 200)[-1])
    detector = BayesianChangePointDetector(hazard_lambda=100, max_run_length=240,
                                           prior_mu=0, prior_kappa=1, prior_alpha=2, prior_beta=1e-4)
    age = recent = None
    for value in np.diff(np.log(close)):
        age, prob_zero = detector.step(float(value))
        if prob_zero >= 1.0:
            age = recent = None
        else:
            recent = detector.run_probability_at_most(k)
    path = np.abs(np.diff(close[-25:])).sum()
    er = float((close[-1] - close[-25]) / path) if len(close) >= 25 and path > 0 else None
    known = math.isfinite(pct) and latest is not None
    return Context(as_of_ms, end, source.fingerprint, len(close), latest, pct if known else None,
                   classify_volatility_bucket(pct if known else math.nan).name, er, age, recent, k,
                   "DIAGNOSTICS_ONLY" if known and er is not None and recent is not None else "INSUFFICIENT")


def market_breadth(universe: UniverseSnapshot) -> dict:
    """Common state, never added to the cross-sectional score."""
    h = 60 * MINUTE_MS
    valid = [b for b in universe.eligible.values() if len(b) >= 25
             and b.ts[-1] + h == universe.as_of_ms // h * h and b.ts[-1] - b.ts[-25] == 24*h]
    return {
        "as_of_ms": universe.as_of_ms, "source": universe.fingerprint, "n": len(valid),
        "positive_24h": sum(bool(b.close[-1] > b.close[-25]) for b in valid) / len(valid) if valid else None,
        "liquidity_quote_24h": dict(universe.quote_24h),
    }


@dataclass(frozen=True)
class Observation:
    symbol: str
    quote: str
    field: str
    event_ms: int
    available_ms: int
    value: float
    version: str
    settlement_ms: int | None = None


def derivatives_at(
    rows: Sequence[Observation], *, symbol: str, quote: str, as_of_ms: int,
    max_age_ms: int, multiplier: float,
) -> dict:
    """Fixed close/close basis, signed rates, OI contracts and mark-based OI notional.

    Funding estimates only exist before the specified settlement. A realized
    rate never substitutes for the estimate. No order flow is inferred from OI.
    """
    if (type(as_of_ms) is not int or type(max_age_ms) is not int or max_age_ms < 0
            or not symbol.strip() or not quote.strip() or not math.isfinite(multiplier) or multiplier <= 0):
        raise ValueError("INVALID_DERIVATIVE_CONTRACT")
    fields = {"PERP_CLOSE", "SPOT_CLOSE", "MARK", "OI_CONTRACTS", "ESTIMATED_RATE", "SETTLED_RATE"}
    latest = {}
    for obs in rows:
        if (obs.symbol != symbol or obs.quote != quote or obs.field not in fields
                or obs.available_ms > as_of_ms or obs.event_ms < as_of_ms - max_age_ms):
            continue
        if (type(obs.event_ms) is not int or type(obs.available_ms) is not int
                or not 0 <= obs.event_ms <= obs.available_ms or not obs.version.strip()
                or not math.isfinite(obs.value)):
            raise ValueError("INVALID_OBSERVATION")
        if obs.field == "ESTIMATED_RATE":
            if type(obs.settlement_ms) is not int or obs.settlement_ms <= obs.event_ms:
                raise ValueError("UNKNOWN_ESTIMATE_TARGET")
            if obs.settlement_ms <= as_of_ms:
                continue
        elif obs.field == "SETTLED_RATE":
            if obs.settlement_ms != obs.event_ms:
                raise ValueError("UNSETTLED_REALIZED_RATE")
        elif obs.value < 0 or (obs.field != "OI_CONTRACTS" and obs.value == 0):
            raise ValueError("INVALID_OBSERVATION_VALUE")
        bucket = latest.setdefault(obs.field, {})
        stamp = obs.event_ms, obs.available_ms
        if stamp in bucket:
            raise ValueError("AMBIGUOUS_OBSERVATION")
        bucket[stamp] = obs
    selected = {field: table[max(table)] for field, table in latest.items()}
    p, spot, mark, oi, est, rate = (selected.get(name) for name in (
        "PERP_CLOSE", "SPOT_CLOSE", "MARK", "OI_CONTRACTS", "ESTIMATED_RATE", "SETTLED_RATE"))
    features = {
        "basis": (p.value - spot.value) / spot.value if p and spot and p.event_ms == spot.event_ms else None,
        "oi_contracts": oi.value if oi else None,
        "oi_notional": oi.value * multiplier * mark.value if oi and mark and oi.event_ms == mark.event_ms else None,
        "estimated_rate": est.value if est else None, "settled_rate": rate.value if rate else None,
        "cvd": None, "book_depth": None,
    }
    if any(v is not None and not math.isfinite(v) for v in features.values()):
        raise ValueError("NON_FINITE_DERIVATIVE_FEATURE")
    return {"as_of_ms": as_of_ms, "observations": selected, "features": features,
            "blocked": tuple(name for name, value in features.items() if value is None)}
