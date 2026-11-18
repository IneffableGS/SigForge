"""TradingView-aligned momentum & oscillator indicators (MACD, RSI, Stochastic, StochRSI, CCI, Williams %R, MOM, ROC, MFI)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from sigforge.indicators.moving_averages import _validate_length, ema, rma, sma


@dataclass(frozen=True)
class MACDResult:
    macd: np.ndarray
    signal: np.ndarray
    histogram: np.ndarray


@dataclass(frozen=True)
class StochResult:
    k: np.ndarray
    d: np.ndarray


def macd(src: np.ndarray | list[float], fast: int = 12, slow: int = 26, signal_length: int = 9) -> MACDResult:
    """TradingView ``ta.macd(src, fast, slow, signal_length)``:
    ``macd = ema(src, fast) - ema(src, slow)``, ``signal = ema(macd, signal_length)``, ``histogram = macd - signal``.
    """
    _validate_length(fast, "fast")
    _validate_length(slow, "slow")
    _validate_length(signal_length, "signal_length")
    x = np.asarray(src, dtype=np.float64)
    line = ema(x, fast) - ema(x, slow)
    sig = ema(line, signal_length)
    hist = line - sig
    return MACDResult(macd=line, signal=sig, histogram=hist)


def rsi(src: np.ndarray | list[float], length: int = 14) -> np.ndarray:
    """TradingView ``ta.rsi(src, length)`` using Wilder's RMA on price changes."""
    _validate_length(length)
    x = np.asarray(src, dtype=np.float64)
    n = len(x)
    out = np.full(n, np.nan, dtype=np.float64)
    if n <= length:
        return out
    diff = np.empty(n, dtype=np.float64)
    diff[0] = np.nan
    diff[1:] = x[1:] - x[:-1]
    gains = np.where(np.isfinite(diff), np.maximum(diff, 0.0), np.nan)
    losses = np.where(np.isfinite(diff), np.maximum(-diff, 0.0), np.nan)
    avg_gain = rma(gains, length)
    avg_loss = rma(losses, length)
    valid = np.isfinite(avg_gain) & np.isfinite(avg_loss)
    with np.errstate(divide="ignore", invalid="ignore"):
        raw = 100.0 - 100.0 / (1.0 + avg_gain / np.where(avg_loss > 0, avg_loss, np.nan))
    out[valid] = np.where(
        avg_loss[valid] == 0.0,
        np.where(avg_gain[valid] > 0.0, 100.0, 50.0),
        raw[valid],
    )
    return out


def _rolling_extrema(arr: np.ndarray, length: int, fn) -> np.ndarray:
    n = len(arr)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < length:
        return out
    if length == 1:
        return np.where(np.isfinite(arr), arr, np.nan)
    windows = np.lib.stride_tricks.sliding_window_view(arr, length)
    valid = np.all(np.isfinite(windows), axis=1)
    out[length - 1 :][valid] = fn(windows[valid], axis=1)
    return out


def stoch(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    k_length: int = 14,
    k_smoothing: int = 1,
    d_length: int = 3,
) -> StochResult:
    """TradingView Stochastic Oscillator: raw %K = ``100 * (close - lowest(low, k_length)) / (highest(high, k_length) - lowest(low, k_length))``,
    smoothed by ``sma(..., k_smoothing)``, ``%D = sma(%K, d_length)``.
    """
    _validate_length(k_length, "k_length")
    _validate_length(k_smoothing, "k_smoothing")
    _validate_length(d_length, "d_length")
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    hh = _rolling_extrema(h, k_length, np.max)
    ll = _rolling_extrema(lo, k_length, np.min)
    span = hh - ll
    with np.errstate(divide="ignore", invalid="ignore"):
        raw_k = np.where(span > 0, 100.0 * (c - ll) / span, np.where(np.isfinite(span), 50.0, np.nan))
    k = sma(raw_k, k_smoothing) if k_smoothing > 1 else raw_k
    d = sma(k, d_length)
    return StochResult(k=k, d=d)


def stoch_rsi(
    src: np.ndarray | list[float],
    rsi_length: int = 14,
    stoch_length: int = 14,
    k_length: int = 3,
    d_length: int = 3,
) -> StochResult:
    """TradingView Stochastic RSI: Stochastic applied to ``rsi(src, rsi_length)``."""
    r = rsi(src, rsi_length)
    return stoch(r, r, r, k_length=stoch_length, k_smoothing=k_length, d_length=d_length)


def cci(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    length: int = 20,
) -> np.ndarray:
    """TradingView ``ta.cci(hlc3, length)``: ``(tp - sma(tp, length)) / (0.015 * mean_dev(tp, length))``."""
    _validate_length(length)
    tp = (np.asarray(high, dtype=np.float64) + np.asarray(low, dtype=np.float64) + np.asarray(close, dtype=np.float64)) / 3.0
    ma = sma(tp, length)
    n = len(tp)
    out = np.full(n, np.nan, dtype=np.float64)
    if n < length:
        return out
    windows = np.lib.stride_tricks.sliding_window_view(tp, length)
    ma_slice = ma[length - 1 :]
    valid = np.all(np.isfinite(windows), axis=1) & np.isfinite(ma_slice)
    dev = np.full(len(windows), np.nan, dtype=np.float64)
    dev[valid] = np.mean(np.abs(windows[valid] - ma_slice[valid, None]), axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        vals = np.where(dev > 0, (tp[length - 1 :] - ma_slice) / (0.015 * dev), 0.0)
    out[length - 1 :] = np.where(valid, vals, np.nan)
    return out


def willr(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    length: int = 14,
) -> np.ndarray:
    """TradingView ``ta.wpr(length)`` (Williams %R, range ``[-100, 0]``)."""
    _validate_length(length)
    h = np.asarray(high, dtype=np.float64)
    lo = np.asarray(low, dtype=np.float64)
    c = np.asarray(close, dtype=np.float64)
    hh = _rolling_extrema(h, length, np.max)
    ll = _rolling_extrema(lo, length, np.min)
    span = hh - ll
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(span > 0, -100.0 * (hh - c) / span, np.where(np.isfinite(span), -50.0, np.nan))


def mom(src: np.ndarray | list[float], length: int = 10) -> np.ndarray:
    """TradingView ``ta.mom(src, length)``: ``src - src[length]``."""
    _validate_length(length)
    x = np.asarray(src, dtype=np.float64)
    out = np.full(len(x), np.nan, dtype=np.float64)
    if len(x) > length:
        out[length:] = x[length:] - x[:-length]
    return out


def roc(src: np.ndarray | list[float], length: int = 9) -> np.ndarray:
    """TradingView ``ta.roc(src, length)``: ``100 * (src - src[length]) / src[length]``."""
    _validate_length(length)
    x = np.asarray(src, dtype=np.float64)
    out = np.full(len(x), np.nan, dtype=np.float64)
    if len(x) > length:
        prev = x[:-length]
        with np.errstate(divide="ignore", invalid="ignore"):
            out[length:] = np.where(prev != 0, 100.0 * (x[length:] - prev) / prev, np.nan)
    return out


def mfi(
    high: np.ndarray | list[float],
    low: np.ndarray | list[float],
    close: np.ndarray | list[float],
    volume: np.ndarray | list[float],
    length: int = 14,
) -> np.ndarray:
    """TradingView ``ta.mfi(hlc3, length)`` (Money Flow Index, range ``[0, 100]``)."""
    _validate_length(length)
    tp = (np.asarray(high, dtype=np.float64) + np.asarray(low, dtype=np.float64) + np.asarray(close, dtype=np.float64)) / 3.0
    v = np.asarray(volume, dtype=np.float64)
    n = len(tp)
    out = np.full(n, np.nan, dtype=np.float64)
    if n <= length:
        return out
    raw_mf = tp * v
    diff = np.empty(n, dtype=np.float64)
    diff[0] = np.nan
    diff[1:] = tp[1:] - tp[:-1]
    pos_mf = np.where(diff > 0, raw_mf, np.where(np.isfinite(diff), 0.0, np.nan))
    neg_mf = np.where(diff < 0, raw_mf, np.where(np.isfinite(diff), 0.0, np.nan))
    pos_sum = sma(pos_mf, length) * length
    neg_sum = sma(neg_mf, length) * length
    valid = np.isfinite(pos_sum) & np.isfinite(neg_sum)
    with np.errstate(divide="ignore", invalid="ignore"):
        ratio = pos_sum / np.where(neg_sum > 0, neg_sum, np.nan)
        vals = 100.0 - 100.0 / (1.0 + ratio)
    out[valid] = np.where(neg_sum[valid] == 0.0, np.where(pos_sum[valid] > 0.0, 100.0, 50.0), vals[valid])
    return out
