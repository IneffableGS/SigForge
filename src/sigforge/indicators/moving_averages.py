"""TradingView-aligned moving averages (SMA, EMA, RMA/Wilder, WMA, VWMA, DEMA, TEMA, HMA).

All implementations are causal (bar ``i`` reads bars ``<= i`` only) and preserve ``NaN`` during
warm-up periods. Recursive averages (EMA, RMA) follow TradingView Pine Script ``ta.ema`` and
``ta.rma`` seeding: initialized with the SMA of the first ``length`` contiguous finite values.
"""
from __future__ import annotations

import math

import numpy as np


def _to_float_array(values: np.ndarray | list[float] | tuple[float, ...]) -> np.ndarray:
    return np.asarray(values, dtype=np.float64)


def _validate_length(length: int, name: str = "length") -> int:
    if isinstance(length, bool) or not isinstance(length, int) or length <= 0:
        raise ValueError(f"{name} must be a positive int, got {length!r}")
    return length


def _tv_ewm(src: np.ndarray, length: int, alpha: float) -> np.ndarray:
    """TradingView SMA-seeded exponential smoothing over ``src`` with factor ``alpha``."""
    x = _to_float_array(src)
    n = len(x)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < length:
        return out
    if length == 1:
        finite = np.isfinite(x)
        out[finite] = x[finite]
        return out

    # Seed at the earliest run of `length` consecutive finite values.
    run = 0
    seed_end = -1
    for i in range(n):
        if math.isfinite(x[i]):
            run += 1
            if run == length:
                seed_end = i
                break
        else:
            run = 0
    if seed_end < 0:
        return out

    prev = float(np.mean(x[seed_end - length + 1 : seed_end + 1]))
    out[seed_end] = prev
    one_minus = 1.0 - alpha
    for i in range(seed_end + 1, n):
        v = x[i]
        if not math.isfinite(v):
            out[i] = np.nan
            continue
        prev = alpha * float(v) + one_minus * prev
        out[i] = prev
    return out


def sma(src: np.ndarray | list[float], length: int) -> np.ndarray:
    """Simple moving average (``ta.sma``): missing when fewer than ``length`` values or any NaN in window."""
    _validate_length(length)
    x = _to_float_array(src)
    n = len(x)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < length:
        return out
    if length == 1:
        return np.where(np.isfinite(x), x, np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(x, length)
    valid = np.all(np.isfinite(windows), axis=1)
    out[length - 1 :][valid] = np.mean(windows[valid], axis=1)
    return out


def ema(src: np.ndarray | list[float], length: int) -> np.ndarray:
    """Exponential moving average (``ta.ema``): SMA-seeded, ``alpha = 2 / (length + 1)``."""
    _validate_length(length)
    return _tv_ewm(_to_float_array(src), length, 2.0 / (length + 1.0))


def rma(src: np.ndarray | list[float], length: int) -> np.ndarray:
    """Wilder's smoothed moving average (``ta.rma``): SMA-seeded, ``alpha = 1 / length``."""
    _validate_length(length)
    return _tv_ewm(_to_float_array(src), length, 1.0 / float(length))


def wma(src: np.ndarray | list[float], length: int) -> np.ndarray:
    """Linearly weighted moving average (``ta.wma``): weights ``1, 2, ..., length``."""
    _validate_length(length)
    x = _to_float_array(src)
    n = len(x)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < length:
        return out
    weights = np.arange(1, length + 1, dtype=np.float64)
    weight_sum = float(weights.sum())
    windows = np.lib.stride_tricks.sliding_window_view(x, length)
    valid = np.all(np.isfinite(windows), axis=1)
    out[length - 1 :][valid] = (windows[valid] @ weights) / weight_sum
    return out


def vwma(src: np.ndarray | list[float], volume: np.ndarray | list[float], length: int) -> np.ndarray:
    """Volume-weighted moving average (``ta.vwma``): ``sma(src * volume, length) / sma(volume, length)``."""
    _validate_length(length)
    x = _to_float_array(src)
    v = _to_float_array(volume)
    num = sma(x * v, length)
    den = sma(v, length)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(den > 0, num / den, np.nan)
    return out


def dema(src: np.ndarray | list[float], length: int) -> np.ndarray:
    """Double exponential moving average: ``2 * ema - ema(ema)``."""
    _validate_length(length)
    e1 = ema(src, length)
    e2 = ema(e1, length)
    return 2.0 * e1 - e2


def tema(src: np.ndarray | list[float], length: int) -> np.ndarray:
    """Triple exponential moving average: ``3 * e1 - 3 * e2 + e3``."""
    _validate_length(length)
    e1 = ema(src, length)
    e2 = ema(e1, length)
    e3 = ema(e2, length)
    return 3.0 * e1 - 3.0 * e2 + e3


def hma(src: np.ndarray | list[float], length: int) -> np.ndarray:
    """Hull moving average: ``wma(2 * wma(src, n // 2) - wma(src, n), round(sqrt(n)))``."""
    _validate_length(length)
    half = max(1, length // 2)
    sqrt_len = max(1, round(math.sqrt(length)))
    diff = 2.0 * wma(src, half) - wma(src, length)
    return wma(diff, sqrt_len)
