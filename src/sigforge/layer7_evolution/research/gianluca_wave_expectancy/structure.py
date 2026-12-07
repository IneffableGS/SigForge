"""Strictly causal 70% Value Area tracker, structural boundaries, and non-repainting Wave State Machine.

Zero future lookahead:
- Natural UTC days split strictly at ``UTC 00:00`` (``ts // DAY_MS``).
- ``prev_vah / prev_val`` comes strictly from the prior complete UTC day ``D-1``.
- ``curr_vah / curr_val`` uses only closed bars ``00:00..t`` (with ``min_intraday_bars`` cold-start
  guard) or rolling 24h ending at ``t``.
- Reuses ``sigforge.indicators.volume_structure.volume_profile`` for 70% Value Area math.
- Wave state machine updates monotonically at closed bar ``t`` only; never rewrites history.
- Explicitly resets state to ``IDLE`` and clears intraday Value Area whenever a bar-time gap
  exceeds one timeframe step (e.g. 120h exchange maintenance downtime).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from sigforge.indicators.series import DAY_MS, MINUTE_MS, OHLCVSeries
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    ExpectancyStrategyConfig,
    ValueAreaMode,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.regime import (
    compute_causal_regime_series,
)


class TrendDirection(StrEnum):
    """Directional bias derived from Value Area migration."""

    LONG = "long"
    SHORT = "short"
    FLAT = "flat"


class WavePhase(StrEnum):
    """Causal wave state machine phase (never repaints past bars)."""

    IDLE = "IDLE"
    IMPULSE = "IMPULSE"
    PULLBACK = "PULLBACK"


_WAVE_PHASE_CODE: dict[WavePhase, float] = {
    WavePhase.IDLE: 0.0,
    WavePhase.IMPULSE: 1.0,
    WavePhase.PULLBACK: 2.0,
}

_DIRECTION_CODE: dict[TrendDirection, float] = {
    TrendDirection.FLAT: 0.0,
    TrendDirection.LONG: 1.0,
    TrendDirection.SHORT: -1.0,
}


@dataclass(frozen=True)
class StructureWaveSnapshot:
    """Full causal Value Area + structural boundary + wave exhaustion state at closed bar ``t``."""

    prev_vah: float
    prev_val: float
    curr_vah: float
    curr_val: float
    direction: TrendDirection
    struct_high: float
    struct_low: float
    wave_phase: WavePhase
    leg_count: int
    extreme_price: float
    pullback_extreme: float
    prev_leg_gain: float
    leg_momentum_ratio: float
    is_exhausted: bool
    cycle_id: int
    gap_reset: bool = False


def _is_valid_body_candle(
    open_px: float, high_px: float, low_px: float, close_px: float, *, want_bearish: bool
) -> bool:
    """True if candle matches polarity and ``|close - open| > max(upper_wick, lower_wick)``."""
    if want_bearish and close_px >= open_px:
        return False
    if not want_bearish and close_px <= open_px:
        return False
    body = abs(close_px - open_px)
    upper_wick = high_px - max(open_px, close_px)
    lower_wick = min(open_px, close_px) - low_px
    return body > max(upper_wick, lower_wick)


def _find_structural_anchor_long(
    series: OHLCVSeries,
    bar_idx: int,
    *,
    lookback_bars: int,
    fallback_bars: int,
    segment_start_idx: int,
) -> float:
    """Walk backward from breakout bar ``bar_idx`` to find the local pullback low around the latest valid bearish candle."""
    lo_bound = max(segment_start_idx, bar_idx - int(lookback_bars))
    found_idx: int | None = None
    for j in range(bar_idx - 1, lo_bound - 1, -1):
        if _is_valid_body_candle(
            float(series.open[j]),
            float(series.high[j]),
            float(series.low[j]),
            float(series.close[j]),
            want_bearish=True,
        ):
            found_idx = j
            break
    if found_idx is None:
        fb_start = max(segment_start_idx, bar_idx - int(fallback_bars))
        return float(np.min(series.low[fb_start : bar_idx + 1]))

    # Expand across the contiguous local pullback segment containing `found_idx`
    seg_lo = found_idx
    while seg_lo > lo_bound and float(series.low[seg_lo - 1]) <= float(series.low[seg_lo]):
        seg_lo -= 1
    seg_hi = found_idx
    while seg_hi < bar_idx and float(series.low[seg_hi + 1]) <= float(series.low[seg_hi]):
        seg_hi += 1
    return float(np.min(series.low[seg_lo : seg_hi + 1]))


def _find_structural_anchor_short(
    series: OHLCVSeries,
    bar_idx: int,
    *,
    lookback_bars: int,
    fallback_bars: int,
    segment_start_idx: int,
) -> float:
    """Symmetric short structural anchor: local rally high around the latest valid bullish candle."""
    lo_bound = max(segment_start_idx, bar_idx - int(lookback_bars))
    found_idx: int | None = None
    for j in range(bar_idx - 1, lo_bound - 1, -1):
        if _is_valid_body_candle(
            float(series.open[j]),
            float(series.high[j]),
            float(series.low[j]),
            float(series.close[j]),
            want_bearish=False,
        ):
            found_idx = j
            break
    if found_idx is None:
        fb_start = max(segment_start_idx, bar_idx - int(fallback_bars))
        return float(np.max(series.high[fb_start : bar_idx + 1]))

    seg_lo = found_idx
    while seg_lo > lo_bound and float(series.high[seg_lo - 1]) >= float(series.high[seg_lo]):
        seg_lo -= 1
    seg_hi = found_idx
    while seg_hi < bar_idx and float(series.high[seg_hi + 1]) >= float(series.high[seg_hi]):
        seg_hi += 1
    return float(np.max(series.high[seg_lo : seg_hi + 1]))


class CausalValueAreaTracker:
    """Strictly causal Value Area tracker split on ``UTC 00:00`` boundaries."""

    def __init__(self, config: ExpectancyStrategyConfig) -> None:
        self._mode = config.value_area_mode
        self._bins = int(config.value_area_bins)
        self._va_pct = float(config.value_area_pct)
        self._min_intraday = int(config.min_intraday_bars)
        self._min_prev_day = int(config.min_prev_day_bars)
        self._rolling_len = max(1, (24 * 60) // int(config.timeframe_minutes))

        self._current_day: int | None = None
        self._day_h: list[float] = []
        self._day_l: list[float] = []
        self._day_c: list[float] = []
        self._day_v: list[float] = []

        self._prev_day_id: int | None = None
        self._prev_vah: float = math.nan
        self._prev_val: float = math.nan

        self._roll_h: deque[float] = deque(maxlen=self._rolling_len)
        self._roll_l: deque[float] = deque(maxlen=self._rolling_len)
        self._roll_c: deque[float] = deque(maxlen=self._rolling_len)
        self._roll_v: deque[float] = deque(maxlen=self._rolling_len)

    def reset_on_gap(self) -> None:
        """Clear intraday & rolling buffers on a multi-bar timestamp gap (never accumulate across gaps)."""
        self._current_day = None
        self._day_h.clear()
        self._day_l.clear()
        self._day_c.clear()
        self._day_v.clear()
        self._prev_day_id = None
        self._prev_vah = math.nan
        self._prev_val = math.nan
        self._roll_h.clear()
        self._roll_l.clear()
        self._roll_c.clear()
        self._roll_v.clear()

    def _compute_va(
        self, h: list[float] | deque[float], lo: list[float] | deque[float], c: list[float] | deque[float], v: list[float] | deque[float]
    ) -> tuple[float, float]:
        n = len(h)
        if n == 0:
            return math.nan, math.nan
        # Fast exact equivalent of ``sigforge.indicators.volume_structure.volume_profile``
        # (identical bin edges, typical price assignment, and outward POC expansion, without unused HVN scan).
        bins = self._bins
        p_min = math.inf
        p_max = -math.inf
        total_vol = 0.0
        for i in range(n):
            vi = v[i]
            if vi > 0.0:
                hi = h[i]
                li = lo[i]
                if li < p_min:
                    p_min = li
                if hi > p_max:
                    p_max = hi
                total_vol += vi
        if total_vol <= 0.0 or not (math.isfinite(p_min) and math.isfinite(p_max)):
            return math.nan, math.nan
        if p_max <= p_min:
            return p_min, p_min

        span = p_max - p_min
        inv_width = bins / span
        bin_vols = [0.0] * bins
        for i in range(n):
            vi = v[i]
            if vi <= 0.0:
                continue
            tp = (h[i] + lo[i] + c[i]) / 3.0
            idx = int((tp - p_min) * inv_width)
            if idx < 0:
                idx = 0
            elif idx >= bins:
                idx = bins - 1
            bin_vols[idx] += vi

        poc_idx = 0
        poc_vol = bin_vols[0]
        for k in range(1, bins):
            if bin_vols[k] > poc_vol:
                poc_vol = bin_vols[k]
                poc_idx = k

        target_vol = total_vol * self._va_pct
        acc = poc_vol
        left = poc_idx
        right = poc_idx
        while acc < target_vol and (left > 0 or right < bins - 1):
            left_vol = bin_vols[left - 1] if left > 0 else -1.0
            right_vol = bin_vols[right + 1] if right < bins - 1 else -1.0
            if right_vol > left_vol:
                right += 1
                acc += right_vol
            elif left > 0:
                left -= 1
                acc += left_vol
            else:
                break

        step = span / bins
        val = p_min + left * step
        vah = p_min + (right + 1) * step
        return float(vah), float(val)

    def step(
        self,
        ts_ms: int,
        high: float,
        low: float,
        close: float,
        volume: float,
        *,
        is_tradable: bool = True,
    ) -> tuple[float, float, float, float, TrendDirection]:
        """Advance one closed bar and return ``(prev_vah, prev_val, curr_vah, curr_val, direction)``."""
        day_id = int(ts_ms) // DAY_MS
        if self._current_day is None:
            self._current_day = day_id
        elif day_id != self._current_day:
            # Close out previous UTC day strictly before starting new day
            if day_id == self._current_day + 1 and len(self._day_h) >= self._min_prev_day:
                self._prev_vah, self._prev_val = self._compute_va(
                    self._day_h, self._day_l, self._day_c, self._day_v
                )
                self._prev_day_id = self._current_day
            else:
                self._prev_vah, self._prev_val = math.nan, math.nan
                self._prev_day_id = None
            self._current_day = day_id
            self._day_h.clear()
            self._day_l.clear()
            self._day_c.clear()
            self._day_v.clear()

        if is_tradable and math.isfinite(high) and math.isfinite(low) and math.isfinite(close) and math.isfinite(volume) and volume > 0.0:
            self._day_h.append(float(high))
            self._day_l.append(float(low))
            self._day_c.append(float(close))
            self._day_v.append(float(volume))

            self._roll_h.append(float(high))
            self._roll_l.append(float(low))
            self._roll_c.append(float(close))
            self._roll_v.append(float(volume))

        if self._mode is ValueAreaMode.INTRADAY_EXPANDING:
            if len(self._day_h) < self._min_intraday:
                curr_vah, curr_val = math.nan, math.nan
            else:
                curr_vah, curr_val = self._compute_va(
                    self._day_h, self._day_l, self._day_c, self._day_v
                )
        else:
            if len(self._roll_h) < self._rolling_len:
                curr_vah, curr_val = math.nan, math.nan
            else:
                curr_vah, curr_val = self._compute_va(
                    self._roll_h, self._roll_l, self._roll_c, self._roll_v
                )

        direction = TrendDirection.FLAT
        if (
            math.isfinite(self._prev_vah)
            and math.isfinite(self._prev_val)
            and math.isfinite(curr_vah)
            and math.isfinite(curr_val)
        ):
            if curr_vah > self._prev_vah and curr_val > self._prev_val:
                direction = TrendDirection.LONG
            elif curr_vah < self._prev_vah and curr_val < self._prev_val:
                direction = TrendDirection.SHORT

        return self._prev_vah, self._prev_val, curr_vah, curr_val, direction


class CausalWaveStateMachine:
    """Non-repainting bidirectional wave leg & momentum-exhaustion state machine.

    Maintains ``IDLE -> IMPULSE <-> PULLBACK -> IDLE`` strictly on closed bar ``t``.
    """

    def __init__(self, config: ExpectancyStrategyConfig) -> None:
        self._k_atr = float(config.k_atr)
        self._exhaust_leg = int(config.exhaustion_leg_threshold)
        self._exhaust_mom_leg = int(config.exhaustion_momentum_leg)
        self._exhaust_mom_ratio = float(config.exhaustion_momentum_ratio)
        self._struct_lookback = int(config.struct_lookback_bars)
        self._struct_fallback = int(config.struct_fallback_bars)

        self._active_dir: TrendDirection = TrendDirection.FLAT
        self._phase: WavePhase = WavePhase.IDLE
        self._leg_count: int = 0
        self._struct_high: float = math.nan
        self._struct_low: float = math.nan
        self._extreme_price: float = math.nan
        self._pullback_extreme: float = math.nan
        self._leg_start_price: float = math.nan
        self._prev_leg_gain: float = math.nan
        self._leg_momentum_ratio: float = 1.0
        self._cycle_id: int = 0

    def reset(self) -> None:
        """Reset to ``IDLE`` on structural invalidation, direction flip, or timestamp gap."""
        self._active_dir = TrendDirection.FLAT
        self._phase = WavePhase.IDLE
        self._leg_count = 0
        self._struct_high = math.nan
        self._struct_low = math.nan
        self._extreme_price = math.nan
        self._pullback_extreme = math.nan
        self._leg_start_price = math.nan
        self._prev_leg_gain = math.nan
        self._leg_momentum_ratio = 1.0

    def _compute_exhausted(self) -> bool:
        if self._leg_count >= self._exhaust_leg:
            return True
        if (
            self._leg_count >= self._exhaust_mom_leg
            and math.isfinite(self._leg_momentum_ratio)
            and self._leg_momentum_ratio < self._exhaust_mom_ratio
        ):
            return True
        return False

    def step(
        self,
        series: OHLCVSeries,
        bar_idx: int,
        *,
        atr_val: float,
        prev_vah: float,
        prev_val: float,
        curr_vah: float,
        curr_val: float,
        direction: TrendDirection,
        segment_start_idx: int,
        gap_reset: bool = False,
        is_tradable: bool = True,
    ) -> StructureWaveSnapshot:
        """Advance state machine by one closed bar ``bar_idx``."""
        if gap_reset or not is_tradable:
            if gap_reset:
                self.reset()
            return self._snapshot(prev_vah, prev_val, curr_vah, curr_val, direction, gap_reset=gap_reset)

        high = float(series.high[bar_idx])
        low = float(series.low[bar_idx])
        close = float(series.close[bar_idx])
        eps = 1e-12

        # 1. Direction mismatch or invalidation resets active structure
        if self._phase is not WavePhase.IDLE:
            if direction != self._active_dir:
                self.reset()
            elif self._active_dir is TrendDirection.LONG and close < self._struct_low:
                self.reset()
            elif self._active_dir is TrendDirection.SHORT and close > self._struct_high:
                self.reset()

        # 2. IDLE -> IMPULSE on breakout beyond prev_vah (long) or prev_val (short)
        if self._phase is WavePhase.IDLE and math.isfinite(atr_val) and atr_val > 0.0:
            if direction is TrendDirection.LONG and math.isfinite(prev_vah) and close > prev_vah:
                self._cycle_id += 1
                self._active_dir = TrendDirection.LONG
                self._phase = WavePhase.IMPULSE
                self._leg_count = 1
                self._struct_low = _find_structural_anchor_long(
                    series,
                    bar_idx,
                    lookback_bars=self._struct_lookback,
                    fallback_bars=self._struct_fallback,
                    segment_start_idx=segment_start_idx,
                )
                self._struct_high = high
                self._extreme_price = high
                self._pullback_extreme = math.nan
                self._leg_start_price = self._struct_low
                self._prev_leg_gain = math.nan
                self._leg_momentum_ratio = 1.0
                return self._snapshot(prev_vah, prev_val, curr_vah, curr_val, direction, gap_reset=False)

            if direction is TrendDirection.SHORT and math.isfinite(prev_val) and close < prev_val:
                self._cycle_id += 1
                self._active_dir = TrendDirection.SHORT
                self._phase = WavePhase.IMPULSE
                self._leg_count = 1
                self._struct_high = _find_structural_anchor_short(
                    series,
                    bar_idx,
                    lookback_bars=self._struct_lookback,
                    fallback_bars=self._struct_fallback,
                    segment_start_idx=segment_start_idx,
                )
                self._struct_low = low
                self._extreme_price = low
                self._pullback_extreme = math.nan
                self._leg_start_price = self._struct_high
                self._prev_leg_gain = math.nan
                self._leg_momentum_ratio = 1.0
                return self._snapshot(prev_vah, prev_val, curr_vah, curr_val, direction, gap_reset=False)

        # 3. Active LONG transitions
        elif self._active_dir is TrendDirection.LONG and math.isfinite(atr_val) and atr_val > 0.0:
            if high > self._struct_high:
                self._struct_high = high
            if self._phase is WavePhase.IMPULSE:
                if high > self._extreme_price:
                    self._extreme_price = high
                    if math.isfinite(self._prev_leg_gain) and self._prev_leg_gain > eps:
                        curr_gain = max(0.0, (self._extreme_price - self._leg_start_price) / atr_val)
                        self._leg_momentum_ratio = curr_gain / self._prev_leg_gain
                if (self._extreme_price - close) >= self._k_atr * atr_val:
                    leg_gain = max(eps, (self._extreme_price - self._leg_start_price) / atr_val)
                    self._prev_leg_gain = leg_gain
                    self._phase = WavePhase.PULLBACK
                    self._pullback_extreme = low
            elif self._phase is WavePhase.PULLBACK:
                if low < self._pullback_extreme:
                    self._pullback_extreme = low
                if close > self._extreme_price:
                    self._leg_count += 1
                    self._struct_low = self._pullback_extreme
                    self._leg_start_price = self._pullback_extreme
                    self._extreme_price = high
                    if high > self._struct_high:
                        self._struct_high = high
                    curr_gain = max(0.0, (high - self._leg_start_price) / atr_val)
                    if math.isfinite(self._prev_leg_gain) and self._prev_leg_gain > eps:
                        self._leg_momentum_ratio = curr_gain / self._prev_leg_gain
                    self._phase = WavePhase.IMPULSE

        # 4. Active SHORT transitions (exact mirror)
        elif self._active_dir is TrendDirection.SHORT and math.isfinite(atr_val) and atr_val > 0.0:
            if low < self._struct_low:
                self._struct_low = low
            if self._phase is WavePhase.IMPULSE:
                if low < self._extreme_price:
                    self._extreme_price = low
                    if math.isfinite(self._prev_leg_gain) and self._prev_leg_gain > eps:
                        curr_gain = max(0.0, (self._leg_start_price - self._extreme_price) / atr_val)
                        self._leg_momentum_ratio = curr_gain / self._prev_leg_gain
                if (close - self._extreme_price) >= self._k_atr * atr_val:
                    leg_gain = max(eps, (self._leg_start_price - self._extreme_price) / atr_val)
                    self._prev_leg_gain = leg_gain
                    self._phase = WavePhase.PULLBACK
                    self._pullback_extreme = high
            elif self._phase is WavePhase.PULLBACK:
                if high > self._pullback_extreme:
                    self._pullback_extreme = high
                if close < self._extreme_price:
                    self._leg_count += 1
                    self._struct_high = self._pullback_extreme
                    self._leg_start_price = self._pullback_extreme
                    self._extreme_price = low
                    if low < self._struct_low:
                        self._struct_low = low
                    curr_gain = max(0.0, (self._leg_start_price - low) / atr_val)
                    if math.isfinite(self._prev_leg_gain) and self._prev_leg_gain > eps:
                        self._leg_momentum_ratio = curr_gain / self._prev_leg_gain
                    self._phase = WavePhase.IMPULSE

        return self._snapshot(prev_vah, prev_val, curr_vah, curr_val, direction, gap_reset=False)

    def _snapshot(
        self,
        prev_vah: float,
        prev_val: float,
        curr_vah: float,
        curr_val: float,
        direction: TrendDirection,
        *,
        gap_reset: bool,
    ) -> StructureWaveSnapshot:
        return StructureWaveSnapshot(
            prev_vah=prev_vah,
            prev_val=prev_val,
            curr_vah=curr_vah,
            curr_val=curr_val,
            direction=direction,
            struct_high=self._struct_high,
            struct_low=self._struct_low,
            wave_phase=self._phase,
            leg_count=self._leg_count,
            extreme_price=self._extreme_price,
            pullback_extreme=self._pullback_extreme,
            prev_leg_gain=self._prev_leg_gain,
            leg_momentum_ratio=self._leg_momentum_ratio,
            is_exhausted=self._compute_exhausted(),
            cycle_id=self._cycle_id,
            gap_reset=gap_reset,
        )


def compute_causal_structure_wave_series(
    series: OHLCVSeries,
    atr_values: np.ndarray,
    config: ExpectancyStrategyConfig,
    *,
    tradable_mask: np.ndarray | None = None,
) -> list[StructureWaveSnapshot]:
    """Run Value Area tracker and Wave State Machine strictly causally over ``series``."""
    va_tracker = CausalValueAreaTracker(config)
    wave_sm = CausalWaveStateMachine(config)
    bar_ms = int(series.timeframe_minutes) * MINUTE_MS
    out: list[StructureWaveSnapshot] = []
    segment_start = 0

    for t in range(len(series)):
        gap_reset = t > 0 and int(series.ts[t] - series.ts[t - 1]) > bar_ms
        if gap_reset:
            va_tracker.reset_on_gap()
            segment_start = t
        is_tradable = True if tradable_mask is None else bool(tradable_mask[t])

        prev_vah, prev_val, curr_vah, curr_val, direction = va_tracker.step(
            int(series.ts[t]),
            float(series.high[t]),
            float(series.low[t]),
            float(series.close[t]),
            float(series.volume[t]),
            is_tradable=is_tradable,
        )
        snap = wave_sm.step(
            series,
            t,
            atr_val=float(atr_values[t]),
            prev_vah=prev_vah,
            prev_val=prev_val,
            curr_vah=curr_vah,
            curr_val=curr_val,
            direction=direction,
            segment_start_idx=segment_start,
            gap_reset=gap_reset,
            is_tradable=is_tradable,
        )
        out.append(snap)
    return out


def build_causal_feature_trace(
    series: OHLCVSeries,
    config: ExpectancyStrategyConfig,
    *,
    tradable_mask: np.ndarray | None = None,
) -> dict[int, dict[str, float]]:
    """Build timestamp-keyed causal feature map directly compatible with ``check_truncation_invariance``."""
    atr_arr, regimes = compute_causal_regime_series(series, config, tradable_mask=tradable_mask)
    waves = compute_causal_structure_wave_series(series, atr_arr, config, tradable_mask=tradable_mask)

    trace: dict[int, dict[str, float]] = {}
    for t in range(len(series)):
        r = regimes[t]
        w = waves[t]
        trace[int(series.ts[t])] = {
            "atr": float(r.atr),
            "atr_percentile": float(r.atr_percentile),
            "regime_age": float(r.regime_age),
            "changepoint_prob": float(r.changepoint_prob),
            "prev_vah": float(w.prev_vah),
            "prev_val": float(w.prev_val),
            "curr_vah": float(w.curr_vah),
            "curr_val": float(w.curr_val),
            "direction_code": _DIRECTION_CODE[w.direction],
            "struct_high": float(w.struct_high),
            "struct_low": float(w.struct_low),
            "wave_phase_code": _WAVE_PHASE_CODE[w.wave_phase],
            "leg_count": float(w.leg_count),
            "leg_momentum_ratio": float(w.leg_momentum_ratio),
            "is_exhausted": 1.0 if w.is_exhausted else 0.0,
        }
    return trace


__all__ = [
    "CausalValueAreaTracker",
    "CausalWaveStateMachine",
    "StructureWaveSnapshot",
    "TrendDirection",
    "WavePhase",
    "build_causal_feature_trace",
    "compute_causal_structure_wave_series",
]
