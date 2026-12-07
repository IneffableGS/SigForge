"""Funding interval and missingness semantics contracts (read-only diagnostics).

Distinguishes observed non-zero funding, genuine zero funding, missing funding
records, unknown intervals (<2 timestamps), and mixed settlement intervals
without modifying historical DB schemas or backtest anchor arithmetic.
"""

from __future__ import annotations

import bisect
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timezone
from enum import StrEnum
from typing import Any

MS_PER_HOUR = 3_600_000
MS_PER_DAY = 86_400_000


class FundingStatus(StrEnum):
    """Status of a symbol's funding records or inferred settlement cadence."""

    OBSERVED = "OBSERVED"
    ZERO_RATE = "ZERO_RATE"
    MISSING = "MISSING"
    UNKNOWN_INTERVAL = "UNKNOWN_INTERVAL"
    MIXED_INTERVAL = "MIXED_INTERVAL"


class FundingCoverageStatus(StrEnum):
    """Aggregate coverage status across all active position slots in a book."""

    COMPLETE = "COMPLETE"
    PARTIAL_MISSING = "PARTIAL_MISSING"
    NO_FUNDING_DATA = "NO_FUNDING_DATA"
    NO_POSITIONS = "NO_POSITIONS"


def infer_funding_interval_hours(
    timestamps_ms: Sequence[int],
    *,
    tolerance_ratio: float = 0.01,
) -> tuple[float | None, FundingStatus]:
    """Infer settlement interval hours from sorted adjacent timestamp deltas."""
    ordered = sorted(int(ts) for ts in timestamps_ms)
    deltas = [b - a for a, b in zip(ordered, ordered[1:]) if b > a]
    if not deltas:
        return None, FundingStatus.UNKNOWN_INTERVAL
    hours = [d / MS_PER_HOUR for d in deltas]
    med = statistics.median(hours)
    if med <= 0:
        return None, FundingStatus.UNKNOWN_INTERVAL
    consistent = all(abs(h - med) / med <= tolerance_ratio for h in hours)
    return round(med, 6), (FundingStatus.OBSERVED if consistent else FundingStatus.MIXED_INTERVAL)


@dataclass(frozen=True)
class FundingWindowSummary:
    """Explicit summary of funding settlements inside a ``[lo_ms, hi_ms)`` window."""

    total_rate: float | None
    settlement_count: int
    status: FundingStatus
    inferred_interval_hours: float | None
    interval_status: FundingStatus
    missing_data_fallback_zero: bool
    funding_interval_source: str = "inferred"

    def to_dict(self) -> dict[str, Any]:
        return {
            "total_rate": self.total_rate,
            "settlement_count": self.settlement_count,
            "status": str(self.status),
            "inferred_interval_hours": self.inferred_interval_hours,
            "interval_status": str(self.interval_status),
            "funding_interval_source": self.funding_interval_source,
            "missing_data_fallback_zero": self.missing_data_fallback_zero,
        }


def summarize_funding_window(
    settlements: Sequence[tuple[int, float]],
    lo_ms: int,
    hi_ms: int,
) -> FundingWindowSummary:
    """Summarize funding observations for ``[lo_ms, hi_ms)`` without silent 0 imputation."""
    if not settlements:
        return FundingWindowSummary(
            total_rate=None,
            settlement_count=0,
            status=FundingStatus.MISSING,
            inferred_interval_hours=None,
            interval_status=FundingStatus.UNKNOWN_INTERVAL,
            missing_data_fallback_zero=True,
        )

    ordered = sorted((int(ts), float(rate)) for ts, rate in settlements)
    times = [ts for ts, _ in ordered]
    i = bisect.bisect_left(times, int(lo_ms))
    j = bisect.bisect_left(times, int(hi_ms))
    window_rows = ordered[i:j]

    if not window_rows:
        return FundingWindowSummary(
            total_rate=None,
            settlement_count=0,
            status=FundingStatus.MISSING,
            inferred_interval_hours=None,
            interval_status=FundingStatus.UNKNOWN_INTERVAL,
            missing_data_fallback_zero=True,
        )

    total = sum(rate for _, rate in window_rows)
    status = FundingStatus.ZERO_RATE if total == 0.0 else FundingStatus.OBSERVED
    interval_hours, interval_status = infer_funding_interval_hours([ts for ts, _ in window_rows])
    return FundingWindowSummary(
        total_rate=total,
        settlement_count=len(window_rows),
        status=status,
        inferred_interval_hours=interval_hours,
        interval_status=interval_status,
        missing_data_fallback_zero=False,
    )


def summarize_book_funding_coverage(
    periods: Sequence[Mapping[str, Any]],
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]],
    *,
    window_days: int = 7,
) -> dict[str, Any]:
    """Audit funding record completeness & observed cadences for weekly/rebalance periods."""
    total_weight_slots = 0
    observed_slots = 0
    zero_rate_slots = 0
    missing_slots = 0
    unknown_interval_slots = 0
    mixed_interval_slots = 0
    observed_intervals: set[float] = set()
    missing_symbols: set[str] = set()

    for period in periods:
        day_raw = period.get("day")
        if day_raw is None:
            continue
        day = day_raw if isinstance(day_raw, date) else date.fromisoformat(str(day_raw))
        lo_ms = int(datetime(day.year, day.month, day.day, tzinfo=timezone.utc).timestamp() * 1000)
        hi_ms = lo_ms + window_days * MS_PER_DAY
        weights = period.get("weights") or {}
        if not isinstance(weights, Mapping):
            continue
        for sym, wt in weights.items():
            if abs(float(wt)) <= 0.0:
                continue
            total_weight_slots += 1
            sym_key = str(sym)
            summary = summarize_funding_window(funding_by_symbol.get(sym_key, ()), lo_ms, hi_ms)
            if summary.status is FundingStatus.MISSING:
                missing_slots += 1
                missing_symbols.add(sym_key)
            elif summary.status is FundingStatus.ZERO_RATE:
                zero_rate_slots += 1
            else:
                observed_slots += 1

            if summary.interval_status is FundingStatus.UNKNOWN_INTERVAL:
                unknown_interval_slots += 1
            elif summary.interval_status is FundingStatus.MIXED_INTERVAL:
                mixed_interval_slots += 1

            if summary.inferred_interval_hours is not None:
                observed_intervals.add(summary.inferred_interval_hours)

    if total_weight_slots == 0:
        status = FundingCoverageStatus.NO_POSITIONS
        coverage_ratio: float | None = None
    elif missing_slots == 0:
        status = FundingCoverageStatus.COMPLETE
        coverage_ratio = 1.0
    elif missing_slots == total_weight_slots:
        status = FundingCoverageStatus.NO_FUNDING_DATA
        coverage_ratio = 0.0
    else:
        status = FundingCoverageStatus.PARTIAL_MISSING
        coverage_ratio = round((observed_slots + zero_rate_slots) / total_weight_slots, 6)

    return {
        "status": str(status),
        "total_weight_slots": total_weight_slots,
        "observed_slots": observed_slots,
        "zero_rate_slots": zero_rate_slots,
        "missing_slots": missing_slots,
        "unknown_interval_slots": unknown_interval_slots,
        "mixed_interval_slots": mixed_interval_slots,
        "observed_intervals_hours": sorted(observed_intervals),
        "funding_interval_source": "inferred",
        "coverage_ratio": coverage_ratio,
        "has_silent_zero_fallback": missing_slots > 0,
        "missing_symbols_sample": sorted(missing_symbols)[:10],
        "diagnostic_only": True,
        "schema_mutation": False,
    }


__all__ = [
    "FundingCoverageStatus",
    "FundingStatus",
    "FundingWindowSummary",
    "infer_funding_interval_hours",
    "summarize_book_funding_coverage",
    "summarize_funding_window",
]
