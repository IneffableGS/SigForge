"""Divergence Reversal Strategy (§1–§13 complete implementation).

Implements the user's intraday trend-exhaustion reversal framework:
- Multi-timeframe separation: D1 & H1 strictly locate key S/R zones (swing H/L, prior H/L, Volume Profile POC/HVN,
  H1 ATR tolerance, user preset zones) and macro swing retracement targets (TP1 = 38.2%, TP2 = 66%).
- Divergence TF / Execution TF (1m or 5m): detects causal MACD (12,26,9) divergences over confirmed fractal
  pivots (``pivot_left`` / ``pivot_right``), optionally confirmed by RSI (14) and session-isolated volume
  (excluding premarket vs regular comparisons), plus optional extreme MACD hook & orderflow delta check.
- Local Fib 23.6% trigger entry (never front-running tops/bottoms):
  short = ``Fib_23.6% - tick_size``, long = ``Fib_23.6% + tick_size`` (supports ``trade`` or ``close`` triggers).
- Dynamic §6 order management: if an unfilled order sees price print a new higher high (short) or lower low (long),
  cancels the old order, re-anchors H2/L2 and local Fib, and only re-submits if MACD divergence remains valid.
- Stop placed 1 tick outside extreme (``H2 + tick_size`` / ``L2 - tick_size``); moves remaining stop to breakeven
  + transaction costs after configurable ``tp1_position_ratio`` partial exit at TP1.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from sigforge.indicators import (
    DivergenceEvent,
    OHLCVSeries,
    align_higher_timeframe,
    atr,
    fib_retracement,
    macd,
    pivothigh,
    pivotlow,
    resample_ohlcv,
    rsi,
    volume_profile,
)
from sigforge.indicators.series import MINUTE_MS
from sigforge.indicators.volume_structure import detect_divergences
from sigforge.layer7_evolution.research.intraday_backtest import (
    EngineStepOrders,
    InstrumentSpec,
    IntradayStrategy,
    PendingOrder,
    StrategyContext,
    round_to_tick,
)


@dataclass(frozen=True)
class DivergenceReversalParams:
    # Timeframes
    exec_timeframe_minutes: int = 5
    divergence_timeframe_minutes: int | None = None
    # Indicator settings (§2)
    macd_fast: int = 12
    macd_slow: int = 26
    macd_signal: int = 9
    rsi_period: int = 14
    rsi_overbought: float = 70.0
    rsi_oversold: float = 30.0
    require_rsi_extreme: bool = False
    # Swing & divergence structure (§4, §8, §13 #1, #2)
    pivot_left: int = 3
    pivot_right: int = 3
    min_bars_between: int = 6
    max_bars_between: int = 48
    max_divergence_minutes: int = 360
    # S/R localization on D1 & H1 (§4A, §13 #4)
    sr_lookback_h1: int = 72
    sr_lookback_d1: int = 10
    sr_swing_left: int = 3
    sr_swing_right: int = 3
    atr_period: int = 14
    atr_tolerance_mult: float = 0.75
    enable_volume_profile_sr: bool = True
    vp_lookback_h1: int = 120
    preset_resistance_zones: tuple[tuple[float, float], ...] = ()
    preset_support_zones: tuple[tuple[float, float], ...] = ()
    # Fibonacci entry & macro targets (§5, §7, §8, §13 #6, #7)
    fib_entry_ratio: float = 0.236
    fib_entry_mode: str = "fixed"  # "fixed" | "atr_adaptive"
    fib_atr_scale: float = 0.0
    fib_tp1_ratio: float = 0.382
    fib_tp2_ratio: float = 0.66
    major_swing_lookback_h1: int = 120
    tp1_position_ratio: float = 0.5
    move_to_breakeven_on_tp1: bool = True
    trigger_mode: str = "trade"  # "trade" | "close"
    trade_direction: str = "both"  # "both" | "long_only" | "short_only"
    order_expiry_bars: int = 24
    allow_same_direction_reentry: bool = False
    reentry_cooldown_bars: int = 24
    # Tiered & extreme sizing (§9)
    tier_multipliers: tuple[float, float, float] = (1.0, 2.0, 3.0)
    enable_extreme_signal_size: bool = False
    extreme_signal_position: float = 10.0
    # Optional orderflow filter (§4C, §13 #11)
    enable_orderflow_confirm: bool = False
    require_orderflow_confirm: bool = False
    orderflow_delta_threshold: float = 0.0

    def __post_init__(self) -> None:
        if self.exec_timeframe_minutes < 1:
            raise ValueError("exec_timeframe_minutes must be >= 1")
        if self.trigger_mode not in ("trade", "close"):
            raise ValueError("trigger_mode must be 'trade' or 'close'")
        if self.fib_entry_mode not in ("fixed", "atr_adaptive"):
            raise ValueError("fib_entry_mode must be 'fixed' or 'atr_adaptive'")
        if self.trade_direction not in ("both", "long_only", "short_only"):
            raise ValueError("trade_direction must be 'both', 'long_only', or 'short_only'")
        if not (0.01 <= self.fib_entry_ratio <= 0.786):
            raise ValueError("fib_entry_ratio must be in [0.01, 0.786]")
        if not (0.05 <= self.fib_tp1_ratio <= 1.0):
            raise ValueError("fib_tp1_ratio must be in [0.05, 1.0]")
        if not (0.1 <= self.fib_tp2_ratio <= 2.618) or self.fib_tp2_ratio <= self.fib_tp1_ratio:
            raise ValueError("fib_tp2_ratio must be in [0.1, 2.618] and strictly greater than fib_tp1_ratio")
        if self.major_swing_lookback_h1 < 1:
            raise ValueError("major_swing_lookback_h1 must be >= 1")
        if self.fib_atr_scale < 0:
            raise ValueError("fib_atr_scale must be >= 0")
        if not (0.0 <= self.tp1_position_ratio <= 1.0):
            raise ValueError("tp1_position_ratio must be in [0, 1]")
        if len(self.tier_multipliers) != 3 or min(self.tier_multipliers) <= 0:
            raise ValueError("tier_multipliers must contain 3 positive floats")
        if self.macd_fast < 1 or self.macd_slow <= self.macd_fast or self.macd_signal < 1:
            raise ValueError("must have 1 <= macd_fast < macd_slow and macd_signal >= 1")
        if self.rsi_period < 2 or not (0.0 < self.rsi_oversold < self.rsi_overbought < 100.0):
            raise ValueError("must have rsi_period >= 2 and 0 < rsi_oversold < rsi_overbought < 100")
        if (
            self.pivot_left < 1
            or self.pivot_right < 1
            or self.min_bars_between < 1
            or self.max_bars_between <= self.min_bars_between
            or self.max_divergence_minutes < 0
        ):
            raise ValueError("invalid swing pivot or divergence separation bounds")
        if (
            self.sr_lookback_h1 < 2
            or self.sr_lookback_d1 < 1
            or self.sr_swing_left < 1
            or self.sr_swing_right < 1
            or self.atr_period < 1
            or self.atr_tolerance_mult <= 0
            or self.vp_lookback_h1 < 12
        ):
            raise ValueError("invalid S/R lookback, ATR, or Volume Profile window bounds")
        if self.order_expiry_bars < 0 or self.reentry_cooldown_bars < 0 or self.extreme_signal_position <= 0:
            raise ValueError("order_expiry_bars, reentry_cooldown_bars >= 0 and extreme_signal_position > 0 required")
        if not (0.0 <= self.orderflow_delta_threshold <= 1.0):
            raise ValueError("orderflow_delta_threshold must be in [0, 1]")


class DivergenceReversalStrategy(IntradayStrategy):
    """Stateful causal implementation of the Divergence Reversal Strategy (§1–§13)."""

    strategy_id = "divergence_reversal"

    def __init__(self, params: DivergenceReversalParams | None = None) -> None:
        self.params = params or DivergenceReversalParams()
        self._instrument = InstrumentSpec()
        self._div_series: OHLCVSeries | None = None
        self._h1_series: OHLCVSeries | None = None
        self._d1_series: OHLCVSeries | None = None
        self._macd_line: np.ndarray = np.array([], dtype=np.float64)
        self._macd_signal: np.ndarray = np.array([], dtype=np.float64)
        self._rsi_vals: np.ndarray = np.array([], dtype=np.float64)
        self._h1_atr_exec: np.ndarray = np.array([], dtype=np.float64)
        self._bear_by_confirm: dict[int, DivergenceEvent] = {}
        self._bull_by_confirm: dict[int, DivergenceEvent] = {}
        self._h1_swing_highs: Any = None
        self._h1_swing_lows: Any = None
        self._d1_swing_highs: Any = None
        self._d1_swing_lows: Any = None
        self._vp_cache: dict[int, tuple[list[float], list[float]]] = {}
        self._last_entry_bar_by_side: dict[str, int] = {}
        self._used_confirm_keys: set[tuple[str, int]] = set()
        self._active_anchor: dict[str, Any] | None = None
        self._order_seq: int = 0

    def prepare(self, series: OHLCVSeries, instrument: InstrumentSpec) -> None:
        self._instrument = instrument
        p = self.params
        div_tf = p.divergence_timeframe_minutes or series.timeframe_minutes
        self._div_series = series if div_tf == series.timeframe_minutes else resample_ohlcv(series, div_tf)
        self._h1_series = resample_ohlcv(series, max(60, series.timeframe_minutes))
        self._d1_series = resample_ohlcv(series, max(1440, series.timeframe_minutes))

        div_s = self._div_series
        m_res = macd(div_s.close, p.macd_fast, p.macd_slow, p.macd_signal)
        self._macd_line = m_res.macd
        self._macd_signal = m_res.signal
        self._rsi_vals = rsi(div_s.close, p.rsi_period)

        max_dur_ms = p.max_divergence_minutes * MINUTE_MS if p.max_divergence_minutes > 0 else None
        bears = detect_divergences(
            div_s.high,
            div_s.low,
            self._macd_line,
            side="bearish",
            left=p.pivot_left,
            right=p.pivot_right,
            min_bars_between=p.min_bars_between,
            max_bars_between=p.max_bars_between,
            ts=div_s.ts,
            max_duration_ms=max_dur_ms,
        )
        bulls = detect_divergences(
            div_s.high,
            div_s.low,
            self._macd_line,
            side="bullish",
            left=p.pivot_left,
            right=p.pivot_right,
            min_bars_between=p.min_bars_between,
            max_bars_between=p.max_bars_between,
            ts=div_s.ts,
            max_duration_ms=max_dur_ms,
        )
        self._bear_by_confirm = {ev.confirmed_index: ev for ev in bears}
        self._bull_by_confirm = {ev.confirmed_index: ev for ev in bulls}

        h1 = self._h1_series
        d1 = self._d1_series
        h1_atr = atr(h1.high, h1.low, h1.close, p.atr_period)
        self._h1_atr_exec = align_higher_timeframe(series.close_ts, h1.close_ts, h1_atr)
        self._h1_swing_highs = pivothigh(h1.high, left=p.sr_swing_left, right=p.sr_swing_right)
        self._h1_swing_lows = pivotlow(h1.low, left=p.sr_swing_left, right=p.sr_swing_right)
        self._d1_swing_highs = pivothigh(d1.high, left=2, right=2)
        self._d1_swing_lows = pivotlow(d1.low, left=2, right=2)

        self._vp_cache.clear()
        self._last_entry_bar_by_side.clear()
        self._used_confirm_keys.clear()
        self._active_anchor = None
        self._order_seq = 0

    def _closed_h1_count(self, bar_close_ts: int) -> int:
        assert self._h1_series is not None
        return int(np.searchsorted(self._h1_series.close_ts, bar_close_ts, side="right"))

    def _closed_d1_count(self, bar_close_ts: int) -> int:
        assert self._d1_series is not None
        return int(np.searchsorted(self._d1_series.close_ts, bar_close_ts, side="right"))

    def _vp_levels(self, h1_closed: int) -> tuple[list[float], list[float]]:
        if h1_closed in self._vp_cache:
            return self._vp_cache[h1_closed]
        assert self._h1_series is not None
        if h1_closed < 12 or not self.params.enable_volume_profile_sr:
            res: tuple[list[float], list[float]] = ([], [])
            self._vp_cache[h1_closed] = res
            return res
        start = max(0, h1_closed - self.params.vp_lookback_h1)
        h1 = self._h1_series
        vp = volume_profile(
            h1.high[start:h1_closed],
            h1.low[start:h1_closed],
            h1.close[start:h1_closed],
            h1.volume[start:h1_closed],
            bins=24,
        )
        if vp is None:
            res = ([], [])
        else:
            res = ([vp.vah, vp.poc, *vp.hvn_levels], [vp.val, vp.poc, *vp.hvn_levels])
        self._vp_cache[h1_closed] = res
        return res

    def _sr_zone_match(self, *, side: str, price_hi: float, price_lo: float, bar_idx: int, bar_close_ts: int) -> str | None:
        """Check whether bar price sits inside a D1/H1 support (long) or resistance (short) region."""
        p = self.params
        h1 = self._h1_series
        d1 = self._d1_series
        assert h1 is not None and d1 is not None

        h1_cnt = self._closed_h1_count(bar_close_ts)
        d1_cnt = self._closed_d1_count(bar_close_ts)
        atr_val = float(self._h1_atr_exec[bar_idx]) if bar_idx < len(self._h1_atr_exec) and np.isfinite(self._h1_atr_exec[bar_idx]) else np.nan
        tol = float(atr_val * p.atr_tolerance_mult) if np.isfinite(atr_val) and atr_val > 0 else max(price_hi - price_lo, 4.0 * self._instrument.tick_size)

        # Check explicit user preset zones first.
        zones = p.preset_resistance_zones if side == "short" else p.preset_support_zones
        for z_lo, z_hi in zones:
            lo_b, hi_b = min(z_lo, z_hi) - 0.25 * tol, max(z_lo, z_hi) + 0.25 * tol
            if price_hi >= lo_b and price_lo <= hi_b:
                return "preset_zone"

        candidates: list[tuple[str, float]] = []
        if d1_cnt >= 1:
            start_d = max(0, d1_cnt - p.sr_lookback_d1)
            if side == "short":
                candidates.append(("D1_prev_high", float(d1.high[d1_cnt - 1])))
                candidates.append(("D1_range_high", float(np.max(d1.high[start_d:d1_cnt]))))
                if len(self._d1_swing_highs.values):
                    mask = self._d1_swing_highs.confirmed_indices < d1_cnt
                    for lvl in self._d1_swing_highs.values[mask][-3:]:
                        candidates.append(("D1_swing_high", float(lvl)))
            else:
                candidates.append(("D1_prev_low", float(d1.low[d1_cnt - 1])))
                candidates.append(("D1_range_low", float(np.min(d1.low[start_d:d1_cnt]))))
                if len(self._d1_swing_lows.values):
                    mask = self._d1_swing_lows.confirmed_indices < d1_cnt
                    for lvl in self._d1_swing_lows.values[mask][-3:]:
                        candidates.append(("D1_swing_low", float(lvl)))

        if h1_cnt >= 2:
            start_h = max(0, h1_cnt - p.sr_lookback_h1)
            if side == "short":
                candidates.append(("H1_range_high", float(np.max(h1.high[start_h:h1_cnt]))))
                if len(self._h1_swing_highs.values):
                    mask = self._h1_swing_highs.confirmed_indices < h1_cnt
                    for lvl in self._h1_swing_highs.values[mask][-4:]:
                        candidates.append(("H1_swing_high", float(lvl)))
                res_vp, _ = self._vp_levels(h1_cnt)
                for lvl in res_vp:
                    candidates.append(("VP_resistance", lvl))
            else:
                candidates.append(("H1_range_low", float(np.min(h1.low[start_h:h1_cnt]))))
                if len(self._h1_swing_lows.values):
                    mask = self._h1_swing_lows.confirmed_indices < h1_cnt
                    for lvl in self._h1_swing_lows.values[mask][-4:]:
                        candidates.append(("H1_swing_low", float(lvl)))
                _, sup_vp = self._vp_levels(h1_cnt)
                for lvl in sup_vp:
                    candidates.append(("VP_support", lvl))

        if not candidates:
            return None

        anchor_px = price_hi if side == "short" else price_lo
        for label, lvl in candidates:
            if abs(anchor_px - lvl) <= tol:
                return label
        return None

    def _macro_fib_targets(
        self,
        *,
        side: str,
        bar_close_ts: int,
        ref_extreme: float,
        trigger_price: float | None = None,
        between_val: float | None = None,
    ) -> tuple[float | None, float | None]:
        """Compute TP1 (38.2%) and TP2 (66%) over the causal D1/H1 major trend leg."""
        tp1, tp2, _ = self._resolve_macro_fib_targets(
            side=side,
            bar_close_ts=bar_close_ts,
            ref_extreme=ref_extreme,
            trigger_price=trigger_price,
            between_val=between_val,
        )
        return tp1, tp2

    def _resolve_macro_fib_targets(
        self,
        *,
        side: str,
        bar_close_ts: int,
        ref_extreme: float,
        trigger_price: float | None = None,
        between_val: float | None = None,
    ) -> tuple[float | None, float | None, str]:
        """Compute valid causal TP1 (38.2%) & TP2 (66%) targets with lower-high / higher-low cascade.

        If the 5-day (120h) H1 range extreme sits above a lower-high short entry (or below a
        higher-low long entry) such that 38.2% falls on the wrong side of ``trigger_price``,
        cascade through shorter causal H1 swings anchored to ``ref_extreme`` and finally the
        local divergence leg so TP1/TP2 never silently collapse to ``None``.
        """
        h1 = self._h1_series
        assert h1 is not None
        h1_cnt = self._closed_h1_count(bar_close_ts)
        tick = self._instrument.tick_size
        r1 = float(self.params.fib_tp1_ratio)
        r2 = float(self.params.fib_tp2_ratio)

        def _valid_pair(lo: float, hi: float) -> tuple[float | None, float | None, bool]:
            if hi <= lo + 4.0 * tick:
                return None, None, False
            if side == "short":
                lvls = fib_retracement(lo, hi, (r1, r2))
                c1 = round_to_tick(lvls[r1], tick)
                c2 = round_to_tick(lvls[r2], tick)
                if trigger_price is not None:
                    if c1 >= trigger_price:
                        return None, None, False
                    if c2 >= c1:
                        c2 = None
                return c1, c2, True
            lvls = fib_retracement(hi, lo, (r1, r2))
            c1 = round_to_tick(lvls[r1], tick)
            c2 = round_to_tick(lvls[r2], tick)
            if trigger_price is not None:
                if c1 <= trigger_price:
                    return None, None, False
                if c2 <= c1:
                    c2 = None
            return c1, c2, True

        if h1_cnt >= 1:
            base_lb = max(1, int(self.params.major_swing_lookback_h1))
            lookbacks: list[int] = []
            for cand in (base_lb, 72, 48, 24, 12):
                lb = min(h1_cnt, cand)
                if lb not in lookbacks:
                    lookbacks.append(lb)

            # 1) Full H1 window range (matches original major swing behavior when setup is near extreme)
            primary_lb = lookbacks[0]
            w0 = h1_cnt - primary_lb
            if side == "short":
                hi0 = max(float(np.max(h1.high[w0:h1_cnt])), ref_extreme)
                lo0 = float(np.min(h1.low[w0:h1_cnt]))
            else:
                hi0 = float(np.max(h1.high[w0:h1_cnt]))
                lo0 = min(float(np.min(h1.low[w0:h1_cnt])), ref_extreme)
            tp1, tp2, ok = _valid_pair(lo0, hi0)
            if ok:
                return tp1, tp2, f"h1_{primary_lb}h_range"

            # 2) Progressive cascade anchored at setup ref_extreme (handles lower-high / higher-low reversals)
            for lb in lookbacks:
                ws = h1_cnt - lb
                if side == "short":
                    lo = float(np.min(h1.low[ws:h1_cnt]))
                    hi = ref_extreme
                else:
                    hi = float(np.max(h1.high[ws:h1_cnt]))
                    lo = ref_extreme
                tp1, tp2, ok = _valid_pair(lo, hi)
                if ok:
                    return tp1, tp2, f"h1_{lb}h_anchored"

        # 3) Local divergence leg guarantees 38.2%/66% extend cleanly past the 23.6% entry trigger
        if between_val is not None:
            lo = min(between_val, ref_extreme)
            hi = max(between_val, ref_extreme)
            tp1, tp2, ok = _valid_pair(lo, hi)
            if ok:
                return tp1, tp2, "divergence_leg"

        return None, None, "none"

    def _evaluate_confirmations(
        self,
        *,
        side: str,
        idx1: int,
        idx2: int,
        div_series: OHLCVSeries,
        exec_session_1: str,
        exec_session_2: str,
    ) -> dict[str, Any]:
        """Compute RSI divergence, session-safe Volume divergence, extreme MACD hook, and orderflow check."""
        p = self.params
        rsi_div = False
        r1, r2 = float(self._rsi_vals[idx1]), float(self._rsi_vals[idx2])
        if np.isfinite(r1) and np.isfinite(r2):
            if side == "short":
                rsi_ok = r2 < r1 and (not p.require_rsi_extreme or r1 >= p.rsi_overbought)
            else:
                rsi_ok = r2 > r1 and (not p.require_rsi_extreme or r1 <= p.rsi_oversold)
            rsi_div = rsi_ok

        # §10 rule #5: never compare premarket volume directly against regular-session volume.
        vol_div = False
        if exec_session_1 == "regular" and exec_session_2 == "regular":
            v1, v2 = float(div_series.volume[idx1]), float(div_series.volume[idx2])
            if np.isfinite(v1) and np.isfinite(v2) and v1 > 0 and v2 < v1:
                vol_div = True

        # §9 Extreme signal: MACD fast line near signal cross then hooking sharply back.
        extreme_hook = False
        if idx2 >= 2 and np.isfinite(self._macd_signal[idx2]):
            m0 = float(self._macd_line[idx2 - 2])
            m1 = float(self._macd_line[idx2 - 1])
            m2 = float(self._macd_line[idx2])
            s2 = float(self._macd_signal[idx2])
            if np.isfinite(m0) and np.isfinite(m1) and np.isfinite(m2) and np.isfinite(s2):
                near_cross = abs(m1 - s2) <= max(1e-8, 0.25 * abs(s2))
                if side == "long":
                    extreme_hook = (m1 <= s2 and m2 > m1 and (m2 - m1) > abs(m1 - m0) and near_cross)
                else:
                    extreme_hook = (m1 >= s2 and m2 < m1 and (m1 - m2) > abs(m1 - m0) and near_cross)

        has_of_data = (
            div_series.taker_buy_volume is not None
            and idx2 < len(div_series.taker_buy_volume)
            and bool(np.isfinite(div_series.taker_buy_volume[idx2]))
        )
        orderflow_ok = True
        if p.enable_orderflow_confirm:
            if has_of_data:
                assert div_series.taker_buy_volume is not None
                tot_v = max(float(div_series.volume[idx2]), 1e-12)
                tbv = float(div_series.taker_buy_volume[idx2])
                delta_ratio = (2.0 * tbv - tot_v) / tot_v
                orderflow_ok = (
                    delta_ratio <= -p.orderflow_delta_threshold
                    if side == "short"
                    else delta_ratio >= p.orderflow_delta_threshold
                )
            elif p.require_orderflow_confirm:
                # Fail-closed: missing taker_buy_volume must not silently pass hard orderflow confirmation.
                orderflow_ok = False

        confirm_count = 1 + int(rsi_div) + int(vol_div)
        mult = float(p.tier_multipliers[confirm_count - 1])
        if p.enable_extreme_signal_size and extreme_hook:
            mult = float(p.extreme_signal_position)

        return {
            "rsi_divergence": rsi_div,
            "volume_divergence": vol_div,
            "extreme_hook": extreme_hook,
            "orderflow_confirmed": orderflow_ok,
            "orderflow_data_available": has_of_data,
            "confirm_count": confirm_count,
            "size_multiplier": mult,
        }

    def _build_order(
        self,
        *,
        side: str,
        anchor_1: float,
        between_val: float,
        anchor_2: float,
        idx1: int,
        idx2: int,
        zone_label: str,
        bar_idx: int,
        bar_close_ts: int,
        confs: dict[str, Any],
    ) -> PendingOrder | None:
        p = self.params
        tick = self._instrument.tick_size
        eff_ratio = float(p.fib_entry_ratio)
        if p.fib_entry_mode == "atr_adaptive" or p.fib_atr_scale > 0:
            leg_span = max(abs(anchor_2 - between_val), tick)
            atr_val = float(self._h1_atr_exec[bar_idx]) if bar_idx < len(self._h1_atr_exec) else 0.0
            if np.isfinite(atr_val) and atr_val > 0:
                scale = p.fib_atr_scale if p.fib_atr_scale > 0 else 0.25
                # Volatility-aware trigger band: blend fixed Fib with causal H1 ATR / swing span ratio.
                eff_ratio = float(np.clip(eff_ratio + scale * (atr_val / leg_span) * 0.2, 0.08, 0.5))
        if side == "short":
            if anchor_2 <= between_val + tick:
                return None
            fibs = fib_retracement(between_val, anchor_2, (eff_ratio,))
            trig = round_to_tick(fibs[eff_ratio] - tick, tick)
            stop = round_to_tick(anchor_2 + tick, tick)
            if trig >= stop - tick:
                return None
        else:
            if between_val <= anchor_2 + tick:
                return None
            fibs = fib_retracement(between_val, anchor_2, (eff_ratio,))
            trig = round_to_tick(fibs[eff_ratio] + tick, tick)
            stop = round_to_tick(anchor_2 - tick, tick)
            if trig <= stop + tick:
                return None

        tp1, tp2, tp_scope = self._resolve_macro_fib_targets(
            side=side,
            bar_close_ts=bar_close_ts,
            ref_extreme=anchor_2,
            trigger_price=trig,
            between_val=between_val,
        )

        self._order_seq += 1
        oid = f"div_{side}_{self._order_seq}"
        return PendingOrder(
            order_id=oid,
            side=side,
            trigger_price=trig,
            stop_loss=stop,
            order_type="trigger",
            trigger_mode=p.trigger_mode,
            tp1_price=tp1,
            tp2_price=tp2,
            tp1_ratio=p.tp1_position_ratio,
            move_to_breakeven_on_tp1=p.move_to_breakeven_on_tp1,
            size_multiplier=float(confs["size_multiplier"]),
            expires_at_bar=(bar_idx + p.order_expiry_bars) if p.order_expiry_bars > 0 else None,
            tag=f"{side}:{zone_label}",
            metadata={
                "zone_label": zone_label,
                "anchor_1": round(anchor_1, 6),
                "between_extreme": round(between_val, 6),
                "anchor_2": round(anchor_2, 6),
                "idx1": idx1,
                "idx2": idx2,
                "tp1_ratio": p.fib_tp1_ratio,
                "tp2_ratio": p.fib_tp2_ratio,
                "tp_anchor_scope": tp_scope,
                **confs,
            },
        )

    def _div_bar_index(self, bar_close_ts: int) -> int | None:
        assert self._div_series is not None
        idx = int(np.searchsorted(self._div_series.close_ts, bar_close_ts, side="right")) - 1
        return idx if idx >= 0 else None

    def _try_reanchor(self, ctx: StrategyContext, actions: EngineStepOrders) -> bool:
        """§6 dynamic rule: if pending order sees a new H2'/L2' before filling, cancel & re-evaluate divergence."""
        if not ctx.pending_orders or self._active_anchor is None:
            if not ctx.pending_orders:
                self._active_anchor = None
            return False
        ord_ = ctx.pending_orders[0]
        anchor = self._active_anchor
        side = anchor["side"]
        assert self._div_series is not None
        div_idx = self._div_bar_index(ctx.ts + ctx.series.timeframe_minutes * MINUTE_MS)
        if div_idx is None:
            return False

        broke_extreme = (ctx.high > anchor["anchor_2"]) if side == "short" else (ctx.low < anchor["anchor_2"])
        if not broke_extreme:
            return False

        actions.cancel_order_ids.append(ord_.order_id)
        self._active_anchor = None
        new_ext = ctx.high if side == "short" else ctx.low
        idx1 = int(anchor["idx1"])
        if div_idx - idx1 > self.params.max_bars_between:
            return True
        if self.params.max_divergence_minutes > 0:
            dur = int(self._div_series.ts[div_idx] - self._div_series.ts[idx1])
            if dur > self.params.max_divergence_minutes * MINUTE_MS:
                return True

        m1 = float(self._macd_line[idx1])
        m2 = float(self._macd_line[div_idx])
        if not (np.isfinite(m1) and np.isfinite(m2)):
            return True
        still_div = (new_ext > anchor["anchor_1"] and m2 < m1) if side == "short" else (new_ext < anchor["anchor_1"] and m2 > m1)
        if not still_div:
            return True

        new_between = (
            float(np.min(self._div_series.low[idx1 : div_idx + 1]))
            if side == "short"
            else float(np.max(self._div_series.high[idx1 : div_idx + 1]))
        )
        bar_close_ts = ctx.ts + ctx.series.timeframe_minutes * MINUTE_MS
        zone = self._sr_zone_match(
            side=side,
            price_hi=new_ext if side == "short" else ctx.high,
            price_lo=ctx.low if side == "short" else new_ext,
            bar_idx=ctx.bar_index,
            bar_close_ts=bar_close_ts,
        )
        if zone is None:
            return True

        sess1 = str(self._div_series.session[idx1]) if self._div_series.session is not None else "regular"
        sess2 = ctx.session
        confs = self._evaluate_confirmations(
            side=side,
            idx1=idx1,
            idx2=div_idx,
            div_series=self._div_series,
            exec_session_1=sess1,
            exec_session_2=sess2,
        )
        if self.params.require_orderflow_confirm and not confs["orderflow_confirmed"]:
            return True

        re_ord = self._build_order(
            side=side,
            anchor_1=anchor["anchor_1"],
            between_val=new_between,
            anchor_2=new_ext,
            idx1=idx1,
            idx2=div_idx,
            zone_label=zone,
            bar_idx=ctx.bar_index,
            bar_close_ts=bar_close_ts,
            confs=confs,
        )
        if re_ord is not None:
            actions.submit_orders.append(re_ord)
            self._active_anchor = {
                "side": side,
                "idx1": idx1,
                "idx2": div_idx,
                "anchor_1": anchor["anchor_1"],
                "anchor_2": new_ext,
                "between": new_between,
            }
        return True

    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        actions = EngineStepOrders()
        if ctx.open_position is not None:
            self._last_entry_bar_by_side[ctx.open_position.side] = ctx.open_position.entry_bar
            if self._active_anchor is not None:
                self._active_anchor = None
            return None

        if self._try_reanchor(ctx, actions):
            return actions

        if ctx.pending_orders or ctx.in_opening_blackout or ctx.daily.halted_reason is not None:
            return None

        assert self._div_series is not None
        bar_close_ts = ctx.ts + ctx.series.timeframe_minutes * MINUTE_MS
        div_idx = self._div_bar_index(bar_close_ts)
        if div_idx is None:
            return None

        p = self.params
        candidates: list[tuple[str, DivergenceEvent]] = []
        if p.trade_direction in ("both", "short_only") and div_idx in self._bear_by_confirm and ("bearish", div_idx) not in self._used_confirm_keys:
            candidates.append(("short", self._bear_by_confirm[div_idx]))
        if p.trade_direction in ("both", "long_only") and div_idx in self._bull_by_confirm and ("bullish", div_idx) not in self._used_confirm_keys:
            candidates.append(("long", self._bull_by_confirm[div_idx]))
        if not candidates:
            return None

        for side, ev in candidates:
            last_same = self._last_entry_bar_by_side.get(side)
            if not p.allow_same_direction_reentry and last_same is not None and (ctx.bar_index - last_same) < p.reentry_cooldown_bars:
                continue

            ev_key = ("bearish" if side == "short" else "bullish", div_idx)
            self._used_confirm_keys.add(ev_key)

            zone = self._sr_zone_match(
                side=side,
                price_hi=ev.curr_price if side == "short" else float(self._div_series.high[ev.curr_index]),
                price_lo=float(self._div_series.low[ev.curr_index]) if side == "short" else ev.curr_price,
                bar_idx=ctx.bar_index,
                bar_close_ts=bar_close_ts,
            )
            if zone is None:
                continue

            sess1 = str(self._div_series.session[ev.prev_index]) if self._div_series.session is not None else "regular"
            sess2 = str(self._div_series.session[ev.curr_index]) if self._div_series.session is not None else "regular"
            confs = self._evaluate_confirmations(
                side=side,
                idx1=ev.prev_index,
                idx2=ev.curr_index,
                div_series=self._div_series,
                exec_session_1=sess1,
                exec_session_2=sess2,
            )
            if p.require_orderflow_confirm and not confs["orderflow_confirmed"]:
                continue

            ord_ = self._build_order(
                side=side,
                anchor_1=ev.prev_price,
                between_val=ev.between_extreme,
                anchor_2=ev.curr_price,
                idx1=ev.prev_index,
                idx2=ev.curr_index,
                zone_label=zone,
                bar_idx=ctx.bar_index,
                bar_close_ts=bar_close_ts,
                confs=confs,
            )
            if ord_ is not None:
                actions.submit_orders.append(ord_)
                self._active_anchor = {
                    "side": side,
                    "idx1": ev.prev_index,
                    "idx2": ev.curr_index,
                    "anchor_1": ev.prev_price,
                    "anchor_2": ev.curr_price,
                    "between": ev.between_extreme,
                }
                return actions
        return None


def default_params_dict() -> dict[str, Any]:
    return asdict(DivergenceReversalParams())
