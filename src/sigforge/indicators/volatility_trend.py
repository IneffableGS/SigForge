"""TradingView-aligned volatility, channel, and trend indicators (TR, ATR, BB, KC, Donchian, SuperTrend, DMI/ADX, PSAR, Ichimoku)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from sigforge.indicators.moving_averages import _validate_length, ema, rma, sma
from sigforge.indicators.oscillators import _rolling_extrema


@dataclass(frozen=True)
class BollingerResult:
    basis: np.ndarray
    upper: np.ndarray
    lower: np.ndarray
    bandwidth: np.ndarray
    percent_b: np.ndarray


@dataclass(frozen=True)
class ChannelResult:
    basis: np.ndarray
    upper: np.ndarray
    lower: np.ndarray


@dataclass(frozen=True)
class SuperTrendResult:
    supertrend: np.ndarray
    direction: np.ndarray  # +1 bullish (price above support band), -1 bearish (price below resistance band)


@dataclass(frozen=True)
class DMIResult:
    plus_di: np.ndarray
    minus_di: np.ndarray
    adx: np.ndarray


@dataclass(frozen=True)
class IchimokuResult:
    tenkan: np.ndarray
    kijun: np.ndarray
    senkou_a_raw: np.ndarray
    senkou_b_raw: np.ndarray
    senkou_a: np.ndarray  # causal at bar t: value plotted at t (computed from t - displacement)
    senkou_b: np.ndarray


def true_range(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    *,
    handle_na: bool = True,
) -> np.ndarray:
    """TradingView ``ta.tr(handle_na)``."""
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    n = len(c)
    out = np.full(n, np.nan, dtype=np.float64)
    if n == 0:
        return out
    out[0] = (h[0] - lo[0]) if handle_na else np.nan
    if n > 1:
        prev_c = c[:-1]
        out[1:] = np.maximum(h[1:] - lo[1:], np.maximum(np.abs(h[1:] - prev_c), np.abs(lo[1:] - prev_c)))
    return out


def atr(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    length: int = 14,
) -> np.ndarray:
    """TradingView ``ta.atr(length)``: ``rma(ta.tr(true), length)``."""
    _validate_length(length)
    return rma(true_range(high, low, close, handle_na=True), length)


def bb(src: np.ndarray | list[float], length: int = 20, mult: float = 2.0) -> BollingerResult:
    """TradingView ``ta.bb(src, length, mult)`` using population standard deviation (``ddof=0``)."""
    _validate_length(length)
    x = np.asarray(src, dtype=np.float64)
    basis = sma(x, length)
    n = len(x)
    stdev = np.full(n, np.nan, dtype=np.float64)
    if n >= length:
        if length == 1:
            stdev[np.isfinite(x)] = 0.0
        else:
            windows = np.lib.stride_tricks.sliding_window_view(x, length)
            valid = np.all(np.isfinite(windows), axis=1)
            stdev[length - 1 :][valid] = np.std(windows[valid], axis=1, ddof=0)
    upper = basis + mult * stdev
    lower = basis - mult * stdev
    width = upper - lower
    with np.errstate(divide="ignore", invalid="ignore"):
        bandwidth = np.where(basis != 0, width / basis, np.nan)
        percent_b = np.where(width != 0, (x - lower) / width, np.nan)
    return BollingerResult(basis=basis, upper=upper, lower=lower, bandwidth=bandwidth, percent_b=percent_b)


def kc(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    length: int = 20,
    mult: float = 1.5,
    *,
    use_true_range: bool = True,
) -> ChannelResult:
    """TradingView ``ta.kc(close, length, mult, use_true_range)``."""
    _validate_length(length)
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    basis = ema(c, length)
    rng = true_range(h, lo, c, handle_na=True) if use_true_range else (h - lo)
    span = ema(rng, length)
    return ChannelResult(basis=basis, upper=basis + mult * span, lower=basis - mult * span)


def dc(high: np.ndarray | list[float], low: np.ndarray | list[float], length: int = 20) -> ChannelResult:
    """Donchian Channel: upper = ``highest(high, length)``, lower = ``lowest(low, length)``, basis = midpoint."""
    _validate_length(length)
    upper = _rolling_extrema(np.asarray(high, dtype=np.float64), length, np.max)
    lower = _rolling_extrema(np.asarray(low, dtype=np.float64), length, np.min)
    return ChannelResult(basis=0.5 * (upper + lower), upper=upper, lower=lower)


def supertrend(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    factor: float = 3.0,
    atr_period: int = 10,
) -> SuperTrendResult:
    """TradingView-compatible SuperTrend.

    Returns ``supertrend`` line and ``direction`` (``+1`` bullish / uptrend, ``-1`` bearish / downtrend).
    """
    _validate_length(atr_period, "atr_period")
    if factor <= 0:
        raise ValueError(f"factor must be positive, got {factor}")
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    n = len(c)
    st = np.full(n, np.nan, dtype=np.float64)
    direction = np.full(n, np.nan, dtype=np.float64)
    atr_val = atr(h, lo, c, atr_period)
    hl2 = 0.5 * (h + lo)
    basic_upper = hl2 + factor * atr_val
    basic_lower = hl2 - factor * atr_val
    final_upper = np.full(n, np.nan, dtype=np.float64)
    final_lower = np.full(n, np.nan, dtype=np.float64)

    started = False
    for i in range(n):
        if not np.isfinite(atr_val[i]):
            continue
        if not started:
            final_upper[i] = basic_upper[i]
            final_lower[i] = basic_lower[i]
            direction[i] = 1.0 if c[i] >= final_lower[i] else -1.0
            st[i] = final_lower[i] if direction[i] > 0 else final_upper[i]
            started = True
            continue
        prev_u = final_upper[i - 1]
        prev_l = final_lower[i - 1]
        final_upper[i] = basic_upper[i] if (basic_upper[i] < prev_u or c[i - 1] > prev_u) else prev_u
        final_lower[i] = basic_lower[i] if (basic_lower[i] > prev_l or c[i - 1] < prev_l) else prev_l
        prev_dir = direction[i - 1]
        if prev_dir < 0 and c[i] > prev_u:
            direction[i] = 1.0
        elif prev_dir > 0 and c[i] < prev_l:
            direction[i] = -1.0
        else:
            direction[i] = prev_dir
        st[i] = final_lower[i] if direction[i] > 0 else final_upper[i]
    return SuperTrendResult(supertrend=st, direction=direction)


def dmi(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    di_length: int = 14,
    adx_smoothing: int = 14,
) -> DMIResult:
    """TradingView ``ta.dmi(di_length, adx_smoothing)`` -> (+DI, -DI, ADX)."""
    _validate_length(di_length, "di_length")
    _validate_length(adx_smoothing, "adx_smoothing")
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    n = len(c)
    if n == 0:
        empty = np.array([], dtype=np.float64)
        return DMIResult(empty, empty, empty)
    up_move = np.zeros(n, dtype=np.float64)
    down_move = np.zeros(n, dtype=np.float64)
    if n > 1:
        up_move[1:] = h[1:] - h[:-1]
        down_move[1:] = lo[:-1] - lo[1:]
    plus_dm = np.where((up_move > down_move) & (up_move > 0), up_move, 0.0)
    minus_dm = np.where((down_move > up_move) & (down_move > 0), down_move, 0.0)
    trur = rma(true_range(h, lo, c, handle_na=True), di_length)
    with np.errstate(divide="ignore", invalid="ignore"):
        plus_di = np.where(trur > 0, 100.0 * rma(plus_dm, di_length) / trur, np.nan)
        minus_di = np.where(trur > 0, 100.0 * rma(minus_dm, di_length) / trur, np.nan)
        di_sum = plus_di + minus_di
        dx = np.where(di_sum > 0, 100.0 * np.abs(plus_di - minus_di) / di_sum, np.where(np.isfinite(di_sum), 0.0, np.nan))
    adx = rma(dx, adx_smoothing)
    return DMIResult(plus_di=plus_di, minus_di=minus_di, adx=adx)


def psar(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    start: float = 0.02,
    inc: float = 0.02,
    maximum: float = 0.2,
) -> np.ndarray:
    """TradingView ``ta.sar(start, inc, maximum)`` (Parabolic Stop And Reverse)."""
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    n = len(h)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < 2:
        return out
    is_long = h[1] >= h[0]
    sar = lo[0] if is_long else h[0]
    ep = h[1] if is_long else lo[1]
    af = start
    out[1] = sar
    for i in range(2, n):
        sar = sar + af * (ep - sar)
        if is_long:
            sar = min(sar, lo[i - 1], lo[i - 2])
            if lo[i] < sar:
                is_long = False
                sar = ep
                ep = lo[i]
                af = start
            else:
                if h[i] > ep:
                    ep = h[i]
                    af = min(af + inc, maximum)
        else:
            sar = max(sar, h[i - 1], h[i - 2])
            if h[i] > sar:
                is_long = True
                sar = ep
                ep = h[i]
                af = start
            else:
                if lo[i] < ep:
                    ep = lo[i]
                    af = min(af + inc, maximum)
        out[i] = sar
    return out


def ichimoku(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    tenkan_len: int = 9,
    kijun_len: int = 26,
    senkou_b_len: int = 52,
    displacement: int = 26,
) -> IchimokuResult:
    """Ichimoku Cloud components (causal: displaced cloud at bar ``t`` equals raw span from ``t - displacement``)."""
    _validate_length(tenkan_len, "tenkan_len")
    _validate_length(kijun_len, "kijun_len")
    _validate_length(senkou_b_len, "senkou_b_len")
    _validate_length(displacement, "displacement")
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)

    def donchian_mid(period: int) -> np.ndarray:
        return 0.5 * (_rolling_extrema(h, period, np.max) + _rolling_extrema(lo, period, np.min))

    tenkan = donchian_mid(tenkan_len)
    kijun = donchian_mid(kijun_len)
    senkou_a_raw = 0.5 * (tenkan + kijun)
    senkou_b_raw = donchian_mid(senkou_b_len)

    def shift_forward(arr: np.ndarray) -> np.ndarray:
        shifted = np.full(len(arr), np.nan, dtype=np.float64)
        if len(arr) > displacement:
            shifted[displacement:] = arr[:-displacement]
        return shifted

    return IchimokuResult(
        tenkan=tenkan,
        kijun=kijun,
        senkou_a_raw=senkou_a_raw,
        senkou_b_raw=senkou_b_raw,
        senkou_a=shift_forward(senkou_a_raw),
        senkou_b=shift_forward(senkou_b_raw),
    )
