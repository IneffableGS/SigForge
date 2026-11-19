"""Generic registry of multi-timeframe intraday strategies powered by ``sigforge.indicators``."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from sigforge.indicators import (
    OHLCVSeries,
    align_higher_timeframe,
    atr,
    bb,
    crossover,
    crossunder,
    detect_divergences,
    ema,
    hma,
    macd,
    resample_ohlcv,
    rsi,
    sma,
    supertrend,
)
from sigforge.layer7_evolution.research.divergence_reversal_strategy import (
    DivergenceReversalParams,
    DivergenceReversalStrategy,
)
from sigforge.layer7_evolution.research.generic_intraday_strategy import (
    GenericDeclarativeParams,
    GenericDeclarativeStrategy,
    normalize_generic_params,
)
from sigforge.layer7_evolution.research.intraday_backtest import (
    EngineStepOrders,
    InstrumentSpec,
    IntradayStrategy,
    PendingOrder,
    StrategyContext,
    round_to_tick,
)


@dataclass(frozen=True)
class MACrossoverParams:
    exec_timeframe_minutes: int = 5
    ma_type: str = "ema"  # "ema" | "sma"
    fast_length: int = 20
    slow_length: int = 50
    rsi_period: int = 14
    rsi_long_min: float = 50.0
    rsi_short_max: float = 50.0
    atr_period: int = 14
    stop_atr_mult: float = 1.5
    tp1_atr_mult: float = 2.0
    tp2_atr_mult: float = 3.5
    tp1_position_ratio: float = 0.5
    allow_short: bool = True

    def __post_init__(self) -> None:
        if self.exec_timeframe_minutes < 1:
            raise ValueError("exec_timeframe_minutes must be >= 1")
        if self.ma_type not in ("ema", "sma"):
            raise ValueError("ma_type must be 'ema' or 'sma'")
        if self.fast_length < 1 or self.slow_length <= self.fast_length:
            raise ValueError("must have 1 <= fast_length < slow_length")
        if self.stop_atr_mult <= 0 or self.tp1_atr_mult <= 0 or self.tp2_atr_mult <= 0:
            raise ValueError("ATR multipliers must be positive")


class MACrossoverIntradayStrategy(IntradayStrategy):
    """Generic MA20/MA50 + RSI + ATR trend-following strategy using TradingView indicators."""

    strategy_id = "ma_crossover_intraday"

    def __init__(self, params: MACrossoverParams | None = None) -> None:
        self.params = params or MACrossoverParams()
        self._fast: np.ndarray = np.array([], dtype=np.float64)
        self._slow: np.ndarray = np.array([], dtype=np.float64)
        self._rsi: np.ndarray = np.array([], dtype=np.float64)
        self._atr: np.ndarray = np.array([], dtype=np.float64)
        self._bull_cross: np.ndarray = np.array([], dtype=bool)
        self._bear_cross: np.ndarray = np.array([], dtype=bool)
        self._seq: int = 0

    def prepare(self, series: OHLCVSeries, instrument: InstrumentSpec) -> None:
        p = self.params
        fn = ema if p.ma_type == "ema" else sma
        self._fast = fn(series.close, p.fast_length)
        self._slow = fn(series.close, p.slow_length)
        self._rsi = rsi(series.close, p.rsi_period)
        self._atr = atr(series.high, series.low, series.close, p.atr_period)
        self._bull_cross = crossover(self._fast, self._slow)
        self._bear_cross = crossunder(self._fast, self._slow)
        self._seq = 0

    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        i = ctx.bar_index
        p = self.params
        if ctx.in_opening_blackout or ctx.daily.halted_reason is not None:
            return None

        if ctx.open_position is not None:
            pos = ctx.open_position
            if pos.side == "long" and bool(self._bear_cross[i]):
                return EngineStepOrders(close_position_reason="signal_cross_exit")
            if pos.side == "short" and bool(self._bull_cross[i]):
                return EngineStepOrders(close_position_reason="signal_cross_exit")
            return None

        if ctx.pending_orders:
            return None

        a_val = float(self._atr[i]) if i < len(self._atr) else np.nan
        r_val = float(self._rsi[i]) if i < len(self._rsi) else np.nan
        if not (np.isfinite(a_val) and a_val > 0 and np.isfinite(r_val)):
            return None

        tick = ctx.instrument.tick_size
        if bool(self._bull_cross[i]) and r_val >= p.rsi_long_min:
            self._seq += 1
            entry_est = ctx.close
            sl = round_to_tick(entry_est - p.stop_atr_mult * a_val, tick)
            tp1 = round_to_tick(entry_est + p.tp1_atr_mult * a_val, tick)
            tp2 = round_to_tick(entry_est + p.tp2_atr_mult * a_val, tick)
            return EngineStepOrders(
                submit_orders=[
                    PendingOrder(
                        order_id=f"ma_long_{self._seq}",
                        side="long",
                        order_type="market",
                        trigger_price=entry_est,
                        stop_loss=sl,
                        tp1_price=tp1,
                        tp2_price=tp2,
                        tp1_ratio=p.tp1_position_ratio,
                        move_to_breakeven_on_tp1=True,
                        tag=f"{p.ma_type.upper()}{p.fast_length}/{p.slow_length}_long",
                    )
                ]
            )

        if p.allow_short and bool(self._bear_cross[i]) and r_val <= p.rsi_short_max:
            self._seq += 1
            entry_est = ctx.close
            sl = round_to_tick(entry_est + p.stop_atr_mult * a_val, tick)
            tp1 = round_to_tick(entry_est - p.tp1_atr_mult * a_val, tick)
            tp2 = round_to_tick(entry_est - p.tp2_atr_mult * a_val, tick)
            return EngineStepOrders(
                submit_orders=[
                    PendingOrder(
                        order_id=f"ma_short_{self._seq}",
                        side="short",
                        order_type="market",
                        trigger_price=entry_est,
                        stop_loss=sl,
                        tp1_price=tp1,
                        tp2_price=tp2,
                        tp1_ratio=p.tp1_position_ratio,
                        move_to_breakeven_on_tp1=True,
                        tag=f"{p.ma_type.upper()}{p.fast_length}/{p.slow_length}_short",
                    )
                ]
            )
        return None


CONFIGURABLE_SIGNAL_KINDS = (
    "macd_divergence",
    "rsi_divergence",
    "ma_cross",
    "rsi_extremes",
    "bb_reversion",
    "supertrend_flip",
)
CONFIGURABLE_HTF_MODES = ("none", "ema_trend", "supertrend")
CONFIGURABLE_DIRECTIONS = ("both", "long_only", "short_only")
CONFIGURABLE_STOP_MODES = ("atr", "swing")


@dataclass(frozen=True)
class ConfigurableTAParams:
    """Composable multi-timeframe rule template driven purely by ``sigforge.indicators``."""

    exec_timeframe_minutes: int = 5
    htf_timeframe_minutes: int = 60  # 0 or <= exec_tf disables HTF resampling
    htf_filter_mode: str = "ema_trend"  # "none" | "ema_trend" | "supertrend"
    htf_ema_length: int = 50
    signal_kind: str = "macd_divergence"
    trade_direction: str = "both"  # "both" | "long_only" | "short_only"
    ma_type: str = "ema"  # "ema" | "sma" | "hma"
    fast_length: int = 12
    slow_length: int = 26
    signal_length: int = 9
    rsi_period: int = 14
    rsi_oversold: float = 30.0
    rsi_overbought: float = 70.0
    bb_length: int = 20
    bb_std: float = 2.0
    supertrend_period: int = 10
    supertrend_mult: float = 3.0
    pivot_left: int = 3
    pivot_right: int = 2
    atr_period: int = 14
    stop_mode: str = "atr"  # "atr" | "swing"
    swing_lookback: int = 12
    stop_atr_mult: float = 1.5
    tp1_rr: float = 1.5
    tp2_rr: float = 3.0
    tp1_position_ratio: float = 0.5
    move_to_breakeven_on_tp1: bool = True
    exit_on_opposite_signal: bool = True

    def __post_init__(self) -> None:
        if self.exec_timeframe_minutes < 1:
            raise ValueError("exec_timeframe_minutes must be >= 1")
        if self.htf_filter_mode not in CONFIGURABLE_HTF_MODES:
            raise ValueError(f"htf_filter_mode must be one of {CONFIGURABLE_HTF_MODES}")
        if self.signal_kind not in CONFIGURABLE_SIGNAL_KINDS:
            raise ValueError(f"signal_kind must be one of {CONFIGURABLE_SIGNAL_KINDS}")
        if self.trade_direction not in CONFIGURABLE_DIRECTIONS:
            raise ValueError(f"trade_direction must be one of {CONFIGURABLE_DIRECTIONS}")
        if self.ma_type not in ("ema", "sma", "hma"):
            raise ValueError("ma_type must be 'ema', 'sma', or 'hma'")
        if self.stop_mode not in CONFIGURABLE_STOP_MODES:
            raise ValueError(f"stop_mode must be one of {CONFIGURABLE_STOP_MODES}")
        if self.fast_length < 1 or self.slow_length <= self.fast_length:
            raise ValueError("must have 1 <= fast_length < slow_length")
        if self.signal_length < 1 or self.rsi_period < 2 or self.bb_length < 2 or self.atr_period < 1:
            raise ValueError("indicator lengths must be positive (>= 2 for RSI/BB)")
        if not (0.0 < self.rsi_oversold < self.rsi_overbought < 100.0):
            raise ValueError("must have 0 < rsi_oversold < rsi_overbought < 100")
        if self.pivot_left < 1 or self.pivot_right < 1 or self.swing_lookback < 2:
            raise ValueError("pivot_left/pivot_right >= 1 and swing_lookback >= 2")
        if self.stop_atr_mult <= 0 or self.tp1_rr <= 0 or self.tp2_rr <= self.tp1_rr:
            raise ValueError("must have stop_atr_mult > 0 and 0 < tp1_rr < tp2_rr")
        if not (0.0 <= self.tp1_position_ratio <= 1.0):
            raise ValueError("tp1_position_ratio must be in [0, 1]")


class ConfigurableTAStrategy(IntradayStrategy):
    """General-purpose causal multi-timeframe TradingView indicator & rule strategy."""

    strategy_id = "configurable_ta_rule"

    def __init__(self, params: ConfigurableTAParams | None = None) -> None:
        self.params = params or ConfigurableTAParams()
        self._atr: np.ndarray = np.array([], dtype=np.float64)
        self._highs: np.ndarray = np.array([], dtype=np.float64)
        self._lows: np.ndarray = np.array([], dtype=np.float64)
        self._bull_signal: np.ndarray = np.array([], dtype=bool)
        self._bear_signal: np.ndarray = np.array([], dtype=bool)
        self._htf_bias: np.ndarray = np.array([], dtype=np.float64)  # +1 long ok, -1 short ok, 0 neutral
        self._seq: int = 0

    def prepare(self, series: OHLCVSeries, instrument: InstrumentSpec) -> None:
        p = self.params
        n = len(series)
        c, h, lo = series.close, series.high, series.low
        self._highs = h
        self._lows = lo
        self._atr = atr(h, lo, c, p.atr_period)
        bull = np.zeros(n, dtype=bool)
        bear = np.zeros(n, dtype=bool)

        if p.signal_kind == "macd_divergence":
            m = macd(c, p.fast_length, p.slow_length, p.signal_length)
            for ev in detect_divergences(h, lo, m.macd, side="bullish", left=p.pivot_left, right=p.pivot_right):
                if 0 <= ev.confirmed_index < n:
                    bull[ev.confirmed_index] = True
            for ev in detect_divergences(h, lo, m.macd, side="bearish", left=p.pivot_left, right=p.pivot_right):
                if 0 <= ev.confirmed_index < n:
                    bear[ev.confirmed_index] = True
        elif p.signal_kind == "rsi_divergence":
            r = rsi(c, p.rsi_period)
            for ev in detect_divergences(h, lo, r, side="bullish", left=p.pivot_left, right=p.pivot_right):
                if 0 <= ev.confirmed_index < n:
                    bull[ev.confirmed_index] = True
            for ev in detect_divergences(h, lo, r, side="bearish", left=p.pivot_left, right=p.pivot_right):
                if 0 <= ev.confirmed_index < n:
                    bear[ev.confirmed_index] = True
        elif p.signal_kind == "ma_cross":
            ma_fn = ema if p.ma_type == "ema" else (sma if p.ma_type == "sma" else hma)
            fast = ma_fn(c, p.fast_length)
            slow = ma_fn(c, p.slow_length)
            bull = crossover(fast, slow)
            bear = crossunder(fast, slow)
        elif p.signal_kind == "rsi_extremes":
            r = rsi(c, p.rsi_period)
            if n > 1:
                valid = np.isfinite(r[:-1]) & np.isfinite(r[1:])
                bull[1:] = valid & (r[:-1] < p.rsi_oversold) & (r[1:] >= p.rsi_oversold)
                bear[1:] = valid & (r[:-1] > p.rsi_overbought) & (r[1:] <= p.rsi_overbought)
        elif p.signal_kind == "bb_reversion":
            b = bb(c, p.bb_length, p.bb_std)
            if n > 1:
                valid = np.isfinite(b.lower[:-1]) & np.isfinite(b.lower[1:]) & np.isfinite(b.upper[:-1]) & np.isfinite(b.upper[1:])
                bull[1:] = valid & (c[:-1] <= b.lower[:-1]) & (c[1:] > b.lower[1:])
                bear[1:] = valid & (c[:-1] >= b.upper[:-1]) & (c[1:] < b.upper[1:])
        elif p.signal_kind == "supertrend_flip":
            st = supertrend(h, lo, c, p.supertrend_mult, p.supertrend_period)
            if n > 1:
                valid = np.isfinite(st.direction[:-1]) & np.isfinite(st.direction[1:])
                bull[1:] = valid & (st.direction[:-1] < 0) & (st.direction[1:] > 0)
                bear[1:] = valid & (st.direction[:-1] > 0) & (st.direction[1:] < 0)

        self._bull_signal = bull
        self._bear_signal = bear

        bias = np.zeros(n, dtype=np.float64)
        if p.htf_filter_mode != "none" and p.htf_timeframe_minutes > series.timeframe_minutes:
            htf_s = resample_ohlcv(series, p.htf_timeframe_minutes)
            if p.htf_filter_mode == "ema_trend":
                htf_ema = ema(htf_s.close, p.htf_ema_length)
                aligned_ema = align_higher_timeframe(series.close_ts, htf_s.close_ts, htf_ema)
                valid = np.isfinite(aligned_ema)
                bias[valid & (c > aligned_ema)] = 1.0
                bias[valid & (c < aligned_ema)] = -1.0
            elif p.htf_filter_mode == "supertrend":
                htf_st = supertrend(htf_s.high, htf_s.low, htf_s.close, p.supertrend_mult, p.supertrend_period)
                aligned_dir = align_higher_timeframe(series.close_ts, htf_s.close_ts, htf_st.direction)
                valid = np.isfinite(aligned_dir)
                bias[valid & (aligned_dir > 0)] = 1.0
                bias[valid & (aligned_dir < 0)] = -1.0
        self._htf_bias = bias
        self._seq = 0

    def _stop_distance_and_price(self, i: int, side: str, entry: float, atr_val: float, tick: float) -> tuple[float, float]:
        p = self.params
        if p.stop_mode == "swing":
            start = max(0, i - p.swing_lookback + 1)
            if side == "long":
                swing_low = float(np.nanmin(self._lows[start : i + 1]))
                raw_sl = min(swing_low - 0.25 * atr_val, entry - max(2 * tick, 0.5 * atr_val))
                sl = round_to_tick(raw_sl, tick)
                return sl, max(entry - sl, 2 * tick)
            swing_high = float(np.nanmax(self._highs[start : i + 1]))
            raw_sl = max(swing_high + 0.25 * atr_val, entry + max(2 * tick, 0.5 * atr_val))
            sl = round_to_tick(raw_sl, tick)
            return sl, max(sl - entry, 2 * tick)

        dist = max(p.stop_atr_mult * atr_val, 2 * tick)
        sl = round_to_tick(entry - dist if side == "long" else entry + dist, tick)
        actual_dist = max(abs(entry - sl), 2 * tick)
        return sl, actual_dist

    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        i = ctx.bar_index
        p = self.params
        if ctx.in_opening_blackout or ctx.daily.halted_reason is not None:
            return None

        bull_now = bool(self._bull_signal[i]) if i < len(self._bull_signal) else False
        bear_now = bool(self._bear_signal[i]) if i < len(self._bear_signal) else False

        if ctx.open_position is not None:
            if p.exit_on_opposite_signal:
                if ctx.open_position.side == "long" and bear_now:
                    return EngineStepOrders(close_position_reason="signal_reverse_exit")
                if ctx.open_position.side == "short" and bull_now:
                    return EngineStepOrders(close_position_reason="signal_reverse_exit")
            return None

        if ctx.pending_orders:
            return None

        atr_val = float(self._atr[i]) if i < len(self._atr) else np.nan
        if not (np.isfinite(atr_val) and atr_val > 0):
            return None

        bias = float(self._htf_bias[i]) if i < len(self._htf_bias) else 0.0
        htf_active = p.htf_filter_mode != "none" and p.htf_timeframe_minutes > p.exec_timeframe_minutes
        long_ok = p.trade_direction in ("both", "long_only") and bull_now and (not htf_active or bias > 0)
        short_ok = p.trade_direction in ("both", "short_only") and bear_now and (not htf_active or bias < 0)

        side: str | None = "long" if long_ok else ("short" if short_ok else None)
        if side is None:
            return None

        tick = ctx.instrument.tick_size
        entry = ctx.close
        sl, risk = self._stop_distance_and_price(i, side, entry, atr_val, tick)
        sign = 1.0 if side == "long" else -1.0
        tp1 = round_to_tick(entry + sign * p.tp1_rr * risk, tick)
        tp2 = round_to_tick(entry + sign * p.tp2_rr * risk, tick)
        self._seq += 1
        return EngineStepOrders(
            submit_orders=[
                PendingOrder(
                    order_id=f"ta_{side}_{self._seq}",
                    side=side,
                    order_type="market",
                    trigger_price=entry,
                    stop_loss=sl,
                    tp1_price=tp1,
                    tp2_price=tp2,
                    tp1_ratio=p.tp1_position_ratio,
                    move_to_breakeven_on_tp1=p.move_to_breakeven_on_tp1,
                    tag=f"{p.signal_kind}:{p.htf_filter_mode}_{side}",
                )
            ]
        )


_DIVERGENCE_SCHEMA: list[dict[str, Any]] = [
    {"key": "divergence_timeframe_minutes", "label": "背离确认周期 (分钟)", "group": "timeframe", "type": "select", "default": 5, "options": [{"value": 1, "label": "1m"}, {"value": 5, "label": "5m"}, {"value": 15, "label": "15m"}, {"value": 60, "label": "1h"}], "help": "必须 ≥ 执行周期，由执行周期合成"},
    {"key": "trade_direction", "label": "交易方向", "group": "signal", "type": "select", "default": "both", "options": [{"value": "both", "label": "多空双向"}, {"value": "long_only", "label": "只做多"}, {"value": "short_only", "label": "只做空"}]},
    {"key": "fib_entry_mode", "label": "入场触发基准", "group": "entry", "type": "select", "default": "fixed", "options": [{"value": "fixed", "label": "固定斐波那契比率"}, {"value": "atr_adaptive", "label": "波动率自适应动态带 (Fib+ATR)"}], "help": "固定 23.6% 易踏空时可改用 ATR 自适应带"},
    {"key": "fib_entry_ratio", "label": "局部回撤基准比例", "group": "entry", "type": "float", "default": 0.236, "min": 0.05, "max": 0.618, "step": 0.01},
    {"key": "fib_atr_scale", "label": "ATR 容差系数 (0=关闭)", "group": "entry", "type": "float", "default": 0.0, "min": 0.0, "max": 3.0, "step": 0.1},
    {"key": "trigger_mode", "label": "K线触发口径", "group": "entry", "type": "select", "default": "trade", "options": [{"value": "trade", "label": "盘中触及成交 (trade)"}, {"value": "close", "label": "收盘价确认 (close)"}]},
    {"key": "fib_tp1_ratio", "label": "TP1 大波段斐波那契止盈位", "group": "risk_exit", "type": "float", "default": 0.382, "min": 0.1, "max": 0.9, "step": 0.01, "help": "默认 38.2% (0.382)，到达后按 TP1 减仓比例平仓并移保本"},
    {"key": "fib_tp2_ratio", "label": "TP2 大波段斐波那契止盈位", "group": "risk_exit", "type": "float", "default": 0.66, "min": 0.2, "max": 1.618, "step": 0.01, "help": "默认 66% (0.66)，剩余仓位终极目标位"},
    {"key": "major_swing_lookback_h1", "label": "大波段止盈回看 H1 根数", "group": "risk_exit", "type": "int", "default": 120, "min": 12, "max": 720, "help": "默认 120 根 H1 (5 天)；若形成次高点/次低点结构则自动降级至更近因果波段，避免 TP 失效"},
    {"key": "tp1_position_ratio", "label": "TP1 减仓比例", "group": "risk_exit", "type": "float", "default": 0.5, "min": 0.0, "max": 1.0, "step": 0.1},
    {"key": "pivot_left", "label": "分形摆动左侧 K 线数", "group": "signal", "type": "int", "default": 3, "min": 1, "max": 20},
    {"key": "pivot_right", "label": "分形摆动右侧确认数", "group": "signal", "type": "int", "default": 3, "min": 1, "max": 20},
    {"key": "enable_volume_profile_sr", "label": "启用 H1 Volume Profile (POC/HVN) S/R", "group": "filter", "type": "bool", "default": True},
    {"key": "allow_same_direction_reentry", "label": "允许同方向连续重入", "group": "filter", "type": "bool", "default": False},
    {"key": "enable_extreme_signal_size", "label": "启用 MACD 钩头极强信号放大", "group": "signal", "type": "bool", "default": False},
    {"key": "extreme_signal_position", "label": "极端信号放大倍数", "group": "signal", "type": "float", "default": 10.0, "min": 1.0, "max": 50.0, "step": 1.0},
    {"key": "preset_resistance_zones", "label": "预设阻力区间 (可选)", "group": "filter", "type": "zones", "default": []},
    {"key": "preset_support_zones", "label": "预设支撑区间 (可选)", "group": "filter", "type": "zones", "default": []},
]

_GENERIC_SCHEMA: list[dict[str, Any]] = [
    {"key": "trade_direction", "label": "交易方向", "group": "signal", "type": "select", "default": "both", "options": [{"value": "both", "label": "多空双向"}, {"value": "long_only", "label": "仅做多"}, {"value": "short_only", "label": "仅做空"}]},
    {"key": "combine_mode", "label": "多规则逻辑组合", "group": "signal", "type": "select", "default": "all", "options": [{"value": "all", "label": "全部条件满足 (AND)"}, {"value": "any", "label": "任一条件触发 (OR)"}]},
    {"key": "entry_order_mode", "label": "入场挂单 / 触发模式", "group": "entry", "type": "select", "default": "market", "options": [{"value": "market", "label": "次根开盘市价单 (market)"}, {"value": "atr_breakout", "label": "ATR 动量突破单 (atr_breakout)"}, {"value": "pullback_pct", "label": "百分比回踩限价单 (pullback_pct)"}, {"value": "dynamic_fib_zone", "label": "动态摆动+ATR弹性触发带 (dynamic_fib_zone)"}]},
    {"key": "trigger_mode", "label": "触发确认模式", "group": "entry", "type": "select", "default": "trade", "options": [{"value": "trade", "label": "盘中触及 (trade)"}, {"value": "close", "label": "收盘确认 (close)"}]},
    {"key": "entry_offset_atr", "label": "触发 ATR 偏移倍数", "group": "entry", "type": "float", "default": 0.25, "min": 0.0, "max": 5.0, "step": 0.05},
    {"key": "entry_offset_pct", "label": "回踩挂单偏离 (%)", "group": "entry", "type": "float", "default": 0.2, "min": 0.0, "max": 5.0, "step": 0.05},
    {"key": "stop_mode", "label": "止损计算模式", "group": "risk_exit", "type": "select", "default": "atr", "options": [{"value": "atr", "label": "ATR 倍数止损"}, {"value": "pct", "label": "固定百分比止损"}, {"value": "swing_hl", "label": "前 N 根结构高低点止损"}]},
    {"key": "stop_atr_mult", "label": "ATR 止损倍数", "group": "risk_exit", "type": "float", "default": 1.5, "min": 0.2, "max": 10.0, "step": 0.1},
    {"key": "stop_pct", "label": "固定止损幅度 (%)", "group": "risk_exit", "type": "float", "default": 1.0, "min": 0.1, "max": 20.0, "step": 0.1},
    {"key": "swing_lookback", "label": "摆动结构回看 K 线数", "group": "risk_exit", "type": "int", "default": 12, "min": 2, "max": 200},
    {"key": "tp_mode", "label": "止盈目标模式", "group": "risk_exit", "type": "select", "default": "rr", "options": [{"value": "rr", "label": "盈亏比 R 倍数 (tp1_rr / tp2_rr)"}, {"value": "atr", "label": "ATR 倍数止盈"}, {"value": "pct", "label": "固定百分比止盈"}, {"value": "none", "label": "仅靠退出规则/反手平仓"}]},
    {"key": "tp1_rr", "label": "TP1 盈亏比 (R)", "group": "risk_exit", "type": "float", "default": 1.5, "min": 0.2, "max": 20.0, "step": 0.1},
    {"key": "tp2_rr", "label": "TP2 盈亏比 (R)", "group": "risk_exit", "type": "float", "default": 3.0, "min": 0.5, "max": 30.0, "step": 0.2},
    {"key": "tp1_position_ratio", "label": "TP1 平仓比例", "group": "risk_exit", "type": "float", "default": 0.5, "min": 0.0, "max": 1.0, "step": 0.1},
    {"key": "cooldown_bars", "label": "平仓后冷却 K 线数", "group": "risk_exit", "type": "int", "default": 0, "min": 0, "max": 500},
    {"key": "max_hold_bars", "label": "最长持仓 K 线数 (0=不限)", "group": "risk_exit", "type": "int", "default": 0, "min": 0, "max": 2000},
    {"key": "move_to_breakeven_on_tp1", "label": "TP1 触发后移保本 (+交易成本)", "group": "risk_exit", "type": "bool", "default": True},
    {"key": "exit_on_opposite_signal", "label": "反向入场信号时平仓", "group": "risk_exit", "type": "bool", "default": True},
    {"key": "indicators", "label": "多周期指标槽位与规则编辑器", "group": "rules", "type": "rule_builder", "default": []},
]

_CONFIGURABLE_SCHEMA: list[dict[str, Any]] = [
    {"key": "signal_kind", "label": "主触发信号", "group": "signal", "type": "select", "default": "macd_divergence", "options": [{"value": "macd_divergence", "label": "MACD 背离"}, {"value": "rsi_divergence", "label": "RSI 背离"}, {"value": "ma_cross", "label": "均线交叉"}, {"value": "rsi_extremes", "label": "RSI 极值回归"}, {"value": "bb_reversion", "label": "布林带回归"}, {"value": "supertrend_flip", "label": "SuperTrend 翻转"}]},
    {"key": "htf_filter_mode", "label": "高周期过滤", "group": "filter", "type": "select", "default": "ema_trend", "options": [{"value": "none", "label": "不过滤"}, {"value": "ema_trend", "label": "高周期 EMA 顺势"}, {"value": "supertrend", "label": "高周期 SuperTrend"}]},
    {"key": "htf_timeframe_minutes", "label": "高周期 (分钟)", "group": "filter", "type": "select", "default": 60, "options": [{"value": 60, "label": "1h"}, {"value": 240, "label": "4h"}, {"value": 1440, "label": "1d"}]},
    {"key": "trade_direction", "label": "交易方向", "group": "signal", "type": "select", "default": "both", "options": [{"value": "both", "label": "多空双向"}, {"value": "long_only", "label": "仅做多"}, {"value": "short_only", "label": "仅做空"}]},
    {"key": "ma_type", "label": "均线类型", "group": "signal", "type": "select", "default": "ema", "options": [{"value": "ema", "label": "EMA"}, {"value": "sma", "label": "SMA"}, {"value": "hma", "label": "HMA"}]},
    {"key": "fast_length", "label": "快线周期", "group": "signal", "type": "int", "default": 12, "min": 1, "max": 200},
    {"key": "slow_length", "label": "慢线周期", "group": "signal", "type": "int", "default": 26, "min": 2, "max": 500},
    {"key": "rsi_period", "label": "RSI 周期", "group": "signal", "type": "int", "default": 14, "min": 2, "max": 100},
    {"key": "rsi_oversold", "label": "RSI 超卖阈值", "group": "signal", "type": "float", "default": 30.0, "min": 5.0, "max": 49.0, "step": 1.0},
    {"key": "rsi_overbought", "label": "RSI 超买阈值", "group": "signal", "type": "float", "default": 70.0, "min": 51.0, "max": 95.0, "step": 1.0},
    {"key": "bb_length", "label": "布林带周期", "group": "signal", "type": "int", "default": 20, "min": 2, "max": 200},
    {"key": "bb_std", "label": "布林带标准差", "group": "signal", "type": "float", "default": 2.0, "min": 0.5, "max": 5.0, "step": 0.1},
    {"key": "supertrend_period", "label": "SuperTrend ATR 周期", "group": "signal", "type": "int", "default": 10, "min": 2, "max": 100},
    {"key": "supertrend_mult", "label": "SuperTrend 倍数", "group": "signal", "type": "float", "default": 3.0, "min": 0.5, "max": 10.0, "step": 0.1},
    {"key": "stop_mode", "label": "止损模式", "group": "risk_exit", "type": "select", "default": "atr", "options": [{"value": "atr", "label": "ATR 倍数"}, {"value": "swing", "label": "摆动高低点"}]},
    {"key": "stop_atr_mult", "label": "ATR 止损倍数", "group": "risk_exit", "type": "float", "default": 1.5, "min": 0.2, "max": 10.0, "step": 0.1},
    {"key": "tp1_rr", "label": "TP1 盈亏比 (R)", "group": "risk_exit", "type": "float", "default": 1.5, "min": 0.2, "max": 20.0, "step": 0.1},
    {"key": "tp2_rr", "label": "TP2 盈亏比 (R)", "group": "risk_exit", "type": "float", "default": 3.0, "min": 0.5, "max": 30.0, "step": 0.2},
    {"key": "move_to_breakeven_on_tp1", "label": "TP1 触发后移保本", "group": "risk_exit", "type": "bool", "default": True},
    {"key": "exit_on_opposite_signal", "label": "反向信号平仓", "group": "risk_exit", "type": "bool", "default": True},
]

_MA_CROSS_SCHEMA: list[dict[str, Any]] = [
    {"key": "ma_type", "label": "均线算法", "group": "signal", "type": "select", "default": "ema", "options": [{"value": "ema", "label": "EMA"}, {"value": "sma", "label": "SMA"}]},
    {"key": "fast_length", "label": "快线周期", "group": "signal", "type": "int", "default": 20, "min": 1, "max": 200},
    {"key": "slow_length", "label": "慢线周期", "group": "signal", "type": "int", "default": 50, "min": 2, "max": 500},
    {"key": "rsi_period", "label": "RSI 过滤周期", "group": "filter", "type": "int", "default": 14, "min": 2, "max": 100},
    {"key": "stop_atr_mult", "label": "ATR 止损倍数", "group": "risk_exit", "type": "float", "default": 2.0, "min": 0.2, "max": 10.0, "step": 0.1},
    {"key": "tp1_rr", "label": "TP1 盈亏比", "group": "risk_exit", "type": "float", "default": 1.5, "min": 0.2, "max": 20.0, "step": 0.1},
    {"key": "tp2_rr", "label": "TP2 盈亏比", "group": "risk_exit", "type": "float", "default": 3.0, "min": 0.5, "max": 30.0, "step": 0.2},
]

STRATEGY_METADATA: dict[str, dict[str, Any]] = {
    "generic_strategy": {
        "strategy_id": "generic_strategy",
        "name": "通用自定义规则策略 (零代码多周期规则与表达式引擎)",
        "description": "任意组合 23+ 项 TradingView 指标、多周期因果对齐、背离与安全表达式规则，配合市价/ATR突破/回踩/动态Fib弹性带入场及任意止损止盈，无需修改任何代码。",
        "default_params": asdict(GenericDeclarativeParams()),
        "param_schema": _GENERIC_SCHEMA,
    },
    "divergence_reversal": {
        "strategy_id": "divergence_reversal",
        "name": "大背离反转策略 (MACD Divergence + D1/H1 S/R + Fib/ATR)",
        "description": "多周期关键位置 + MACD(12,26,9)/RSI(14)/成交量背离 + 局部斐波那契/ATR动态触发与 H2/L2 重锚 + 大周期38.2%/66%止盈。",
        "default_params": asdict(DivergenceReversalParams()),
        "param_schema": _DIVERGENCE_SCHEMA,
    },
    "configurable_ta_rule": {
        "strategy_id": "configurable_ta_rule",
        "name": "预设多周期指标策略模板 (Configurable MTF TA)",
        "description": "快捷组合 6 种经典 TradingView 信号模板（MACD/RSI背离、均线交叉、RSI极值、布林回归、SuperTrend翻转）+ 高周期趋势过滤。",
        "default_params": asdict(ConfigurableTAParams()),
        "param_schema": _CONFIGURABLE_SCHEMA,
    },
    "ma_crossover_intraday": {
        "strategy_id": "ma_crossover_intraday",
        "name": "双均线趋势跟踪 (MA20/MA50 + RSI + ATR)",
        "description": "使用 TradingView EMA/SMA(20,50) 金叉死叉配合 RSI(14) 与 ATR(14) 止损止盈验证多策略通用架构。",
        "default_params": asdict(MACrossoverParams()),
        "param_schema": _MA_CROSS_SCHEMA,
    },
}


def _coerce_tuple_zones(raw: Any) -> tuple[tuple[float, float], ...]:
    if not raw:
        return ()
    out: list[tuple[float, float]] = []
    for item in raw:
        if isinstance(item, (list, tuple)) and len(item) == 2:
            out.append((float(item[0]), float(item[1])))
        else:
            raise ValueError(f"preset zone must be a 2-element [low, high] pair, got {item!r}")
    return tuple(out)


def normalize_strategy_params(strategy_id: str, raw_params: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate and normalize strategy parameters to JSON-serializable canonical dict."""
    supplied = dict(raw_params or {})
    if strategy_id == "generic_strategy":
        return normalize_generic_params(supplied)
    if strategy_id == "divergence_reversal":
        unknown = set(supplied) - set(asdict(DivergenceReversalParams()))
        if unknown:
            raise ValueError(f"unknown parameters for {strategy_id}: {sorted(unknown)}")
        defaults = asdict(DivergenceReversalParams())
        defaults.update(supplied)
        defaults["preset_resistance_zones"] = _coerce_tuple_zones(defaults["preset_resistance_zones"])
        defaults["preset_support_zones"] = _coerce_tuple_zones(defaults["preset_support_zones"])
        mults = defaults["tier_multipliers"]
        if not isinstance(mults, (list, tuple)) or len(mults) != 3:
            raise ValueError("tier_multipliers must be a 3-element sequence")
        defaults["tier_multipliers"] = tuple(float(x) for x in mults)
        obj = DivergenceReversalParams(**defaults)
        out = asdict(obj)
        out["preset_resistance_zones"] = [list(z) for z in obj.preset_resistance_zones]
        out["preset_support_zones"] = [list(z) for z in obj.preset_support_zones]
        out["tier_multipliers"] = list(obj.tier_multipliers)
        return out
    if strategy_id == "configurable_ta_rule":
        unknown = set(supplied) - set(asdict(ConfigurableTAParams()))
        if unknown:
            raise ValueError(f"unknown parameters for {strategy_id}: {sorted(unknown)}")
        defaults = asdict(ConfigurableTAParams())
        defaults.update(supplied)
        obj = ConfigurableTAParams(**defaults)
        return asdict(obj)
    if strategy_id == "ma_crossover_intraday":
        unknown = set(supplied) - set(asdict(MACrossoverParams()))
        if unknown:
            raise ValueError(f"unknown parameters for {strategy_id}: {sorted(unknown)}")
        defaults = asdict(MACrossoverParams())
        defaults.update(supplied)
        obj = MACrossoverParams(**defaults)
        return asdict(obj)
    raise ValueError(f"unknown intraday strategy_id {strategy_id!r}; expected one of {tuple(STRATEGY_METADATA)}")


def build_strategy(strategy_id: str, params: Mapping[str, Any] | None = None) -> IntradayStrategy:
    """Instantiate a registered ``IntradayStrategy`` from validated parameters."""
    norm = normalize_strategy_params(strategy_id, params)
    if strategy_id == "generic_strategy":
        return GenericDeclarativeStrategy(GenericDeclarativeParams(**norm))
    if strategy_id == "divergence_reversal":
        norm["preset_resistance_zones"] = _coerce_tuple_zones(norm["preset_resistance_zones"])
        norm["preset_support_zones"] = _coerce_tuple_zones(norm["preset_support_zones"])
        norm["tier_multipliers"] = tuple(float(x) for x in norm["tier_multipliers"])
        return DivergenceReversalStrategy(DivergenceReversalParams(**norm))
    if strategy_id == "configurable_ta_rule":
        return ConfigurableTAStrategy(ConfigurableTAParams(**norm))
    if strategy_id == "ma_crossover_intraday":
        return MACrossoverIntradayStrategy(MACrossoverParams(**norm))
    raise ValueError(f"unknown intraday strategy_id {strategy_id!r}")
