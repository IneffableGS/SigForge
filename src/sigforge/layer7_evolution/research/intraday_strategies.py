"""Generic registry of multi-timeframe intraday strategies powered by ``sigforge.indicators``."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from sigforge.indicators import (
    MINUTE_MS,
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
from sigforge.layer7_evolution.research.intraday_param_catalog import (
    CONFIGURABLE_SCHEMA,
    DIVERGENCE_SCHEMA,
    GENERIC_SCHEMA,
    MA_CROSS_SCHEMA,
    STRATEGY_VERSIONS,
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
        if self.rsi_period < 2 or self.atr_period < 1:
            raise ValueError("rsi_period >= 2 and atr_period >= 1 required")
        if self.stop_atr_mult <= 0 or self.tp1_atr_mult <= 0 or self.tp2_atr_mult <= 0:
            raise ValueError("ATR multipliers must be positive")
        if not (0.0 <= self.tp1_position_ratio <= 1.0):
            raise ValueError("tp1_position_ratio must be in [0, 1]")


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
    "dual_tsmom",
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
        elif p.signal_kind == "dual_tsmom":
            # First bar of agreement only. A flat horizon breaks agreement.
            step = p.exec_timeframe_minutes * MINUTE_MS
            if (series.timeframe_minutes != p.exec_timeframe_minutes or np.any(series.ts % step)
                    or np.any(np.diff(series.ts) != step)):
                raise ValueError("MOMENTUM_CLOCK")
            if not np.all(np.isfinite(c) & (c > 0)):
                raise ValueError("MOMENTUM_PRICE")
            fast, slow = p.fast_length, p.slow_length
            if any(type(k) is not int for k in (fast, slow)):
                raise ValueError("MOMENTUM_LOOKBACK")
            if n > slow:
                short_base = c[slow - fast:-fast]
                long_base = c[:-slow]
                up = c[slow:] > np.maximum(short_base, long_base)
                down = c[slow:] < np.minimum(short_base, long_base)
                bull[slow:] = up & ~np.r_[False, up[:-1]]
                bear[slow:] = down & ~np.r_[False, down[:-1]]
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


STRATEGY_METADATA: dict[str, dict[str, Any]] = {
    "generic_strategy": {
        "strategy_id": "generic_strategy",
        "version": STRATEGY_VERSIONS["generic_strategy"],
        "name": "通用自定义规则策略 (零代码多周期规则与表达式引擎)",
        "description": "任意组合 23+ 项 TradingView 指标、多周期因果对齐、背离与安全表达式规则，配合市价/ATR突破/回踩/动态Fib弹性带入场及任意止损止盈，无需修改任何代码。",
        "default_params": asdict(GenericDeclarativeParams()),
        "param_schema": GENERIC_SCHEMA,
    },
    "divergence_reversal": {
        "strategy_id": "divergence_reversal",
        "version": STRATEGY_VERSIONS["divergence_reversal"],
        "name": "大背离反转策略 (MACD Divergence + D1/H1 S/R + Fib/ATR)",
        "description": "多周期关键位置 + MACD(12,26,9)/RSI(14)/成交量背离 + 局部斐波那契/ATR动态触发与 H2/L2 重锚 + 大周期38.2%/66%止盈。",
        "default_params": asdict(DivergenceReversalParams()),
        "param_schema": DIVERGENCE_SCHEMA,
    },
    "configurable_ta_rule": {
        "strategy_id": "configurable_ta_rule",
        "version": STRATEGY_VERSIONS["configurable_ta_rule"],
        "name": "预设多周期指标策略模板 (Configurable MTF TA)",
        "description": "快捷组合 7 种信号模板（双窗口时序动量、MACD/RSI背离、均线交叉、RSI极值、布林回归、SuperTrend翻转）+ 高周期趋势过滤。",
        "default_params": asdict(ConfigurableTAParams()),
        "param_schema": CONFIGURABLE_SCHEMA,
    },
    "ma_crossover_intraday": {
        "strategy_id": "ma_crossover_intraday",
        "version": STRATEGY_VERSIONS["ma_crossover_intraday"],
        "name": "双均线趋势跟踪 (MA20/MA50 + RSI + ATR)",
        "description": "使用 TradingView EMA/SMA(20,50) 金叉死叉配合 RSI(14) 与 ATR(14) 止损止盈验证多策略通用架构。",
        "default_params": asdict(MACrossoverParams()),
        "param_schema": MA_CROSS_SCHEMA,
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
