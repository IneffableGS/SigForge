"""Shared historical walk helpers for replay / PnL / walk-forward backtests."""

from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

from sigforge.layer1_data.models import OHLCVBar


class WalkWindow(NamedTuple):
    bar_index: int
    window: list[OHLCVBar]
    entry: float
    actual_return: float


def iter_walk_windows(
    bars: list[OHLCVBar],
    *,
    min_bars: int,
    horizon: int,
    step: int,
) -> Iterator[WalkWindow]:
    for i in range(min_bars, len(bars) - horizon, step):
        window = bars[: i + 1]
        entry = window[-1].close
        exit_price = bars[i + horizon].close
        if entry <= 0:
            continue
        yield WalkWindow(
            bar_index=i,
            window=window,
            entry=entry,
            actual_return=(exit_price - entry) / entry,
        )
