"""Quality gate for the Monday universe, and the intraday-range leverage cap (owner 2026-11-30).

The council list is a hotspot scan. ``eligible`` keeps a contract only when completed daily bars show it is
liquid, calm, and not wick-dominated. These are measurable stand-ins for "mainstream, liquid, small range, hard
for one account to push". They do not observe a market maker's inventory. A bar that cannot be measured fails
the gate (fail closed).

``apply_intraday_leverage_cap`` lowers an already chosen leverage when the last completed daily range, or the
still-forming daily range, exceeds the trigger. No readable range also caps: an unknown amplitude is not treated
as a calm day.
"""
from __future__ import annotations

import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

_FLAT = 1e-12


@dataclass(frozen=True)
class DailyBar:
    day: str
    open: float
    high: float
    low: float
    close: float
    quote_volume: float
    complete: bool


@dataclass(frozen=True)
class UniverseQuality:
    min_quote_volume_usdt: float
    max_median_daily_range: float
    max_median_wick_ratio: float
    lookback_days: int = 14
    volume_days: int = 7
    min_history_days: int = 90


def parse_universe_quality(raw: Mapping[str, object] | None) -> UniverseQuality | None:
    if raw is None:
        return None
    if not isinstance(raw, Mapping):
        raise ValueError("universe_quality must be an object")
    spec = UniverseQuality(
        min_quote_volume_usdt=float(raw["min_quote_volume_usdt"]),
        max_median_daily_range=float(raw["max_median_daily_range"]),
        max_median_wick_ratio=float(raw["max_median_wick_ratio"]),
        lookback_days=int(raw.get("lookback_days", 14)),
        volume_days=int(raw.get("volume_days", 7)),
        min_history_days=int(raw.get("min_history_days", 90)),
    )
    if spec.min_quote_volume_usdt <= 0 or not 0 < spec.max_median_daily_range < 1:
        raise ValueError("universe_quality volume and range thresholds")
    if not 0 < spec.max_median_wick_ratio <= 1:
        raise ValueError("universe_quality wick ratio")
    if spec.lookback_days < 5 or spec.volume_days < 1 or spec.min_history_days < spec.lookback_days:
        raise ValueError("universe_quality windows")
    return spec


def bar_range(bar: DailyBar) -> float | None:
    """(high − low) / close. ``None`` when the bar is not a price."""
    if bar.close <= 0 or bar.high < bar.low:
        return None
    return (bar.high - bar.low) / bar.close


def wick_ratio(bar: DailyBar) -> float:
    """Share of the daily range that is wick rather than body. A flat bar is 0."""
    span = bar.high - bar.low
    if span <= _FLAT:
        return 0.0
    body = abs(bar.close - bar.open)
    return max(0.0, (span - body) / span)


def eligible(bars: Sequence[DailyBar], spec: UniverseQuality) -> tuple[bool, str]:
    """``(True, "")`` when the contract passes; otherwise ``(False, reason)``."""
    done = [b for b in bars if b.complete]
    if len(done) < spec.min_history_days:
        return False, f"history {len(done)}d < {spec.min_history_days}d"
    window = done[-spec.lookback_days :]
    ranges = [bar_range(b) for b in window]
    if any(r is None for r in ranges):
        return False, "daily range unreadable"
    med_range = statistics.median(r for r in ranges if r is not None)
    if med_range > spec.max_median_daily_range:
        return False, f"median daily range {med_range:.1%} > {spec.max_median_daily_range:.0%}"
    med_wick = statistics.median(wick_ratio(b) for b in window)
    if med_wick > spec.max_median_wick_ratio:
        return False, f"median wick {med_wick:.0%} > {spec.max_median_wick_ratio:.0%}"
    vols = [b.quote_volume for b in done[-spec.volume_days :]]
    med_vol = statistics.median(vols) if vols else 0.0
    if med_vol < spec.min_quote_volume_usdt:
        return False, f"median quote volume {med_vol:.0f} < {spec.min_quote_volume_usdt:.0f} USDT"
    return True, ""


def intraday_ranges(bars: Sequence[DailyBar]) -> list[float]:
    """Range of the last completed day and of the forming day, when each exists and is readable."""
    done = [b for b in bars if b.complete]
    forming = [b for b in bars if not b.complete]
    out: list[float] = []
    for group in (done[-1:], forming[-1:]):
        for bar in group:
            rng = bar_range(bar)
            if rng is not None:
                out.append(rng)
    return out


def apply_intraday_leverage_cap(chosen: int, ranges: Sequence[float], *, trigger: float, cap: int) -> tuple[int, str | None]:
    """``(leverage, binding)``. ``binding`` is set when the cap lowered the choice or the range was unknown."""
    if cap < 1:
        raise ValueError("leverage cap")
    if not ranges:
        return min(chosen, cap), "RANGE_UNKNOWN_CAP"
    if max(ranges) > trigger:
        return min(chosen, cap), "INTRADAY_RANGE_CAP"
    return chosen, None
