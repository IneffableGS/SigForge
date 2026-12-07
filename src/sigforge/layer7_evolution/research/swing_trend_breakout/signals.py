"""Strictly causal 4H indicator & Donchian trend-breakout signal engine.

All computations at closed 4H bar ``t`` strictly depend on ``0..t`` only:
- ``EMA(close, trend_ema_len)`` and ``ATR(atr_period)`` and ``SMA(volume, volume_sma_window)``
  are computed segment-by-segment across multi-bar timestamp gaps (> 4H) so a 120h data gap
  never pollutes post-gap trend or volatility state and never introduces future leakage.
- Donchian channel at bar ``t`` uses strictly prior bars ``[t - breakout_len : t]`` within the
  same contiguous segment (never includes bar ``t`` itself).
- Exposes ``build_causal_4h_feature_trace`` for direct ``check_truncation_invariance`` audits
  covering EMA, Donchian, ATR, signal direction, and Chandelier trailing-stop progression.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from sigforge.indicators.moving_averages import ema as compute_ema
from sigforge.indicators.moving_averages import sma as compute_sma
from sigforge.indicators.series import MINUTE_MS, OHLCVSeries
from sigforge.indicators.volatility_trend import atr as compute_atr
from sigforge.layer7_evolution.research.swing_trend_breakout.config import (
    BreakoutVolumeFilter,
    DirectionMode,
    SwingBreakoutConfig,
)


@dataclass(frozen=True)
class Causal4HSignalBundle:
    """Strictly causal 4H indicators and entry signal arrays aligned 1:1 with ``series_4h``."""

    ema_trend: np.ndarray
    atr: np.ndarray
    donchian_high: np.ndarray
    donchian_low: np.ndarray
    vol_sma: np.ndarray
    raw_stop_dist: np.ndarray
    stop_dist: np.ndarray
    breakout_strength_atr: np.ndarray
    signal_side: tuple[str | None, ...]
    gap_reset_mask: np.ndarray
    rejected_max_stop_count: int


def _contiguous_segments(ts: np.ndarray, expected_step_ms: int) -> list[tuple[int, int]]:
    """Split sorted timestamps into contiguous segments broken whenever ``ts[i] - ts[i-1] > expected_step_ms``."""
    n = int(ts.size)
    if n == 0:
        return []
    segs: list[tuple[int, int]] = []
    start = 0
    for i in range(1, n):
        if int(ts[i]) - int(ts[i - 1]) > expected_step_ms:
            segs.append((start, i))
            start = i
    segs.append((start, n))
    return segs


def compute_causal_4h_signals(
    series_4h: OHLCVSeries,
    config: SwingBreakoutConfig,
) -> Causal4HSignalBundle:
    """Compute strictly causal 4H EMA, Donchian, ATR, volume SMA, and breakout entry signals."""
    n = len(series_4h)
    ema_trend = np.full(n, np.nan, dtype=np.float64)
    atr_arr = np.full(n, np.nan, dtype=np.float64)
    donchian_high = np.full(n, np.nan, dtype=np.float64)
    donchian_low = np.full(n, np.nan, dtype=np.float64)
    vol_sma = np.full(n, np.nan, dtype=np.float64)
    raw_stop_dist = np.full(n, np.nan, dtype=np.float64)
    stop_dist = np.full(n, np.nan, dtype=np.float64)
    breakout_strength = np.zeros(n, dtype=np.float64)
    gap_reset_mask = np.zeros(n, dtype=bool)
    signal_side: list[str | None] = [None] * n
    rejected_max_stop = 0

    if n == 0:
        return Causal4HSignalBundle(
            ema_trend=ema_trend,
            atr=atr_arr,
            donchian_high=donchian_high,
            donchian_low=donchian_low,
            vol_sma=vol_sma,
            raw_stop_dist=raw_stop_dist,
            stop_dist=stop_dist,
            breakout_strength_atr=breakout_strength,
            signal_side=tuple(signal_side),
            gap_reset_mask=gap_reset_mask,
            rejected_max_stop_count=0,
        )

    step_ms = int(series_4h.timeframe_minutes) * MINUTE_MS
    segs = _contiguous_segments(series_4h.ts, step_ms)
    bo_len = int(config.breakout_len)

    for seg_idx, (lo, hi) in enumerate(segs):
        if seg_idx > 0:
            gap_reset_mask[lo] = True
        sub = series_4h.slice(lo, hi)
        m = len(sub)
        if m == 0:
            continue

        seg_ema = compute_ema(sub.close, config.trend_ema_len)
        seg_atr = compute_atr(sub.high, sub.low, sub.close, config.atr_period)
        seg_vsma = compute_sma(sub.volume, config.volume_sma_window)

        ema_trend[lo:hi] = seg_ema
        atr_arr[lo:hi] = seg_atr
        vol_sma[lo:hi] = seg_vsma

        highs = sub.high
        lows = sub.low
        closes = sub.close
        vols = sub.volume

        for j in range(m):
            g = lo + j
            if j >= bo_len:
                dh = float(np.max(highs[j - bo_len : j]))
                dl = float(np.min(lows[j - bo_len : j]))
                donchian_high[g] = dh
                donchian_low[g] = dl
            else:
                dh = math.nan
                dl = math.nan

            c = float(closes[j])
            a = float(seg_atr[j])
            e = float(seg_ema[j])
            if not (math.isfinite(c) and c > 0.0 and math.isfinite(a) and a > 0.0):
                continue

            raw_sd = (float(config.stop_atr_mult) * a) / c
            raw_stop_dist[g] = raw_sd

            if not (math.isfinite(e) and math.isfinite(dh) and math.isfinite(dl)):
                continue

            side: str | None = None
            strength = 0.0
            if c > e and c > dh:
                side = "long"
                strength = (c - dh) / a
            elif config.direction_mode is DirectionMode.BOTH and c < e and c < dl:
                side = "short"
                strength = (dl - c) / a

            if side is None:
                continue

            # Volume filter (only "none" or "expanding")
            if config.volume_filter is BreakoutVolumeFilter.EXPANDING:
                vs = float(seg_vsma[j])
                v = float(vols[j])
                if not (math.isfinite(vs) and math.isfinite(v) and v > vs):
                    continue

            # Volatility safety valve: reject if raw_stop_dist > max_stop_pct; widen to min_stop_pct floor
            if raw_sd > float(config.max_stop_pct):
                rejected_max_stop += 1
                continue

            eff_sd = max(raw_sd, float(config.min_stop_pct))
            stop_dist[g] = eff_sd
            breakout_strength[g] = float(strength)
            signal_side[g] = side

    return Causal4HSignalBundle(
        ema_trend=ema_trend,
        atr=atr_arr,
        donchian_high=donchian_high,
        donchian_low=donchian_low,
        vol_sma=vol_sma,
        raw_stop_dist=raw_stop_dist,
        stop_dist=stop_dist,
        breakout_strength_atr=breakout_strength,
        signal_side=tuple(signal_side),
        gap_reset_mask=gap_reset_mask,
        rejected_max_stop_count=rejected_max_stop,
    )


def build_causal_4h_feature_trace(
    series_4h: OHLCVSeries,
    config: SwingBreakoutConfig,
) -> dict[int, dict[str, float]]:
    """Build timestamp-keyed causal 4H feature + Chandelier trailing-stop trace for truncation audits.

    Compatible directly with ``ai_model_benchmark.check_truncation_invariance``:
    every value emitted at ``ts[t]`` uses strictly bars ``0..t``.
    """
    bundle = compute_causal_4h_signals(series_4h, config)
    n = len(series_4h)
    trace: dict[int, dict[str, float]] = {}

    # Track causal Chandelier trailing-stop state on 4H closes strictly forward-only
    active_side: str | None = None
    highest_close = -math.inf
    lowest_close = math.inf
    current_trail = math.nan

    for i in range(n):
        c = float(series_4h.close[i])
        a = float(bundle.atr[i])
        if bool(bundle.gap_reset_mask[i]):
            active_side = None
            highest_close = -math.inf
            lowest_close = math.inf
            current_trail = math.nan

        sig = bundle.signal_side[i]
        # Advance existing trailing stop using bar i close (to take effect from bar i+1 onward)
        if active_side == "long" and math.isfinite(a) and a > 0.0:
            if c <= current_trail:
                active_side = None
                current_trail = math.nan
            else:
                highest_close = max(highest_close, c)
                cand = highest_close - float(config.trail_atr_mult) * a
                current_trail = max(current_trail, cand) if math.isfinite(current_trail) else cand
        elif active_side == "short" and math.isfinite(a) and a > 0.0:
            if c >= current_trail:
                active_side = None
                current_trail = math.nan
            else:
                lowest_close = min(lowest_close, c)
                cand = lowest_close + float(config.trail_atr_mult) * a
                current_trail = min(current_trail, cand) if math.isfinite(current_trail) else cand

        if active_side is None and sig is not None and math.isfinite(bundle.stop_dist[i]):
            active_side = sig
            if sig == "long":
                highest_close = c
                current_trail = c * (1.0 - float(bundle.stop_dist[i]))
            else:
                lowest_close = c
                current_trail = c * (1.0 + float(bundle.stop_dist[i]))

        sig_num = 1.0 if sig == "long" else (-1.0 if sig == "short" else 0.0)
        trace[int(series_4h.ts[i])] = {
            "ema_trend": float(bundle.ema_trend[i]) if math.isfinite(bundle.ema_trend[i]) else 0.0,
            "atr": float(bundle.atr[i]) if math.isfinite(bundle.atr[i]) else 0.0,
            "donchian_high": float(bundle.donchian_high[i]) if math.isfinite(bundle.donchian_high[i]) else 0.0,
            "donchian_low": float(bundle.donchian_low[i]) if math.isfinite(bundle.donchian_low[i]) else 0.0,
            "vol_sma": float(bundle.vol_sma[i]) if math.isfinite(bundle.vol_sma[i]) else 0.0,
            "raw_stop_dist": float(bundle.raw_stop_dist[i]) if math.isfinite(bundle.raw_stop_dist[i]) else 0.0,
            "signal_dir": sig_num,
            "breakout_strength_atr": float(bundle.breakout_strength_atr[i]),
            "chandelier_trail": float(current_trail) if math.isfinite(current_trail) else 0.0,
        }
    return trace


__all__ = [
    "Causal4HSignalBundle",
    "build_causal_4h_feature_trace",
    "compute_causal_4h_signals",
]
