"""Universal composable multi-timeframe declarative strategy engine.

Allows users (or AI hypothesis compilers) to express arbitrary intraday trading rules in pure JSON
or safe vector expressions across ANY registered TradingView indicator in ``sigforge.indicators.catalog``
without modifying backend or frontend code:
- Multi-timeframe indicator slots (1m..1d) aligned causally onto the execution clock
- Built-in causal MACD/RSI divergence detectors & HTF OHLCV references
- Composable AND/OR structured rules AND AST-verified arithmetic/boolean expressions (never uses ``eval``)
- Flexible entry execution modes: ``market``, ``atr_breakout``, ``pullback_pct``, ``dynamic_fib_zone``
- Flexible risk & exit modes: ``atr`` / ``pct`` / ``swing_hl`` stops, ``rr`` / ``atr`` / ``pct`` / ``none`` targets,
  breakeven shifts, opposite-signal flatten, cooldowns, and max-holding bars.
"""
from __future__ import annotations

import ast
import math
import operator
import re
from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np

from sigforge.indicators import (
    OHLCVSeries,
    align_higher_timeframe,
    atr,
    crossover,
    crossunder,
    ema,
    macd,
    resample_ohlcv,
    rsi,
    sma,
)
from sigforge.indicators.catalog import get_indicator
from sigforge.indicators.volume_structure import detect_divergences
from sigforge.layer7_evolution.research.intraday_backtest import (
    EngineStepOrders,
    InstrumentSpec,
    IntradayStrategy,
    PendingOrder,
    StrategyContext,
    round_to_tick,
)

GENERIC_COMBINE_MODES = ("all", "any")
GENERIC_DIRECTIONS = ("both", "long_only", "short_only")
GENERIC_ENTRY_MODES = ("market", "atr_breakout", "pullback_pct", "dynamic_fib_zone")
GENERIC_STOP_MODES = ("atr", "pct", "swing_hl")
GENERIC_TP_MODES = ("rr", "atr", "pct", "none")
RULE_OPS = (
    ">",
    "<",
    ">=",
    "<=",
    "==",
    "!=",
    "cross_above",
    "cross_below",
    "rising",
    "falling",
    "pct_above",
    "pct_below",
    "expr",
)
_ALIAS_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
_RESERVED_ENV_KEYS = frozenset(
    {
        "open",
        "high",
        "low",
        "close",
        "volume",
        "hl2",
        "hlc3",
        "ohlc4",
        "prev_open",
        "prev_high",
        "prev_low",
        "prev_close",
        "prev_volume",
        "atr",
        "ml_signal",
    }
)


def _default_indicators() -> list[dict[str, Any]]:
    return [
        {"alias": "ema_fast", "tf": 5, "name": "ema", "params": {"length": 20, "source": "close"}, "output": "value"},
        {"alias": "ema_slow", "tf": 5, "name": "ema", "params": {"length": 50, "source": "close"}, "output": "value"},
        {"alias": "rsi_exec", "tf": 5, "name": "rsi", "params": {"length": 14, "source": "close"}, "output": "rsi"},
        {"alias": "st_htf", "tf": 60, "name": "supertrend", "params": {"factor": 3.0, "atr_period": 10}, "output": "direction"},
    ]


def _default_long_rules() -> list[dict[str, Any]]:
    return [
        {"left": "ema_fast", "op": "cross_above", "right": "ema_slow", "offset_atr": 0.0, "offset_pct": 0.0},
        {"left": "st_htf", "op": ">", "right": 0.0, "offset_atr": 0.0, "offset_pct": 0.0},
        {"left": "rsi_exec", "op": "<", "right": 70.0, "offset_atr": 0.0, "offset_pct": 0.0},
    ]


def _default_short_rules() -> list[dict[str, Any]]:
    return [
        {"left": "ema_fast", "op": "cross_below", "right": "ema_slow", "offset_atr": 0.0, "offset_pct": 0.0},
        {"left": "st_htf", "op": "<", "right": 0.0, "offset_atr": 0.0, "offset_pct": 0.0},
        {"left": "rsi_exec", "op": ">", "right": 30.0, "offset_atr": 0.0, "offset_pct": 0.0},
    ]


def _validate_indicators(items: Sequence[Mapping[str, Any]], exec_tf: int) -> list[dict[str, Any]]:
    if len(items) > 16:
        raise ValueError("at most 16 indicator slots allowed per spec")
    seen_aliases: set[str] = set()
    cleaned: list[dict[str, Any]] = []
    for raw in items:
        if not isinstance(raw, Mapping):
            raise ValueError(f"indicator entry must be an object, got {raw!r}")
        alias = str(raw.get("alias") or "").strip()
        if not _ALIAS_RE.fullmatch(alias):
            raise ValueError(f"invalid indicator alias {alias!r}; must match [A-Za-z_][A-Za-z0-9_]*")
        if alias in _RESERVED_ENV_KEYS or alias in seen_aliases:
            raise ValueError(f"indicator alias {alias!r} is reserved or duplicated")
        seen_aliases.add(alias)
        tf = int(raw.get("tf") or exec_tf)
        if tf < exec_tf or tf % exec_tf != 0:
            raise ValueError(f"indicator {alias}: tf ({tf}m) must be an integer multiple of exec_timeframe ({exec_tf}m)")
        name = str(raw.get("name") or "").strip()
        params = dict(raw.get("params") or {})
        if name == "price":
            out_name = str(raw.get("output") or "close")
            if out_name not in ("open", "high", "low", "close", "volume", "hl2", "hlc3", "ohlc4"):
                raise ValueError(f"indicator {alias} (price): unsupported output {out_name!r}")
        elif name in ("macd_divergence", "rsi_divergence"):
            out_name = str(raw.get("output") or "bullish")
            if out_name not in ("bullish", "bearish"):
                raise ValueError(f"indicator {alias} ({name}): output must be 'bullish' or 'bearish'")
        else:
            spec = get_indicator(name)
            valid_outs = [o.name for o in spec.outputs]
            out_name = str(raw.get("output") or (valid_outs[0] if valid_outs else "value"))
            if valid_outs and out_name not in valid_outs:
                raise ValueError(f"indicator {alias} ({name}): output {out_name!r} not in {valid_outs}")
        cleaned.append({"alias": alias, "tf": tf, "name": name, "params": params, "output": out_name})
    return cleaned


def _validate_rules(rules: Sequence[Mapping[str, Any]], label: str) -> list[dict[str, Any]]:
    if len(rules) > 16:
        raise ValueError(f"{label}: at most 16 rule clauses allowed")
    cleaned: list[dict[str, Any]] = []
    for r in rules:
        if not isinstance(r, Mapping):
            raise ValueError(f"{label}: rule must be an object, got {r!r}")
        op = str(r.get("op") or ">").strip()
        if op not in RULE_OPS:
            raise ValueError(f"{label}: unsupported op {op!r}; expected one of {RULE_OPS}")
        if op == "expr":
            expr_txt = str(r.get("expr") or r.get("left") or "").strip()
            if not expr_txt:
                raise ValueError(f"{label}: expr rule requires non-empty 'expr'")
            cleaned.append({"op": "expr", "expr": expr_txt})
            continue
        left = str(r.get("left") or "").strip()
        if not left:
            raise ValueError(f"{label}: rule missing 'left' operand")
        right_raw = r.get("right", 0.0)
        right: float | int | str
        if isinstance(right_raw, bool):
            right = float(right_raw)
        elif isinstance(right_raw, (int, float)):
            right = float(right_raw)
        else:
            s_val = str(right_raw).strip()
            try:
                right = float(s_val) if op not in ("rising", "falling") else int(float(s_val))
            except ValueError:
                right = s_val
        offset_atr = float(r.get("offset_atr", 0.0) or 0.0)
        offset_pct = float(r.get("offset_pct", 0.0) or 0.0)
        cleaned.append(
            {
                "left": left,
                "op": op,
                "right": right,
                "offset_atr": offset_atr,
                "offset_pct": offset_pct,
            }
        )
    return cleaned


def _shift(arr: np.ndarray, k: int = 1) -> np.ndarray:
    out = np.full(len(arr), np.nan, dtype=np.float64)
    if k == 0:
        return arr.astype(np.float64, copy=True)
    if k > 0 and k < len(arr):
        out[k:] = arr[:-k]
    return out


def _rolling_ext(arr: np.ndarray, n: int, *, mode: str) -> np.ndarray:
    n = max(1, int(n))
    out = np.full(len(arr), np.nan, dtype=np.float64)
    fn = np.nanmax if mode == "max" else np.nanmin
    for i in range(len(arr)):
        w = arr[max(0, i - n + 1) : i + 1]
        if np.any(np.isfinite(w)):
            out[i] = float(fn(w))
    return out


def _rolling_slope(arr: np.ndarray, lookback: int, *, rising: bool) -> np.ndarray:
    k = max(1, int(lookback))
    out = np.zeros(len(arr), dtype=bool)
    if len(arr) <= k:
        return out
    prev = _shift(arr, k)
    valid = np.isfinite(arr) & np.isfinite(prev)
    out = valid & (arr > prev if rising else arr < prev)
    return out


class SafeSeriesEvaluator:
    """AST-only vectorized arithmetic & boolean evaluator (never executes arbitrary Python)."""

    _BIN_OPS = {
        ast.Add: operator.add,
        ast.Sub: operator.sub,
        ast.Mult: operator.mul,
        ast.Div: operator.truediv,
        ast.Mod: operator.mod,
    }
    _CMP_OPS = {
        ast.Gt: operator.gt,
        ast.GtE: operator.ge,
        ast.Lt: operator.lt,
        ast.LtE: operator.le,
        ast.Eq: operator.eq,
        ast.NotEq: operator.ne,
    }

    def __init__(self, env: Mapping[str, np.ndarray], length: int) -> None:
        self.env = env
        self.length = length

    def _as_array(self, val: np.ndarray | float) -> np.ndarray:
        if isinstance(val, np.ndarray):
            return val.astype(np.float64, copy=False)
        return np.full(self.length, float(val), dtype=np.float64)

    def eval_series(self, expr: str) -> np.ndarray:
        tree = ast.parse(expr.strip(), mode="eval")
        res = self._eval_node(tree.body)
        return self._as_array(res)

    def eval_bool(self, expr: str) -> np.ndarray:
        tree = ast.parse(expr.strip(), mode="eval")
        res = self._eval_node(tree.body)
        if isinstance(res, bool):
            return np.full(self.length, res, dtype=bool)
        arr = self._as_array(res)
        return np.isfinite(arr) & (arr > 0)

    def _eval_node(self, node: ast.AST) -> Any:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, (int, float)) and not isinstance(node.value, bool):
                return float(node.value)
            raise ValueError(f"unsupported constant {node.value!r} in strategy expression")
        if isinstance(node, ast.Name):
            if node.id not in self.env:
                raise ValueError(f"unknown series/indicator alias {node.id!r} in strategy expression")
            return self.env[node.id]
        if isinstance(node, ast.UnaryOp):
            operand = self._eval_node(node.operand)
            if isinstance(node.op, ast.USub):
                return -operand
            if isinstance(node.op, ast.UAdd):
                return +operand
            if isinstance(node.op, ast.Not):
                arr = self._as_array(operand)
                return ~(np.isfinite(arr) & (arr > 0))
            raise ValueError(f"unsupported unary operator {type(node.op).__name__}")
        if isinstance(node, ast.BinOp):
            fn = self._BIN_OPS.get(type(node.op))
            if fn is None:
                raise ValueError(f"unsupported binary operator {type(node.op).__name__}")
            left = self._as_array(self._eval_node(node.left))
            right = self._as_array(self._eval_node(node.right))
            with np.errstate(divide="ignore", invalid="ignore"):
                res = fn(left, right)
            return np.where(np.isfinite(res), res, np.nan)
        if isinstance(node, ast.BoolOp):
            vals = [self._eval_node(v) for v in node.values]
            masks = [np.isfinite(self._as_array(v)) & (self._as_array(v) > 0) for v in vals]
            acc = masks[0]
            for m in masks[1:]:
                acc = (acc & m) if isinstance(node.op, ast.And) else (acc | m)
            return acc
        if isinstance(node, ast.Compare):
            left = self._as_array(self._eval_node(node.left))
            acc = np.ones(self.length, dtype=bool)
            cur = left
            for op_node, comp_node in zip(node.ops, node.comparators):
                fn = self._CMP_OPS.get(type(op_node))
                if fn is None:
                    raise ValueError(f"unsupported comparison {type(op_node).__name__}")
                nxt = self._as_array(self._eval_node(comp_node))
                valid = np.isfinite(cur) & np.isfinite(nxt)
                acc = acc & valid & fn(cur, nxt)
                cur = nxt
            return acc
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            fname = node.func.id
            args = [self._eval_node(a) for a in node.args]
            if fname == "abs" and len(args) == 1:
                return np.abs(self._as_array(args[0]))
            if fname == "min" and len(args) == 2:
                return np.fmin(self._as_array(args[0]), self._as_array(args[1]))
            if fname == "max" and len(args) == 2:
                return np.fmax(self._as_array(args[0]), self._as_array(args[1]))
            if fname in ("prev", "shift") and 1 <= len(args) <= 2:
                k = int(float(args[1])) if len(args) == 2 else 1
                if k < 0:
                    raise ValueError("shift lookback cannot be negative (no lookahead)")
                return _shift(self._as_array(args[0]), k)
            if fname == "cross_above" and len(args) == 2:
                return crossover(self._as_array(args[0]), self._as_array(args[1]))
            if fname == "cross_below" and len(args) == 2:
                return crossunder(self._as_array(args[0]), self._as_array(args[1]))
            if fname == "rising" and 1 <= len(args) <= 2:
                return _rolling_slope(self._as_array(args[0]), int(float(args[1])) if len(args) == 2 else 1, rising=True)
            if fname == "falling" and 1 <= len(args) <= 2:
                return _rolling_slope(self._as_array(args[0]), int(float(args[1])) if len(args) == 2 else 1, rising=False)
            if fname == "highest" and len(args) == 2:
                return _rolling_ext(self._as_array(args[0]), int(float(args[1])), mode="max")
            if fname == "lowest" and len(args) == 2:
                return _rolling_ext(self._as_array(args[0]), int(float(args[1])), mode="min")
            if fname == "sma" and len(args) == 2:
                return sma(self._as_array(args[0]), max(1, int(float(args[1]))))
            if fname == "ema" and len(args) == 2:
                return ema(self._as_array(args[0]), max(1, int(float(args[1]))))
            raise ValueError(f"unsupported function {fname!r} or bad arg count in strategy expression")
        raise ValueError(f"unsupported expression syntax node {type(node).__name__}")


@dataclass(frozen=True)
class GenericDeclarativeParams:
    exec_timeframe_minutes: int = 5
    trade_direction: str = "both"  # "both" | "long_only" | "short_only"
    combine_mode: str = "all"  # "all" | "any"
    atr_period: int = 14
    # Multi-timeframe indicators & causal rules (serialized as JSON lists of objects)
    indicators: tuple[dict[str, Any], ...] = field(default_factory=lambda: tuple(_default_indicators()))
    long_entry_rules: tuple[dict[str, Any], ...] = field(default_factory=lambda: tuple(_default_long_rules()))
    short_entry_rules: tuple[dict[str, Any], ...] = field(default_factory=lambda: tuple(_default_short_rules()))
    long_exit_rules: tuple[dict[str, Any], ...] = ()
    short_exit_rules: tuple[dict[str, Any], ...] = ()
    # Optional free-form safe vector boolean expressions (AND-combined with rules when non-empty)
    long_entry_expr: str = ""
    short_entry_expr: str = ""
    long_exit_expr: str = ""
    short_exit_expr: str = ""
    # Entry execution & dynamic zone options
    entry_order_mode: str = "market"  # "market" | "atr_breakout" | "pullback_pct" | "dynamic_fib_zone"
    trigger_mode: str = "trade"  # "trade" | "close"
    entry_offset_atr: float = 0.25
    entry_offset_pct: float = 0.2
    fib_ratio: float = 0.236
    order_expiry_bars: int = 12
    # Exits & risk controls
    stop_mode: str = "atr"  # "atr" | "pct" | "swing_hl"
    swing_lookback: int = 12
    stop_atr_mult: float = 1.5
    stop_pct: float = 1.0
    tp_mode: str = "rr"  # "rr" | "atr" | "pct" | "none"
    tp1_rr: float = 1.5
    tp2_rr: float = 3.0
    tp1_atr_mult: float = 2.0
    tp2_atr_mult: float = 4.0
    tp1_pct: float = 1.0
    tp2_pct: float = 2.0
    tp1_position_ratio: float = 0.5
    move_to_breakeven_on_tp1: bool = True
    exit_on_opposite_signal: bool = True
    cooldown_bars: int = 0
    max_hold_bars: int = 0
    # Optional causal OOS score from a trained Deep Sequence Model (DS-*) mapped onto ``ml_signal``
    sequence_model_id: str = ""

    def __post_init__(self) -> None:
        if self.exec_timeframe_minutes < 1:
            raise ValueError("exec_timeframe_minutes must be >= 1")
        if self.trade_direction not in GENERIC_DIRECTIONS:
            raise ValueError(f"trade_direction must be one of {GENERIC_DIRECTIONS}")
        if self.combine_mode not in GENERIC_COMBINE_MODES:
            raise ValueError(f"combine_mode must be one of {GENERIC_COMBINE_MODES}")
        if self.entry_order_mode not in GENERIC_ENTRY_MODES:
            raise ValueError(f"entry_order_mode must be one of {GENERIC_ENTRY_MODES}")
        if self.trigger_mode not in ("trade", "close"):
            raise ValueError("trigger_mode must be 'trade' or 'close'")
        if self.stop_mode not in GENERIC_STOP_MODES:
            raise ValueError(f"stop_mode must be one of {GENERIC_STOP_MODES}")
        if self.tp_mode not in GENERIC_TP_MODES:
            raise ValueError(f"tp_mode must be one of {GENERIC_TP_MODES}")
        if self.atr_period < 1 or self.swing_lookback < 2:
            raise ValueError("atr_period >= 1 and swing_lookback >= 2 required")
        if self.stop_atr_mult <= 0 or self.stop_pct <= 0:
            raise ValueError("stop multipliers/pct must be positive")
        if not (0.0 <= self.tp1_position_ratio <= 1.0):
            raise ValueError("tp1_position_ratio must be in [0, 1]")
        if not (0.05 <= self.fib_ratio <= 0.786):
            raise ValueError("fib_ratio must be in [0.05, 0.786]")
        if self.cooldown_bars < 0 or self.max_hold_bars < 0 or self.order_expiry_bars < 0:
            raise ValueError("cooldown_bars, max_hold_bars, and order_expiry_bars must be >= 0")

        norm_ind = tuple(_validate_indicators(self.indicators, self.exec_timeframe_minutes))
        norm_le = tuple(_validate_rules(self.long_entry_rules, "long_entry_rules"))
        norm_se = tuple(_validate_rules(self.short_entry_rules, "short_entry_rules"))
        norm_lx = tuple(_validate_rules(self.long_exit_rules, "long_exit_rules"))
        norm_sx = tuple(_validate_rules(self.short_exit_rules, "short_exit_rules"))
        object.__setattr__(self, "indicators", norm_ind)
        object.__setattr__(self, "long_entry_rules", norm_le)
        object.__setattr__(self, "short_entry_rules", norm_se)
        object.__setattr__(self, "long_exit_rules", norm_lx)
        object.__setattr__(self, "short_exit_rules", norm_sx)


def normalize_generic_params(raw_params: Mapping[str, Any] | None) -> dict[str, Any]:
    """Validate and return JSON-canonical dict for ``generic_strategy``."""
    defaults = asdict(GenericDeclarativeParams())
    supplied = dict(raw_params or {})
    unknown = set(supplied) - set(defaults)
    if unknown:
        raise ValueError(f"unknown parameters for generic_strategy: {sorted(unknown)}")
    defaults.update(supplied)
    # Scale default template indicator timeframes up only when the caller relied on defaults.
    if "indicators" not in supplied:
        exec_tf = max(1, int(defaults.get("exec_timeframe_minutes") or 5))
        scaled = []
        for ind in defaults["indicators"]:
            item = dict(ind)
            tf = int(item.get("tf") or exec_tf)
            if tf < exec_tf or tf % exec_tf != 0:
                item["tf"] = ((tf + exec_tf - 1) // exec_tf) * exec_tf
            scaled.append(item)
        defaults["indicators"] = scaled
    obj = GenericDeclarativeParams(**defaults)
    out = asdict(obj)
    for k in ("indicators", "long_entry_rules", "short_entry_rules", "long_exit_rules", "short_exit_rules"):
        out[k] = [dict(x) for x in out[k]]
    return out


class GenericDeclarativeStrategy(IntradayStrategy):
    """Causal multi-timeframe strategy driven 100% by user/AI declarative indicator & rule specs."""

    strategy_id = "generic_strategy"

    def __init__(self, params: GenericDeclarativeParams | None = None) -> None:
        self.params = params or GenericDeclarativeParams()
        self._atr: np.ndarray = np.array([], dtype=np.float64)
        self._highs: np.ndarray = np.array([], dtype=np.float64)
        self._lows: np.ndarray = np.array([], dtype=np.float64)
        self._long_entry: np.ndarray = np.array([], dtype=bool)
        self._short_entry: np.ndarray = np.array([], dtype=bool)
        self._long_exit: np.ndarray = np.array([], dtype=bool)
        self._short_exit: np.ndarray = np.array([], dtype=bool)
        self._last_exit_bar_by_side: dict[str, int] = {}
        self._seq: int = 0
        self._external_signals: dict[str, dict[int, float]] = {}

    def attach_external_signals(self, signals: Mapping[str, Mapping[int, float]]) -> None:
        """Bind precomputed causal external signals (e.g. OOS ``ml_signal``) keyed by epoch ms."""
        self._external_signals = {
            str(k): {int(ts): float(v) for ts, v in row.items()}
            for k, row in signals.items()
        }

    def _compute_slot(self, series: OHLCVSeries, slot: Mapping[str, Any], htf_cache: dict[int, OHLCVSeries]) -> np.ndarray:
        tf = int(slot["tf"])
        if tf not in htf_cache:
            if tf == series.timeframe_minutes:
                htf_cache[tf] = series
            elif getattr(self, "research_clock", None) == "phase2_single_contract":
                from sigforge.indicators.bar_integrity import strict_resample_ohlcv

                htf_cache[tf] = strict_resample_ohlcv(series, tf).series
            else:
                htf_cache[tf] = resample_ohlcv(series, tf)
        sub = htf_cache[tf]
        name = str(slot["name"])
        if getattr(self, "research_clock", None) == "phase2_single_contract":
            from sigforge.layer7_evolution.research.research_input_manifest import PHASE2_ADMITTED_INDICATORS

            if name not in PHASE2_ADMITTED_INDICATORS:
                raise ValueError(f"indicator {name} is not admitted on phase2_single_contract")
        if getattr(self, "research_clock", None) == "phase2_single_contract" and len(sub) == 0:
            return np.full(len(series), np.nan, dtype=np.float64)
        params = dict(slot.get("params") or {})
        output = str(slot["output"])

        if name == "price":
            if output == "hl2":
                arr = 0.5 * (sub.high + sub.low)
            elif output == "hlc3":
                arr = (sub.high + sub.low + sub.close) / 3.0
            elif output == "ohlc4":
                arr = 0.25 * (sub.open + sub.high + sub.low + sub.close)
            else:
                arr = getattr(sub, output)
        elif name in ("macd_divergence", "rsi_divergence"):
            left = int(params.get("pivot_left", 3))
            right = int(params.get("pivot_right", 3))
            if name == "macd_divergence":
                osc = macd(
                    sub.close,
                    int(params.get("fast", 12)),
                    int(params.get("slow", 26)),
                    int(params.get("signal", 9)),
                ).macd
            else:
                osc = rsi(sub.close, int(params.get("length", 14)))
            arr = np.zeros(len(sub), dtype=np.float64)
            for ev in detect_divergences(sub.high, sub.low, osc, side=output, left=left, right=right):
                if 0 <= ev.confirmed_index < len(sub):
                    arr[ev.confirmed_index] = 1.0
        else:
            res = get_indicator(name)
            outs = res.compute_fn(sub, {**{p.name: p.default for p in res.params}, **params})
            arr = outs[output]

        if tf == series.timeframe_minutes:
            return np.asarray(arr, dtype=np.float64)
        return align_higher_timeframe(series.close_ts, sub.close_ts, np.asarray(arr, dtype=np.float64))

    def _eval_rule_list(
        self,
        rules: Sequence[Mapping[str, Any]],
        extra_expr: str,
        ev: SafeSeriesEvaluator,
        atr_arr: np.ndarray,
        n: int,
        combine_mode: str,
    ) -> np.ndarray:
        masks: list[np.ndarray] = []
        for r in rules:
            op = r["op"]
            if op == "expr":
                masks.append(ev.eval_bool(str(r["expr"])))
                continue
            left = ev.eval_series(str(r["left"]))
            if op == "rising":
                look = int(float(r.get("right", 1) or 1))
                masks.append(_rolling_slope(left, look, rising=True))
                continue
            if op == "falling":
                look = int(float(r.get("right", 1) or 1))
                masks.append(_rolling_slope(left, look, rising=False))
                continue
            right_val = r["right"]
            if isinstance(right_val, (int, float)):
                right = np.full(n, float(right_val), dtype=np.float64)
            else:
                right = ev.eval_series(str(right_val))
            off_atr = float(r.get("offset_atr", 0.0) or 0.0)
            off_pct = float(r.get("offset_pct", 0.0) or 0.0)
            if off_atr != 0.0:
                right = right + off_atr * np.where(np.isfinite(atr_arr), atr_arr, 0.0)
            if off_pct != 0.0:
                right = right * (1.0 + off_pct / 100.0)
            valid = np.isfinite(left) & np.isfinite(right)
            if op == ">":
                masks.append(valid & (left > right))
            elif op == "<":
                masks.append(valid & (left < right))
            elif op == ">=":
                masks.append(valid & (left >= right))
            elif op == "<=":
                masks.append(valid & (left <= right))
            elif op == "==":
                masks.append(valid & np.isclose(left, right, rtol=1e-9, atol=1e-12))
            elif op == "!=":
                masks.append(valid & (~np.isclose(left, right, rtol=1e-9, atol=1e-12)))
            elif op == "cross_above":
                masks.append(crossover(left, right))
            elif op == "cross_below":
                masks.append(crossunder(left, right))
            elif op == "pct_above":
                masks.append(valid & (right > 0) & ((left / right - 1.0) * 100.0 >= off_pct))
            elif op == "pct_below":
                masks.append(valid & (right > 0) & ((1.0 - left / right) * 100.0 >= off_pct))

        if extra_expr.strip():
            masks.append(ev.eval_bool(extra_expr.strip()))

        if not masks:
            return np.zeros(n, dtype=bool)
        acc = masks[0].copy()
        for m in masks[1:]:
            acc = (acc & m) if combine_mode == "all" else (acc | m)
        return acc

    def prepare(self, series: OHLCVSeries, instrument: InstrumentSpec) -> None:
        p = self.params
        n = len(series)
        self._highs = series.high
        self._lows = series.low
        self._atr = atr(series.high, series.low, series.close, p.atr_period)

        env: dict[str, np.ndarray] = {
            "open": series.open,
            "high": series.high,
            "low": series.low,
            "close": series.close,
            "volume": series.volume,
            "hl2": 0.5 * (series.high + series.low),
            "hlc3": (series.high + series.low + series.close) / 3.0,
            "ohlc4": 0.25 * (series.open + series.high + series.low + series.close),
            "prev_open": _shift(series.open, 1),
            "prev_high": _shift(series.high, 1),
            "prev_low": _shift(series.low, 1),
            "prev_close": _shift(series.close, 1),
            "prev_volume": _shift(series.volume, 1),
            "atr": self._atr,
            "ml_signal": self._align_external(series.ts, "ml_signal"),
        }

        htf_cache: dict[int, OHLCVSeries] = {series.timeframe_minutes: series}
        for slot in p.indicators:
            env[slot["alias"]] = self._compute_slot(series, slot, htf_cache)

        ev = SafeSeriesEvaluator(env, n)
        self._long_entry = self._eval_rule_list(p.long_entry_rules, p.long_entry_expr, ev, self._atr, n, p.combine_mode)
        self._short_entry = self._eval_rule_list(p.short_entry_rules, p.short_entry_expr, ev, self._atr, n, p.combine_mode)
        self._long_exit = self._eval_rule_list(p.long_exit_rules, p.long_exit_expr, ev, self._atr, n, "any")
        self._short_exit = self._eval_rule_list(p.short_exit_rules, p.short_exit_expr, ev, self._atr, n, "any")
        self._last_exit_bar_by_side = {}
        self._seq = 0
        if getattr(self, "research_clock", None) == "phase2_single_contract":
            self._phase2_consumed_series = dict(htf_cache)

    def _align_external(self, ts: np.ndarray, key: str) -> np.ndarray:
        out = np.full(len(ts), np.nan, dtype=np.float64)
        mapping = self._external_signals.get(key)
        if not mapping:
            return out
        for i, stamp in enumerate(ts):
            val = mapping.get(int(stamp))
            if val is not None and math.isfinite(val):
                out[i] = float(val)
        return out

    def _entry_order_type_and_price(self, i: int, side: str, close: float, atr_val: float, tick: float) -> tuple[str, float]:
        p = self.params
        if p.entry_order_mode == "market":
            return "market", close
        sign = 1.0 if side == "long" else -1.0
        if p.entry_order_mode == "atr_breakout":
            trig = round_to_tick(close + sign * p.entry_offset_atr * atr_val, tick)
            return "trigger", trig
        if p.entry_order_mode == "pullback_pct":
            trig = round_to_tick(close * (1.0 - sign * (p.entry_offset_pct / 100.0)), tick)
            return "limit", trig
        # dynamic_fib_zone: adaptive retracement inside trailing swing window + ATR volatility tolerance
        start = max(0, i - p.swing_lookback + 1)
        sw_hi = float(np.nanmax(self._highs[start : i + 1]))
        sw_lo = float(np.nanmin(self._lows[start : i + 1]))
        span = max(sw_hi - sw_lo, atr_val, 2.0 * tick)
        # Widen tolerance smoothly under noisy swings (relates ATR to swing span instead of rigid pinpoint ratio)
        eff_ratio = float(np.clip(p.fib_ratio + p.entry_offset_atr * (atr_val / span) * 0.25, 0.08, 0.5))
        if side == "long":
            trig = round_to_tick(sw_lo + eff_ratio * span, tick)
        else:
            trig = round_to_tick(sw_hi - eff_ratio * span, tick)
        return "trigger", trig

    def _compute_sl_and_tps(
        self,
        i: int,
        side: str,
        entry: float,
        atr_val: float,
        tick: float,
    ) -> tuple[float, float | None, float | None]:
        p = self.params
        sign = 1.0 if side == "long" else -1.0
        if p.stop_mode == "pct":
            dist = max(entry * (p.stop_pct / 100.0), 2.0 * tick)
            sl = round_to_tick(entry - sign * dist, tick)
        elif p.stop_mode == "swing_hl":
            start = max(0, i - p.swing_lookback + 1)
            if side == "long":
                sw_lo = float(np.nanmin(self._lows[start : i + 1]))
                sl = round_to_tick(min(sw_lo - 0.2 * atr_val, entry - max(2.0 * tick, 0.5 * atr_val)), tick)
            else:
                sw_hi = float(np.nanmax(self._highs[start : i + 1]))
                sl = round_to_tick(max(sw_hi + 0.2 * atr_val, entry + max(2.0 * tick, 0.5 * atr_val)), tick)
        else:
            dist = max(p.stop_atr_mult * atr_val, 2.0 * tick)
            sl = round_to_tick(entry - sign * dist, tick)

        risk = max(abs(entry - sl), 2.0 * tick)
        if p.tp_mode == "none":
            return sl, None, None
        if p.tp_mode == "atr":
            tp1 = round_to_tick(entry + sign * p.tp1_atr_mult * atr_val, tick) if p.tp1_atr_mult > 0 else None
            tp2 = round_to_tick(entry + sign * p.tp2_atr_mult * atr_val, tick) if p.tp2_atr_mult > 0 else None
            return sl, tp1, tp2
        if p.tp_mode == "pct":
            tp1 = round_to_tick(entry * (1.0 + sign * p.tp1_pct / 100.0), tick) if p.tp1_pct > 0 else None
            tp2 = round_to_tick(entry * (1.0 + sign * p.tp2_pct / 100.0), tick) if p.tp2_pct > 0 else None
            return sl, tp1, tp2
        # rr mode
        tp1 = round_to_tick(entry + sign * p.tp1_rr * risk, tick) if p.tp1_rr > 0 else None
        tp2 = round_to_tick(entry + sign * p.tp2_rr * risk, tick) if p.tp2_rr > 0 else None
        return sl, tp1, tp2

    def on_bar(self, ctx: StrategyContext) -> EngineStepOrders | None:
        i = ctx.bar_index
        p = self.params
        if ctx.in_opening_blackout or ctx.daily.halted_reason is not None:
            return None

        long_hit = bool(self._long_entry[i]) if i < len(self._long_entry) else False
        short_hit = bool(self._short_entry[i]) if i < len(self._short_entry) else False
        long_exit_hit = bool(self._long_exit[i]) if i < len(self._long_exit) else False
        short_exit_hit = bool(self._short_exit[i]) if i < len(self._short_exit) else False

        if ctx.open_position is not None:
            pos = ctx.open_position
            if p.max_hold_bars > 0 and (i - pos.entry_bar) >= p.max_hold_bars:
                self._last_exit_bar_by_side[pos.side] = i
                return EngineStepOrders(close_position_reason="max_hold_bars_exit")
            if pos.side == "long" and long_exit_hit:
                self._last_exit_bar_by_side["long"] = i
                return EngineStepOrders(close_position_reason="custom_exit_rule")
            if pos.side == "short" and short_exit_hit:
                self._last_exit_bar_by_side["short"] = i
                return EngineStepOrders(close_position_reason="custom_exit_rule")
            if p.exit_on_opposite_signal:
                if pos.side == "long" and short_hit:
                    self._last_exit_bar_by_side["long"] = i
                    return EngineStepOrders(close_position_reason="signal_reverse_exit")
                if pos.side == "short" and long_hit:
                    self._last_exit_bar_by_side["short"] = i
                    return EngineStepOrders(close_position_reason="signal_reverse_exit")
            return None

        if ctx.pending_orders:
            return None

        atr_val = float(self._atr[i]) if i < len(self._atr) else np.nan
        if not (np.isfinite(atr_val) and atr_val > 0):
            return None

        side: str | None = None
        if p.trade_direction in ("both", "long_only") and long_hit:
            last = self._last_exit_bar_by_side.get("long")
            if last is None or (i - last) >= p.cooldown_bars:
                side = "long"
        if side is None and p.trade_direction in ("both", "short_only") and short_hit:
            last = self._last_exit_bar_by_side.get("short")
            if last is None or (i - last) >= p.cooldown_bars:
                side = "short"

        if side is None:
            return None

        tick = ctx.instrument.tick_size
        otype, trig = self._entry_order_type_and_price(i, side, ctx.close, atr_val, tick)
        sl, tp1, tp2 = self._compute_sl_and_tps(i, side, trig, atr_val, tick)
        if (side == "long" and trig <= sl + tick) or (side == "short" and trig >= sl - tick):
            return None

        self._seq += 1
        expires = (i + p.order_expiry_bars) if (otype != "market" and p.order_expiry_bars > 0) else None
        return EngineStepOrders(
            submit_orders=[
                PendingOrder(
                    order_id=f"gen_{side}_{self._seq}",
                    side=side,
                    order_type=otype,
                    trigger_price=trig,
                    trigger_mode=p.trigger_mode,
                    stop_loss=sl,
                    tp1_price=tp1,
                    tp2_price=tp2,
                    tp1_ratio=p.tp1_position_ratio,
                    move_to_breakeven_on_tp1=p.move_to_breakeven_on_tp1,
                    expires_at_bar=expires,
                    tag=f"generic:{p.entry_order_mode}_{side}",
                )
            ]
        )
