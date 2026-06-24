from __future__ import annotations

from sigforge.layer1_data.models import OHLCVBar


def align_series_to_bars(
    bars: list[OHLCVBar],
    series: list[tuple[int, float]],
) -> list[float]:
    """Forward-fill time series values onto OHLCV bar timestamps."""
    if not bars:
        return []
    if not series:
        return [0.0] * len(bars)

    sorted_series = sorted(series, key=lambda item: item[0])
    aligned: list[float] = []
    ptr = 0
    current = sorted_series[0][1]
    for bar in bars:
        while ptr + 1 < len(sorted_series) and sorted_series[ptr + 1][0] <= bar.timestamp:
            ptr += 1
            current = sorted_series[ptr][1]
        if bar.timestamp < sorted_series[0][0]:
            aligned.append(0.0)
        else:
            aligned.append(current)
    return aligned
