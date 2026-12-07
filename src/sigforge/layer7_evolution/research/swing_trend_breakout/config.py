"""Immutable configuration contracts for the Swing Trend Breakout exploratory research engine.

Pure exploratory research configuration (``ENGINE = "swing_trend_breakout/1"``,
``stat_kind = "EXPLORATORY"``, ``authorizes_orders = False``). Reuses Binance USDT-M
perpetual venue constraints and execution cost contracts without touching live execution
or frozen modules. Never imports ``application`` or ``layer5_execution``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from sigforge.core.canonical_json import canonical_json
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    DEFAULT_BINANCE_PERP_CONSTRAINTS,
    DEFAULT_CORE_SYMBOLS,
    DEFAULT_EX_BTC_SYMBOLS,
    ExecutionCostConfig,
    PerpetualVenueConstraint,
    PortfolioRiskPolicy,
    resolve_venue_constraint,
)

ENGINE = "swing_trend_breakout/1"
KIND = "swing_trend_breakout"


class ExitMode(StrEnum):
    """Preset exit modes for subtraction-refactor controlled comparison (zero grid search)."""

    TRAILING_PURE = "trailing_pure"
    PARTIAL_BE_TRAILING = "partial_be_trailing"
    FIXED_RR2_CONTROL = "fixed_rr2_control"


class BreakoutVolumeFilter(StrEnum):
    """Entry volume confirmation toggle (contracting volume permanently removed)."""

    NONE = "none"
    EXPANDING = "expanding"


class DirectionMode(StrEnum):
    """Directional side filter for long/short attribution diagnostics."""

    BOTH = "both"
    LONG_ONLY = "long_only"


@dataclass(frozen=True)
class SwingBreakoutConfig:
    """Frozen configuration for the minimal 4H-signal / 1H-execution trend breakout engine."""

    # Universe & dual-clock timeframes
    symbols: tuple[str, ...] = DEFAULT_CORE_SYMBOLS
    signal_timeframe_minutes: int = 240
    execution_timeframe_minutes: int = 60

    # Core 4 strategy parameters (subtraction refactor: no BOCPD, wave SM, VA, or Kelly)
    trend_ema_len: int = 50
    breakout_len: int = 20
    atr_period: int = 14
    stop_atr_mult: float = 1.5
    trail_atr_mult: float = 2.5

    # Entry & exit mode switches (preset study matrix only)
    volume_filter: BreakoutVolumeFilter = BreakoutVolumeFilter.NONE
    volume_sma_window: int = 20
    direction_mode: DirectionMode = DirectionMode.BOTH
    exit_mode: ExitMode = ExitMode.TRAILING_PURE
    partial_tp_r: float = 1.5
    partial_tp_fraction: float = 0.50
    fixed_tp_rr: float = 2.0

    # Stop width guardrail & isolated leverage linkage
    min_stop_pct: float = 0.015
    max_stop_pct: float = 0.045
    max_leverage: int = 15
    leverage_safety_factor: float = 0.45

    # Fixed 1R sizing, portfolio concurrency/risk locks & post-loss cooldown
    initial_equity: float = 10_000.0
    risk_per_trade_pct: float = 0.02
    max_concurrent_positions: int = 3
    portfolio_risk_cap: float = 0.05
    portfolio_risk_policy: PortfolioRiskPolicy = PortfolioRiskPolicy.SCALE_DOWN
    cooldown_4h_bars: int = 6

    # Dual-track drawdown reporting vs hard circuit breaker
    max_account_drawdown_pct: float = 0.20
    enforce_drawdown_halt: bool = False

    # Cost model (1x base, 2x stress)
    cost: ExecutionCostConfig = field(default_factory=ExecutionCostConfig)

    # Bootstrap & deterministic seed
    bootstrap_block_size: int = 5
    bootstrap_n_boot: int = 500
    seed: int = 42

    def __post_init__(self) -> None:
        norm_syms = tuple(str(s).strip().upper() for s in self.symbols if str(s).strip())
        if not norm_syms:
            raise ValueError("symbols must contain at least one contract")
        object.__setattr__(self, "symbols", norm_syms)
        if self.execution_timeframe_minutes != 60 or self.signal_timeframe_minutes != 240:
            raise ValueError("dual-clock architecture requires execution_timeframe_minutes=60 and signal_timeframe_minutes=240")
        if self.trend_ema_len < 2 or self.breakout_len < 2 or self.atr_period < 2 or self.volume_sma_window < 2:
            raise ValueError("trend_ema_len, breakout_len, atr_period, volume_sma_window must be >= 2")
        if self.stop_atr_mult <= 0.0 or self.trail_atr_mult <= 0.0:
            raise ValueError("stop_atr_mult and trail_atr_mult must be positive")
        if self.partial_tp_r <= 0.0 or not (0.0 < self.partial_tp_fraction < 1.0):
            raise ValueError("partial_tp_r > 0 and partial_tp_fraction in (0, 1) required")
        if self.fixed_tp_rr <= 0.0:
            raise ValueError("fixed_tp_rr must be > 0")
        if self.min_stop_pct <= 0.0 or self.max_stop_pct <= self.min_stop_pct:
            raise ValueError("must satisfy 0 < min_stop_pct < max_stop_pct")
        if self.max_leverage < 1 or not (0.05 <= self.leverage_safety_factor <= 0.90):
            raise ValueError("max_leverage >= 1 and leverage_safety_factor in [0.05, 0.90] required")
        if self.initial_equity <= 0.0:
            raise ValueError("initial_equity must be > 0")
        if not (0.0 < self.risk_per_trade_pct <= 0.25):
            raise ValueError("risk_per_trade_pct must be in (0, 0.25]")
        if self.max_concurrent_positions < 1 or not (0.0 < self.portfolio_risk_cap <= 1.0):
            raise ValueError("max_concurrent_positions >= 1 and portfolio_risk_cap in (0, 1] required")
        if self.cooldown_4h_bars < 0:
            raise ValueError("cooldown_4h_bars must be >= 0")
        if not (0.01 <= self.max_account_drawdown_pct <= 1.0):
            raise ValueError("max_account_drawdown_pct must be in [0.01, 1.0]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": ENGINE,
            "kind": KIND,
            "symbols": list(self.symbols),
            "signal_timeframe_minutes": int(self.signal_timeframe_minutes),
            "execution_timeframe_minutes": int(self.execution_timeframe_minutes),
            "trend_ema_len": int(self.trend_ema_len),
            "breakout_len": int(self.breakout_len),
            "atr_period": int(self.atr_period),
            "stop_atr_mult": float(self.stop_atr_mult),
            "trail_atr_mult": float(self.trail_atr_mult),
            "volume_filter": str(self.volume_filter),
            "volume_sma_window": int(self.volume_sma_window),
            "direction_mode": str(self.direction_mode),
            "exit_mode": str(self.exit_mode),
            "partial_tp_r": float(self.partial_tp_r),
            "partial_tp_fraction": float(self.partial_tp_fraction),
            "fixed_tp_rr": float(self.fixed_tp_rr),
            "min_stop_pct": float(self.min_stop_pct),
            "max_stop_pct": float(self.max_stop_pct),
            "max_leverage": int(self.max_leverage),
            "leverage_safety_factor": float(self.leverage_safety_factor),
            "initial_equity": float(self.initial_equity),
            "risk_per_trade_pct": float(self.risk_per_trade_pct),
            "max_concurrent_positions": int(self.max_concurrent_positions),
            "portfolio_risk_cap": float(self.portfolio_risk_cap),
            "portfolio_risk_policy": str(self.portfolio_risk_policy),
            "cooldown_4h_bars": int(self.cooldown_4h_bars),
            "max_account_drawdown_pct": float(self.max_account_drawdown_pct),
            "enforce_drawdown_halt": bool(self.enforce_drawdown_halt),
            "cost": self.cost.to_dict(),
            "bootstrap_block_size": int(self.bootstrap_block_size),
            "bootstrap_n_boot": int(self.bootstrap_n_boot),
            "seed": int(self.seed),
        }

    def spec_sha256(self) -> str:
        return hashlib.sha256(canonical_json(self.to_dict()).encode("utf-8")).hexdigest()


def load_config_yaml(
    path: Path | str,
) -> tuple[SwingBreakoutConfig, dict[str, PerpetualVenueConstraint], dict[str, Any]]:
    """Load frozen SwingBreakoutConfig, venue constraints, and study metadata from YAML."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError(f"YAML config must be a mapping: {path}")

    strat = dict(raw.get("strategy") or {})
    cost_raw = dict(strat.pop("cost", None) or raw.get("cost") or {})
    cost_cfg = ExecutionCostConfig(**cost_raw)

    if "symbols" in strat:
        strat["symbols"] = tuple(strat["symbols"])
    if "volume_filter" in strat:
        strat["volume_filter"] = BreakoutVolumeFilter(str(strat["volume_filter"]))
    if "direction_mode" in strat:
        strat["direction_mode"] = DirectionMode(str(strat["direction_mode"]))
    if "exit_mode" in strat:
        strat["exit_mode"] = ExitMode(str(strat["exit_mode"]))
    if "portfolio_risk_policy" in strat:
        strat["portfolio_risk_policy"] = PortfolioRiskPolicy(str(strat["portfolio_risk_policy"]))

    cfg = SwingBreakoutConfig(**strat, cost=cost_cfg)

    constraints: dict[str, PerpetualVenueConstraint] = dict(DEFAULT_BINANCE_PERP_CONSTRAINTS)
    for sym, entry in (raw.get("venue_constraints") or {}).items():
        if isinstance(entry, Mapping):
            norm_sym = str(sym).strip().upper()
            constraints[norm_sym] = PerpetualVenueConstraint(symbol=norm_sym, **entry)

    study_meta = dict(raw.get("study") or {})
    return cfg, constraints, study_meta


__all__ = [
    "BreakoutVolumeFilter",
    "DEFAULT_BINANCE_PERP_CONSTRAINTS",
    "DEFAULT_CORE_SYMBOLS",
    "DEFAULT_EX_BTC_SYMBOLS",
    "DirectionMode",
    "ENGINE",
    "ExecutionCostConfig",
    "ExitMode",
    "KIND",
    "PerpetualVenueConstraint",
    "PortfolioRiskPolicy",
    "SwingBreakoutConfig",
    "load_config_yaml",
    "resolve_venue_constraint",
]
