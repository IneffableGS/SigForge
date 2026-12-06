from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from sigforge.layer1_data.models import OHLCVBar


class AlignmentPointStatus(StrEnum):
    """Per-bar provenance status returned by strict time-series alignment."""

    OBSERVED = "OBSERVED"
    MISSING_BEFORE_START = "MISSING_BEFORE_START"
    MISSING_EMPTY_SERIES = "MISSING_EMPTY_SERIES"
    STALE = "STALE"


@dataclass(frozen=True)
class AlignedSeriesResult:
    """Explicit alignment output distinguishing missing/stale bars from observed 0.0."""

    values: list[float | None]
    statuses: list[str]
    observed_count: int
    missing_count: int
    stale_count: int
    has_missing: bool


def align_series_to_bars_strict(
    bars: list[OHLCVBar],
    series: list[tuple[int, float]],
    *,
    max_staleness_ms: int | None = None,
) -> AlignedSeriesResult:
    """Forward-fill series onto bars without silent zero-filling for missing or stale data."""
    if max_staleness_ms is not None and max_staleness_ms < 0:
        raise ValueError("max_staleness_ms must be >= 0")
    if not bars:
        return AlignedSeriesResult(
            values=[],
            statuses=[],
            observed_count=0,
            missing_count=0,
            stale_count=0,
            has_missing=False,
        )
    if not series:
        n = len(bars)
        return AlignedSeriesResult(
            values=[None] * n,
            statuses=[str(AlignmentPointStatus.MISSING_EMPTY_SERIES)] * n,
            observed_count=0,
            missing_count=n,
            stale_count=0,
            has_missing=True,
        )

    sorted_series = sorted(series, key=lambda item: item[0])
    values: list[float | None] = []
    statuses: list[str] = []
    observed_count = 0
    missing_count = 0
    stale_count = 0

    ptr = 0
    current_ts, current_val = sorted_series[0]
    for bar in bars:
        while ptr + 1 < len(sorted_series) and sorted_series[ptr + 1][0] <= bar.timestamp:
            ptr += 1
            current_ts, current_val = sorted_series[ptr]
        if bar.timestamp < sorted_series[0][0]:
            values.append(None)
            statuses.append(str(AlignmentPointStatus.MISSING_BEFORE_START))
            missing_count += 1
        elif max_staleness_ms is not None and (bar.timestamp - current_ts) > max_staleness_ms:
            values.append(None)
            statuses.append(str(AlignmentPointStatus.STALE))
            stale_count += 1
        else:
            values.append(current_val)
            statuses.append(str(AlignmentPointStatus.OBSERVED))
            observed_count += 1

    return AlignedSeriesResult(
        values=values,
        statuses=statuses,
        observed_count=observed_count,
        missing_count=missing_count,
        stale_count=stale_count,
        has_missing=(missing_count > 0 or stale_count > 0),
    )


def align_series_to_bars(
    bars: list[OHLCVBar],
    series: list[tuple[int, float]],
    *,
    fill_missing: float | None = 0.0,
) -> list[float | None]:
    """Forward-fill time series values onto OHLCV bar timestamps."""
    if not bars:
        return []
    strict = align_series_to_bars_strict(bars, series)
    if fill_missing is None:
        return strict.values
    return [fill_missing if val is None else val for val in strict.values]
