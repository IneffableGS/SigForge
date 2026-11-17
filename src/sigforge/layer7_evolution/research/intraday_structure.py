"""Bars, indicators and swing points for a study on bars shorter than a day (owner 2026-11-13, CHG-2026-11-076).
Research only; used by the one-time divergence reversal test and locked by its declared spec.

Everything here is point-in-time by construction: a value at bar ``i`` reads bars ``i`` and earlier, except a
swing point, which by definition needs the ``k`` bars after it and is therefore *usable* only from the close of
bar ``i + k`` (``confirmed_at``). Cutting the future off never changes a value of the past.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view

MINUTE_MS = 60_000
DAY_MS = 86_400_000


@dataclass(frozen=True)
class Bars:
    """Bars in time order; ``ts`` is each bar's open time in ms, ``minutes`` its length."""

    ts: np.ndarray
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray
    minutes: int = 1

    def __len__(self) -> int:
        return len(self.ts)

    @property
    def close_ts(self) -> np.ndarray:
        """When each bar is complete."""
        return self.ts + self.minutes * MINUTE_MS


def mirror(bars: Bars) -> Bars:
    """The same bars with prices negated, so that a low becomes a high: a long setup is the short setup of the
    mirrored bars, found and simulated by the same code."""
    return Bars(bars.ts, -bars.open, -bars.low, -bars.high, -bars.close, bars.volume, bars.minutes)


def resample(bars: Bars, minutes: int) -> Bars:
    """Bars of ``minutes`` minutes aligned to the epoch (so 1440 is the UTC day), built from shorter bars. A
    bucket holds whatever shorter bars exist in it; its last bucket may still be incomplete (see ``close_ts``)."""
    if len(bars) == 0:
        empty = np.array([])
        return Bars(np.array([], dtype=np.int64), empty, empty, empty, empty, empty, minutes)
    bucket = bars.ts // (minutes * MINUTE_MS)
    starts = np.flatnonzero(np.r_[True, bucket[1:] != bucket[:-1]])
    ends = np.r_[starts[1:], len(bucket)]
    return Bars(bucket[starts] * minutes * MINUTE_MS, bars.open[starts], np.maximum.reduceat(bars.high, starts),
                np.minimum.reduceat(bars.low, starts), bars.close[ends - 1], np.add.reduceat(bars.volume, starts),
                minutes)


def ema(x: np.ndarray, span: int) -> np.ndarray:
    """Exponential moving average with ``alpha = 2 / (span + 1)``, started at the first value."""
    out = np.empty(len(x))
    if len(x) == 0:
        return out
    alpha = 2.0 / (span + 1.0)
    value = float(x[0])
    for i, v in enumerate(x):
        value += alpha * (float(v) - value)
        out[i] = value
    return out


def macd_line(close: np.ndarray, fast: int = 12, slow: int = 26) -> np.ndarray:
    """The MACD line: fast EMA minus slow EMA of the closes."""
    return ema(close, fast) - ema(close, slow)


def _wilder(x: np.ndarray, period: int, first: int) -> np.ndarray:
    """Wilder's smoothing of ``x[first:]``: the mean of the first ``period`` values, then
    ``(previous * (period - 1) + value) / period``; missing before it has ``period`` values."""
    out = np.full(len(x), np.nan)
    start = first + period - 1
    if start >= len(x):
        return out
    value = float(np.mean(x[first:start + 1]))
    out[start] = value
    for i in range(start + 1, len(x)):
        value = (value * (period - 1) + float(x[i])) / period
        out[i] = value
    return out


def rsi(close: np.ndarray, period: int = 14) -> np.ndarray:
    """Wilder's RSI; missing for the first ``period`` bars."""
    change = np.diff(close, prepend=close[:1]) if len(close) else np.array([])
    gain, loss = _wilder(np.maximum(change, 0.0), period, 1), _wilder(np.maximum(-change, 0.0), period, 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 100.0 - 100.0 / (1.0 + gain / loss)
    return np.where(loss == 0, np.where(gain > 0, 100.0, 50.0), out)  # loss is NaN where missing: stays NaN


def atr(high: np.ndarray, low: np.ndarray, close: np.ndarray, period: int = 14) -> np.ndarray:
    """Wilder's average true range; missing for the first ``period - 1`` bars."""
    previous = np.r_[close[:1], close[:-1]] if len(close) else np.array([])
    true_range = np.maximum(high - low, np.maximum(np.abs(high - previous), np.abs(low - previous)))
    return _wilder(true_range, period, 0)


def swing_highs(high: np.ndarray, k: int) -> np.ndarray:
    """Indices of fractal highs: a bar strictly above each of the ``k`` bars before it and not below any of the
    ``k`` bars after it (of equal highs the earliest is the swing). Bar ``i`` is returned only when bar
    ``i + k`` exists; it may be used from that bar's close."""
    n = len(high)
    if n < 2 * k + 1:
        return np.array([], dtype=np.int64)
    windows = sliding_window_view(high, 2 * k + 1)  # window w is centred on bar w + k
    centre = windows[:, k]
    is_swing = (centre > windows[:, :k].max(axis=1)) & (centre >= windows[:, k + 1:].max(axis=1))
    return np.flatnonzero(is_swing) + k
