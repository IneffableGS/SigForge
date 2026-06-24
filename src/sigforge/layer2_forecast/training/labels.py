from __future__ import annotations

from sigforge.layer1_data.models import OHLCVBar


def forward_return(bars: list[OHLCVBar], index: int, horizon: int) -> float:
    entry = bars[index].close
    exit_price = bars[index + horizon].close
    if entry <= 0:
        return 0.0
    return (exit_price - entry) / entry


def direction_label(
    forward_ret: float,
    *,
    threshold: float = 0.001,
) -> int:
    return 1 if forward_ret > threshold else 0
