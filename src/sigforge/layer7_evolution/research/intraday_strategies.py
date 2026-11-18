"""Generic registry of multi-timeframe intraday strategies powered by ``sigforge.indicators``."""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np

from sigforge.indicators import OHLCVSeries, atr, crossover, crossunder, ema, rsi, sma
from sigforge.layer7_evolution.research.divergence_reversal_strategy import (
    DivergenceReversalParams,
    DivergenceReversalStrategy,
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


STRATEGY_METADATA: dict[str, dict[str, Any]] = {
    "divergence_reversal": {
        "strategy_id": "divergence_reversal",
        "name": "大背离反转策略 (MACD Divergence + D1/H1 S/R + Fib 23.6%)",
        "description": "多周期关键位置 + MACD(12,26,9)/RSI(14)/成交量背离 + 局部23.6%斐波那契突破触发与动态重锚 + 大周期38.2%/66%止盈。",
        "default_params": asdict(DivergenceReversalParams()),
    },
    "ma_crossover_intraday": {
        "strategy_id": "ma_crossover_intraday",
        "name": "双均线趋势跟踪 (MA20/MA50 + RSI + ATR)",
        "description": "使用 TradingView EMA/SMA(20,50) 金叉死叉配合 RSI(14) 与 ATR(14) 止损止盈验证多策略通用架构。",
        "default_params": asdict(MACrossoverParams()),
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
    if strategy_id == "divergence_reversal":
        norm["preset_resistance_zones"] = _coerce_tuple_zones(norm["preset_resistance_zones"])
        norm["preset_support_zones"] = _coerce_tuple_zones(norm["preset_support_zones"])
        norm["tier_multipliers"] = tuple(float(x) for x in norm["tier_multipliers"])
        return DivergenceReversalStrategy(DivergenceReversalParams(**norm))
    if strategy_id == "ma_crossover_intraday":
        return MACrossoverIntradayStrategy(MACrossoverParams(**norm))
    raise ValueError(f"unknown intraday strategy_id {strategy_id!r}")
