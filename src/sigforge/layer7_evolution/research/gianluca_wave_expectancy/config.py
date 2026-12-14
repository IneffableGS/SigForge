"""Immutable configuration contracts and Binance perpetual constraints for Gianluca Wave Expectancy.

Pure exploratory research configuration (``ENGINE = "gianluca_wave_expectancy/1"``,
``stat_kind = "EXPLORATORY"``, ``authorizes_orders = False``). Never imports
``application`` or ``layer5_execution``.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from enum import StrEnum
from pathlib import Path
from typing import Any

import yaml

from sigforge.core.canonical_json import canonical_json
from sigforge.layer7_evolution.research.intraday_param_catalog import BINANCE_USDT_PERP_CATALOG

ENGINE = "gianluca_wave_expectancy/1"
KIND = "gianluca_wave_expectancy"

DEFAULT_CORE_SYMBOLS: tuple[str, ...] = (
    "BTCUSDT",
    "ETHUSDT",
    "SOLUSDT",
    "BNBUSDT",
    "XRPUSDT",
)
DEFAULT_EX_BTC_SYMBOLS: tuple[str, ...] = (
    "ETHUSDT",
    "SOLUSDT",
    "BNBUSDT",
    "XRPUSDT",
)


class VolumeFilterMode(StrEnum):
    """Configurable entry volume confirmation mode for A/B ablation."""

    NONE = "none"
    CONTRACTING = "contracting"
    EXPANDING = "expanding"


class ValueAreaMode(StrEnum):
    """Causal 70% Value Area estimation window."""

    INTRADAY_EXPANDING = "intraday_expanding"
    ROLLING_24H = "rolling_24h"


class PortfolioRiskPolicy(StrEnum):
    """Behavior when adding a new position would breach the portfolio risk cap."""

    SCALE_DOWN = "scale_down"
    REJECT = "reject"


class SerialFilterScope(StrEnum):
    """Scope of the consecutive-loss shadow recovery tracker."""

    PER_SYMBOL = "per_symbol"
    PORTFOLIO = "portfolio"


class BocpdObservationMode(StrEnum):
    """Causal observable series fed to online Bayesian change-point detection."""

    LOG_RETURN = "log_return"
    LOG_ATR_CHANGE = "log_atr_change"


class EquityMode(StrEnum):
    """Equity base used for per-trade risk and position sizing."""

    COMPOUND_LIVE_EQUITY = "compound_live_equity"
    FIXED_BASE_EQUITY = "fixed_base_equity"


class DrawdownBasis(StrEnum):
    """Reference equity watermark for account drawdown calculation and circuit breaker."""

    PEAK_EQUITY = "peak_equity"
    INITIAL_EQUITY = "initial_equity"


class DirectionMode(StrEnum):
    """Permitted trade direction filter for exploratory diagnosis."""

    BOTH = "both"
    LONG_ONLY = "long_only"
    SHORT_ONLY = "short_only"


def default_min_intraday_bars(timeframe_minutes: int) -> int:
    """Derive cold-start intraday Value Area bar floor proportional to timeframe (~25% of UTC day)."""
    bars_per_day = max(1, (24 * 60) // int(timeframe_minutes))
    return max(2, int(round(bars_per_day * 0.25)))


@dataclass(frozen=True)
class LeverageBracketTier:
    """Single Binance USDT-M notional leverage bracket tier."""

    bracket: int
    notional_floor: float
    notional_cap: float
    initial_leverage: int
    maint_margin_ratio: float
    cum: float = 0.0

    def __post_init__(self) -> None:
        if self.bracket < 1:
            raise ValueError("bracket must be >= 1")
        if self.notional_floor < 0.0 or self.notional_cap <= self.notional_floor:
            raise ValueError("must satisfy 0 <= notional_floor < notional_cap")
        if self.initial_leverage < 1:
            raise ValueError("initial_leverage must be >= 1")
        if not (0.0 < self.maint_margin_ratio < 0.5):
            raise ValueError("maint_margin_ratio must be in (0, 0.5)")
        if self.cum < 0.0:
            raise ValueError("cum (maintenance amount) must be >= 0")

    def to_dict(self) -> dict[str, Any]:
        return {
            "bracket": int(self.bracket),
            "notional_floor": float(self.notional_floor),
            "notional_cap": float(self.notional_cap) if math.isfinite(self.notional_cap) else None,
            "initial_leverage": int(self.initial_leverage),
            "maint_margin_ratio": float(self.maint_margin_ratio),
            "cum": float(self.cum),
        }


# Conservative public Binance USDT-M notional bracket schedules (offline deterministic table).
DEFAULT_BINANCE_LEVERAGE_BRACKETS: dict[str, tuple[LeverageBracketTier, ...]] = {
    "BTCUSDT": (
        LeverageBracketTier(1, 0.0, 50_000.0, 125, 0.004, 0.0),
        LeverageBracketTier(2, 50_000.0, 500_000.0, 100, 0.005, 50.0),
        LeverageBracketTier(3, 500_000.0, 3_000_000.0, 50, 0.010, 2_550.0),
        LeverageBracketTier(4, 3_000_000.0, 15_000_000.0, 20, 0.025, 47_550.0),
        LeverageBracketTier(5, 15_000_000.0, math.inf, 10, 0.050, 422_550.0),
    ),
    "ETHUSDT": (
        LeverageBracketTier(1, 0.0, 10_000.0, 100, 0.005, 0.0),
        LeverageBracketTier(2, 10_000.0, 100_000.0, 75, 0.0065, 15.0),
        LeverageBracketTier(3, 100_000.0, 500_000.0, 50, 0.010, 365.0),
        LeverageBracketTier(4, 500_000.0, 2_000_000.0, 20, 0.025, 7_865.0),
        LeverageBracketTier(5, 2_000_000.0, math.inf, 10, 0.050, 57_865.0),
    ),
    "SOLUSDT": (
        LeverageBracketTier(1, 0.0, 10_000.0, 50, 0.005, 0.0),
        LeverageBracketTier(2, 10_000.0, 50_000.0, 25, 0.010, 50.0),
        LeverageBracketTier(3, 50_000.0, 250_000.0, 20, 0.020, 550.0),
        LeverageBracketTier(4, 250_000.0, 1_000_000.0, 10, 0.050, 8_050.0),
        LeverageBracketTier(5, 1_000_000.0, math.inf, 5, 0.100, 58_050.0),
    ),
    "BNBUSDT": (
        LeverageBracketTier(1, 0.0, 10_000.0, 75, 0.005, 0.0),
        LeverageBracketTier(2, 10_000.0, 50_000.0, 25, 0.010, 50.0),
        LeverageBracketTier(3, 50_000.0, 250_000.0, 20, 0.020, 550.0),
        LeverageBracketTier(4, 250_000.0, 1_000_000.0, 10, 0.050, 8_050.0),
        LeverageBracketTier(5, 1_000_000.0, math.inf, 5, 0.100, 58_050.0),
    ),
    "XRPUSDT": (
        LeverageBracketTier(1, 0.0, 10_000.0, 75, 0.005, 0.0),
        LeverageBracketTier(2, 10_000.0, 50_000.0, 25, 0.010, 50.0),
        LeverageBracketTier(3, 50_000.0, 250_000.0, 20, 0.020, 550.0),
        LeverageBracketTier(4, 250_000.0, 1_000_000.0, 10, 0.050, 8_050.0),
        LeverageBracketTier(5, 1_000_000.0, math.inf, 5, 0.100, 58_050.0),
    ),
}

DEFAULT_GENERIC_LEVERAGE_BRACKETS: tuple[LeverageBracketTier, ...] = (
    LeverageBracketTier(1, 0.0, 5_000.0, 20, 0.010, 0.0),
    LeverageBracketTier(2, 5_000.0, 25_000.0, 10, 0.025, 75.0),
    LeverageBracketTier(3, 25_000.0, 100_000.0, 5, 0.050, 700.0),
    LeverageBracketTier(4, 100_000.0, math.inf, 2, 0.125, 8_200.0),
)


@dataclass(frozen=True)
class CompoundingSizingConfig:
    """Dynamic live-equity compounding sizing & peak-watermark drawdown guardrails."""

    equity_mode: EquityMode = EquityMode.COMPOUND_LIVE_EQUITY
    equity_allocation_pct: float = 1.0
    max_equity_cap_usdt: float | None = None
    max_notional_per_symbol_usdt: float | None = None
    drawdown_basis: DrawdownBasis = DrawdownBasis.PEAK_EQUITY
    halt_on_max_drawdown: bool = True
    enable_drawdown_risk_scaling: bool = False
    drawdown_derisk_threshold_pct: float = 0.10
    drawdown_derisk_multiplier: float = 0.50

    def __post_init__(self) -> None:
        if not (0.10 <= float(self.equity_allocation_pct) <= 1.0):
            raise ValueError("equity_allocation_pct must be in [0.10, 1.00]")
        if self.max_equity_cap_usdt is not None and float(self.max_equity_cap_usdt) < 10.0:
            raise ValueError("max_equity_cap_usdt must be >= 10.0 when specified")
        if self.max_notional_per_symbol_usdt is not None and float(self.max_notional_per_symbol_usdt) < 5.0:
            raise ValueError("max_notional_per_symbol_usdt must be >= 5.0 when specified")
        if not (0.01 <= float(self.drawdown_derisk_threshold_pct) <= 0.90):
            raise ValueError("drawdown_derisk_threshold_pct must be in [0.01, 0.90]")
        if not (0.05 <= float(self.drawdown_derisk_multiplier) <= 1.0):
            raise ValueError("drawdown_derisk_multiplier must be in [0.05, 1.00]")

    def to_dict(self) -> dict[str, Any]:
        return {
            "equity_mode": str(self.equity_mode),
            "equity_allocation_pct": float(self.equity_allocation_pct),
            "max_equity_cap_usdt": (
                float(self.max_equity_cap_usdt) if self.max_equity_cap_usdt is not None else None
            ),
            "max_notional_per_symbol_usdt": (
                float(self.max_notional_per_symbol_usdt)
                if self.max_notional_per_symbol_usdt is not None
                else None
            ),
            "drawdown_basis": str(self.drawdown_basis),
            "halt_on_max_drawdown": bool(self.halt_on_max_drawdown),
            "enable_drawdown_risk_scaling": bool(self.enable_drawdown_risk_scaling),
            "drawdown_derisk_threshold_pct": float(self.drawdown_derisk_threshold_pct),
            "drawdown_derisk_multiplier": float(self.drawdown_derisk_multiplier),
        }


@dataclass(frozen=True)
class PerpetualVenueConstraint:
    """Binance USDT-M perpetual execution constraints & Tier-1 isolated margin parameters."""

    symbol: str
    tick_size: float
    step_size: float
    min_qty: float
    min_notional: float
    maintenance_margin_rate: float = 0.005
    maintenance_amount: float = 0.0
    leverage_brackets: tuple[LeverageBracketTier, ...] = ()

    def __post_init__(self) -> None:
        if not str(self.symbol).strip():
            raise ValueError("symbol must be non-empty")
        if self.tick_size <= 0.0 or self.step_size <= 0.0 or self.min_qty <= 0.0:
            raise ValueError(f"tick_size/step_size/min_qty must be positive for {self.symbol}")
        if self.min_notional < 0.0:
            raise ValueError(f"min_notional must be >= 0 for {self.symbol}")
        if not (0.0 < self.maintenance_margin_rate < 0.5):
            raise ValueError(f"maintenance_margin_rate out of bounds for {self.symbol}")
        if self.maintenance_amount < 0.0:
            raise ValueError(f"maintenance_amount must be >= 0 for {self.symbol}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "symbol": self.symbol,
            "tick_size": float(self.tick_size),
            "step_size": float(self.step_size),
            "min_qty": float(self.min_qty),
            "min_notional": float(self.min_notional),
            "maintenance_margin_rate": float(self.maintenance_margin_rate),
            "maintenance_amount": float(self.maintenance_amount),
            "leverage_brackets": [b.to_dict() for b in self.leverage_brackets],
        }


# Verified Binance USDT-M Tier-1 minimums (BTCUSDT min_notional=100, ETHUSDT=20, others=5).
DEFAULT_BINANCE_PERP_CONSTRAINTS: dict[str, PerpetualVenueConstraint] = {
    "BTCUSDT": PerpetualVenueConstraint(
        symbol="BTCUSDT",
        tick_size=0.1,
        step_size=0.001,
        min_qty=0.001,
        min_notional=100.0,
        maintenance_margin_rate=0.004,
        maintenance_amount=0.0,
        leverage_brackets=DEFAULT_BINANCE_LEVERAGE_BRACKETS["BTCUSDT"],
    ),
    "ETHUSDT": PerpetualVenueConstraint(
        symbol="ETHUSDT",
        tick_size=0.01,
        step_size=0.001,
        min_qty=0.001,
        min_notional=20.0,
        maintenance_margin_rate=0.005,
        maintenance_amount=0.0,
        leverage_brackets=DEFAULT_BINANCE_LEVERAGE_BRACKETS["ETHUSDT"],
    ),
    "SOLUSDT": PerpetualVenueConstraint(
        symbol="SOLUSDT",
        tick_size=0.001,
        step_size=0.01,
        min_qty=0.01,
        min_notional=5.0,
        maintenance_margin_rate=0.005,
        maintenance_amount=0.0,
        leverage_brackets=DEFAULT_BINANCE_LEVERAGE_BRACKETS["SOLUSDT"],
    ),
    "BNBUSDT": PerpetualVenueConstraint(
        symbol="BNBUSDT",
        tick_size=0.01,
        step_size=0.01,
        min_qty=0.01,
        min_notional=5.0,
        maintenance_margin_rate=0.005,
        maintenance_amount=0.0,
        leverage_brackets=DEFAULT_BINANCE_LEVERAGE_BRACKETS["BNBUSDT"],
    ),
    "XRPUSDT": PerpetualVenueConstraint(
        symbol="XRPUSDT",
        tick_size=0.0001,
        step_size=0.1,
        min_qty=0.1,
        min_notional=5.0,
        maintenance_margin_rate=0.005,
        maintenance_amount=0.0,
        leverage_brackets=DEFAULT_BINANCE_LEVERAGE_BRACKETS["XRPUSDT"],
    ),
}


def resolve_venue_constraint(
    symbol: str,
    overrides: Mapping[str, PerpetualVenueConstraint] | None = None,
) -> PerpetualVenueConstraint:
    """Resolve Binance USDT-M perpetual constraint for ``symbol`` with catalog fallback."""
    sym = str(symbol).strip().upper()
    if overrides and sym in overrides:
        return overrides[sym]
    if sym in DEFAULT_BINANCE_PERP_CONSTRAINTS:
        return DEFAULT_BINANCE_PERP_CONSTRAINTS[sym]
    cat = BINANCE_USDT_PERP_CATALOG.get(sym)
    default_brackets = DEFAULT_BINANCE_LEVERAGE_BRACKETS.get(sym, DEFAULT_GENERIC_LEVERAGE_BRACKETS)
    if cat is not None:
        return PerpetualVenueConstraint(
            symbol=sym,
            tick_size=float(cat["tick_size"]),
            step_size=float(cat["qty_step"]),
            min_qty=float(cat["min_qty"]),
            min_notional=5.0,
            maintenance_margin_rate=default_brackets[0].maint_margin_ratio,
            maintenance_amount=default_brackets[0].cum,
            leverage_brackets=default_brackets,
        )
    return PerpetualVenueConstraint(
        symbol=sym,
        tick_size=0.001,
        step_size=0.01,
        min_qty=0.01,
        min_notional=5.0,
        maintenance_margin_rate=default_brackets[0].maint_margin_ratio,
        maintenance_amount=default_brackets[0].cum,
        leverage_brackets=default_brackets,
    )


@dataclass(frozen=True)
class ExecutionCostConfig:
    """Maker/taker fees & directional slippage assumptions (1x base, scalable to 2x stress)."""

    entry_fee_bps: float = 5.0
    tp_fee_bps: float = 2.0
    sl_fee_bps: float = 5.0
    liquidation_fee_bps: float = 50.0
    slippage_bps: float = 2.0
    tp_slippage_bps: float = 0.0
    tp_requires_strict_penetration: bool = True
    cost_multiplier: float = 1.0

    def __post_init__(self) -> None:
        for name in (
            "entry_fee_bps",
            "tp_fee_bps",
            "sl_fee_bps",
            "liquidation_fee_bps",
            "slippage_bps",
            "tp_slippage_bps",
        ):
            if float(getattr(self, name)) < 0.0:
                raise ValueError(f"{name} must be >= 0")
        if self.cost_multiplier <= 0.0:
            raise ValueError("cost_multiplier must be > 0")

    def effective_entry_fee_rate(self) -> float:
        return (self.entry_fee_bps * self.cost_multiplier) / 10_000.0

    def effective_tp_fee_rate(self) -> float:
        return (self.tp_fee_bps * self.cost_multiplier) / 10_000.0

    def effective_sl_fee_rate(self) -> float:
        return (self.sl_fee_bps * self.cost_multiplier) / 10_000.0

    def effective_liq_fee_rate(self) -> float:
        return (self.liquidation_fee_bps * self.cost_multiplier) / 10_000.0

    def effective_slippage_rate(self) -> float:
        return (self.slippage_bps * self.cost_multiplier) / 10_000.0

    def effective_tp_slippage_rate(self) -> float:
        return (self.tp_slippage_bps * self.cost_multiplier) / 10_000.0

    def with_multiplier(self, multiplier: float) -> ExecutionCostConfig:
        return replace(self, cost_multiplier=float(multiplier))

    def to_dict(self) -> dict[str, Any]:
        return {
            "entry_fee_bps": float(self.entry_fee_bps),
            "tp_fee_bps": float(self.tp_fee_bps),
            "sl_fee_bps": float(self.sl_fee_bps),
            "liquidation_fee_bps": float(self.liquidation_fee_bps),
            "slippage_bps": float(self.slippage_bps),
            "tp_slippage_bps": float(self.tp_slippage_bps),
            "tp_requires_strict_penetration": bool(self.tp_requires_strict_penetration),
            "cost_multiplier": float(self.cost_multiplier),
        }


@dataclass(frozen=True)
class ExpectancyStrategyConfig:
    """Complete frozen configuration for Gianluca Wave Expectancy research & ablation."""

    # Universe & timeframe
    symbols: tuple[str, ...] = DEFAULT_CORE_SYMBOLS
    timeframe_minutes: int = 60
    direction_mode: DirectionMode = DirectionMode.BOTH

    # Module 1: Regime filter (ATR percentile + causal BOCPD)
    atr_period: int = 14
    atr_percentile_window: int = 200
    enable_regime_filter: bool = True
    allowed_atr_pct_min: float = 0.0
    allowed_atr_pct_max: float = 100.0
    enable_bocpd: bool = True
    bocpd_observation: BocpdObservationMode = BocpdObservationMode.LOG_RETURN
    bocpd_hazard_lambda: float = 60.0
    bocpd_max_run_length: int = 240
    bocpd_prior_mu: float = 0.0
    bocpd_prior_kappa: float = 1.0
    bocpd_prior_alpha: float = 2.0
    bocpd_prior_beta: float = 1e-4
    bocpd_max_regime_age: int | None = 60

    # Module 2: Causal Value Area & Structure
    value_area_mode: ValueAreaMode = ValueAreaMode.INTRADAY_EXPANDING
    value_area_bins: int = 24
    value_area_pct: float = 0.70
    min_intraday_bars: int = 6
    min_prev_day_bars: int = 12
    struct_lookback_bars: int = 24
    struct_fallback_bars: int = 6

    # Module 3: Causal Wave Exhaustion State Machine
    enable_wave_exhaustion: bool = True
    k_atr: float = 2.0
    exhaustion_leg_threshold: int = 3
    exhaustion_momentum_leg: int = 2
    exhaustion_momentum_ratio: float = 0.70
    exhaustion_scale: float = 0.50

    # Module 4: Entry, Stop Guardrails, Leverage & Macro Blacklist
    min_breakout_atr: float = 0.15
    volume_filter_mode: VolumeFilterMode = VolumeFilterMode.CONTRACTING
    volume_sma_window: int = 20
    stop_buffer_atr: float = 0.20
    min_stop_pct: float = 0.006
    max_stop_pct: float = 0.045
    reject_below_min_stop: bool = False
    rr: float = 2.0
    enable_struct_cap: bool = True
    max_leverage: int = 15
    leverage_safety_factor: float = 0.45
    allow_continuation_entries: bool = True
    macro_blackout_windows_ms: tuple[tuple[int, int], ...] = ()

    # Module 5: Serial Loss Filter + 6-Point Scoring + Causal Fractional Kelly
    enable_serial_filter: bool = True
    serial_filter_scope: SerialFilterScope = SerialFilterScope.PER_SYMBOL
    enable_scoring_kelly: bool = True
    include_wave_score_q6: bool = True
    min_quality_score: int = 0
    main_session_utc_hours: tuple[int, int] = (13, 21)
    min_trades_for_kelly: int = 30
    kelly_window_trades: int | None = None
    kelly_fraction_scale: float = 0.25
    base_risk_pct: float = 0.015
    max_risk_per_trade_pct: float = 0.02

    # Module 6: Portfolio Risk Guardrails & Account Circuit Breaker
    initial_equity: float = 10_000.0
    max_concurrent_positions: int = 3
    portfolio_risk_cap: float = 0.05
    portfolio_risk_policy: PortfolioRiskPolicy = PortfolioRiskPolicy.SCALE_DOWN
    max_trades_per_day_per_symbol: int = 3
    symbol_loss_cooldown_bars: int = 0
    max_account_drawdown_pct: float = 0.20
    compounding: CompoundingSizingConfig = field(default_factory=CompoundingSizingConfig)

    # Cost model
    cost: ExecutionCostConfig = field(default_factory=ExecutionCostConfig)

    # Validation & Reproducibility
    bootstrap_block_size: int = 5
    bootstrap_n_boot: int = 500
    seed: int = 42

    def __post_init__(self) -> None:
        norm_syms = tuple(str(s).strip().upper() for s in self.symbols if str(s).strip())
        if not norm_syms:
            raise ValueError("symbols must contain at least one contract")
        object.__setattr__(self, "symbols", norm_syms)
        if self.timeframe_minutes not in (15, 60, 240):
            raise ValueError(f"timeframe_minutes must be 15, 60, or 240; got {self.timeframe_minutes}")
        if self.atr_period < 2 or self.atr_percentile_window < 10:
            raise ValueError("atr_period >= 2 and atr_percentile_window >= 10 required")
        if self.bocpd_hazard_lambda <= 1.0 or self.bocpd_max_run_length < 10:
            raise ValueError("bocpd_hazard_lambda > 1 and bocpd_max_run_length >= 10 required")
        if self.value_area_bins < 3 or not (0.1 <= self.value_area_pct <= 0.99):
            raise ValueError("value_area_bins >= 3 and value_area_pct in [0.1, 0.99] required")
        if self.min_intraday_bars < 1 or self.min_prev_day_bars < 1:
            raise ValueError("min_intraday_bars and min_prev_day_bars must be >= 1")
        if self.k_atr <= 0.0 or not (0.0 < self.exhaustion_scale <= 1.0):
            raise ValueError("k_atr > 0 and exhaustion_scale in (0, 1] required")
        if self.min_breakout_atr < 0.0 or self.stop_buffer_atr < 0.0:
            raise ValueError("min_breakout_atr and stop_buffer_atr must be >= 0")
        if self.min_stop_pct <= 0.0 or self.max_stop_pct <= self.min_stop_pct:
            raise ValueError("must satisfy 0 < min_stop_pct < max_stop_pct")
        if self.rr <= 0.0:
            raise ValueError("rr must be > 0")
        if self.max_leverage < 1 or not (0.05 <= self.leverage_safety_factor <= 0.90):
            raise ValueError("max_leverage >= 1 and leverage_safety_factor in [0.05, 0.90] required")
        if not (0.0 < self.base_risk_pct <= self.max_risk_per_trade_pct <= 0.25):
            raise ValueError("must satisfy 0 < base_risk_pct <= max_risk_per_trade_pct <= 0.25")
        if self.initial_equity <= 0.0:
            raise ValueError("initial_equity must be > 0")
        if self.max_concurrent_positions < 1 or not (0.0 < self.portfolio_risk_cap <= 1.0):
            raise ValueError("max_concurrent_positions >= 1 and portfolio_risk_cap in (0, 1] required")
        if self.max_trades_per_day_per_symbol < 1 or self.symbol_loss_cooldown_bars < 0:
            raise ValueError("max_trades_per_day_per_symbol >= 1 and cooldown >= 0 required")
        if not (0.01 <= self.max_account_drawdown_pct <= 1.0):
            raise ValueError("max_account_drawdown_pct must be in [0.01, 1.0]")
        if (
            self.compounding.enable_drawdown_risk_scaling
            and self.compounding.halt_on_max_drawdown
            and self.compounding.drawdown_derisk_threshold_pct >= self.max_account_drawdown_pct
        ):
            raise ValueError("drawdown_derisk_threshold_pct must be < max_account_drawdown_pct")
        if self.min_trades_for_kelly < 1:
            raise ValueError("min_trades_for_kelly must be >= 1")
        if self.kelly_window_trades is not None and self.kelly_window_trades < 5:
            raise ValueError("kelly_window_trades must be >= 5 when specified")
        if not (0.0 < self.kelly_fraction_scale <= 1.0):
            raise ValueError("kelly_fraction_scale must be in (0, 1]")
        s_hr, e_hr = self.main_session_utc_hours
        if not (0 <= s_hr <= 23 and 1 <= e_hr <= 24 and s_hr < e_hr):
            raise ValueError("main_session_utc_hours must satisfy 0 <= start < end <= 24")

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": ENGINE,
            "kind": KIND,
            "symbols": list(self.symbols),
            "timeframe_minutes": int(self.timeframe_minutes),
            "direction_mode": str(self.direction_mode),
            "atr_period": int(self.atr_period),
            "atr_percentile_window": int(self.atr_percentile_window),
            "enable_regime_filter": bool(self.enable_regime_filter),
            "allowed_atr_pct_min": float(self.allowed_atr_pct_min),
            "allowed_atr_pct_max": float(self.allowed_atr_pct_max),
            "enable_bocpd": bool(self.enable_bocpd),
            "bocpd_observation": str(self.bocpd_observation),
            "bocpd_hazard_lambda": float(self.bocpd_hazard_lambda),
            "bocpd_max_run_length": int(self.bocpd_max_run_length),
            "bocpd_prior_mu": float(self.bocpd_prior_mu),
            "bocpd_prior_kappa": float(self.bocpd_prior_kappa),
            "bocpd_prior_alpha": float(self.bocpd_prior_alpha),
            "bocpd_prior_beta": float(self.bocpd_prior_beta),
            "bocpd_max_regime_age": int(self.bocpd_max_regime_age) if self.bocpd_max_regime_age is not None else None,
            "value_area_mode": str(self.value_area_mode),
            "value_area_bins": int(self.value_area_bins),
            "value_area_pct": float(self.value_area_pct),
            "min_intraday_bars": int(self.min_intraday_bars),
            "min_prev_day_bars": int(self.min_prev_day_bars),
            "struct_lookback_bars": int(self.struct_lookback_bars),
            "struct_fallback_bars": int(self.struct_fallback_bars),
            "enable_wave_exhaustion": bool(self.enable_wave_exhaustion),
            "k_atr": float(self.k_atr),
            "exhaustion_leg_threshold": int(self.exhaustion_leg_threshold),
            "exhaustion_momentum_leg": int(self.exhaustion_momentum_leg),
            "exhaustion_momentum_ratio": float(self.exhaustion_momentum_ratio),
            "exhaustion_scale": float(self.exhaustion_scale),
            "min_breakout_atr": float(self.min_breakout_atr),
            "volume_filter_mode": str(self.volume_filter_mode),
            "volume_sma_window": int(self.volume_sma_window),
            "stop_buffer_atr": float(self.stop_buffer_atr),
            "min_stop_pct": float(self.min_stop_pct),
            "max_stop_pct": float(self.max_stop_pct),
            "reject_below_min_stop": bool(self.reject_below_min_stop),
            "rr": float(self.rr),
            "enable_struct_cap": bool(self.enable_struct_cap),
            "max_leverage": int(self.max_leverage),
            "leverage_safety_factor": float(self.leverage_safety_factor),
            "allow_continuation_entries": bool(self.allow_continuation_entries),
            "macro_blackout_windows_ms": [list(w) for w in self.macro_blackout_windows_ms],
            "enable_serial_filter": bool(self.enable_serial_filter),
            "serial_filter_scope": str(self.serial_filter_scope),
            "enable_scoring_kelly": bool(self.enable_scoring_kelly),
            "include_wave_score_q6": bool(self.include_wave_score_q6),
            "min_quality_score": int(self.min_quality_score),
            "main_session_utc_hours": list(self.main_session_utc_hours),
            "min_trades_for_kelly": int(self.min_trades_for_kelly),
            "kelly_window_trades": int(self.kelly_window_trades) if self.kelly_window_trades is not None else None,
            "kelly_fraction_scale": float(self.kelly_fraction_scale),
            "base_risk_pct": float(self.base_risk_pct),
            "max_risk_per_trade_pct": float(self.max_risk_per_trade_pct),
            "initial_equity": float(self.initial_equity),
            "max_concurrent_positions": int(self.max_concurrent_positions),
            "portfolio_risk_cap": float(self.portfolio_risk_cap),
            "portfolio_risk_policy": str(self.portfolio_risk_policy),
            "max_trades_per_day_per_symbol": int(self.max_trades_per_day_per_symbol),
            "symbol_loss_cooldown_bars": int(self.symbol_loss_cooldown_bars),
            "max_account_drawdown_pct": float(self.max_account_drawdown_pct),
            "compounding": self.compounding.to_dict(),
            "cost": self.cost.to_dict(),
            "bootstrap_block_size": int(self.bootstrap_block_size),
            "bootstrap_n_boot": int(self.bootstrap_n_boot),
            "seed": int(self.seed),
        }

    def spec_sha256(self) -> str:
        return hashlib.sha256(canonical_json(self.to_dict()).encode("utf-8")).hexdigest()


def load_config_yaml(
    path: Path | str,
) -> tuple[ExpectancyStrategyConfig, dict[str, PerpetualVenueConstraint], dict[str, Any]]:
    """Load frozen strategy config, venue constraints, and study metadata from YAML."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, Mapping):
        raise ValueError(f"YAML config must be a mapping: {path}")

    strat = dict(raw.get("strategy") or {})
    cost_raw = dict(strat.pop("cost", None) or raw.get("cost") or {})
    cost_cfg = ExecutionCostConfig(**cost_raw)

    comp_raw = dict(strat.pop("compounding", None) or raw.get("compounding") or {})
    if "equity_mode" in comp_raw:
        comp_raw["equity_mode"] = EquityMode(str(comp_raw["equity_mode"]))
    if "drawdown_basis" in comp_raw:
        comp_raw["drawdown_basis"] = DrawdownBasis(str(comp_raw["drawdown_basis"]))
    compounding_cfg = CompoundingSizingConfig(**comp_raw)

    if "symbols" in strat:
        strat["symbols"] = tuple(strat["symbols"])
    if "direction_mode" in strat:
        strat["direction_mode"] = DirectionMode(str(strat["direction_mode"]))
    if "volume_filter_mode" in strat:
        strat["volume_filter_mode"] = VolumeFilterMode(str(strat["volume_filter_mode"]))
    if "value_area_mode" in strat:
        strat["value_area_mode"] = ValueAreaMode(str(strat["value_area_mode"]))
    if "portfolio_risk_policy" in strat:
        strat["portfolio_risk_policy"] = PortfolioRiskPolicy(str(strat["portfolio_risk_policy"]))
    if "serial_filter_scope" in strat:
        strat["serial_filter_scope"] = SerialFilterScope(str(strat["serial_filter_scope"]))
    if "bocpd_observation" in strat:
        strat["bocpd_observation"] = BocpdObservationMode(str(strat["bocpd_observation"]))
    if "main_session_utc_hours" in strat:
        hrs = strat["main_session_utc_hours"]
        strat["main_session_utc_hours"] = (int(hrs[0]), int(hrs[1]))
    if "macro_blackout_windows_ms" in strat:
        strat["macro_blackout_windows_ms"] = tuple(
            (int(w[0]), int(w[1])) for w in (strat["macro_blackout_windows_ms"] or ())
        )

    cfg = ExpectancyStrategyConfig(**strat, compounding=compounding_cfg, cost=cost_cfg)

    constraints: dict[str, PerpetualVenueConstraint] = dict(DEFAULT_BINANCE_PERP_CONSTRAINTS)
    for sym, entry in (raw.get("venue_constraints") or {}).items():
        if isinstance(entry, Mapping):
            norm_sym = str(sym).strip().upper()
            entry_dict = dict(entry)
            raw_brackets = entry_dict.pop("leverage_brackets", None)
            if raw_brackets:
                brackets = tuple(
                    LeverageBracketTier(
                        bracket=int(b["bracket"]),
                        notional_floor=float(b["notional_floor"]),
                        notional_cap=float(b["notional_cap"]) if b.get("notional_cap") is not None else math.inf,
                        initial_leverage=int(b["initial_leverage"]),
                        maint_margin_ratio=float(b["maint_margin_ratio"]),
                        cum=float(b.get("cum", 0.0)),
                    )
                    for b in raw_brackets
                )
            else:
                brackets = DEFAULT_BINANCE_LEVERAGE_BRACKETS.get(norm_sym, DEFAULT_GENERIC_LEVERAGE_BRACKETS)
            constraints[norm_sym] = PerpetualVenueConstraint(
                symbol=norm_sym,
                leverage_brackets=brackets,
                **entry_dict,
            )

    study_meta = dict(raw.get("study") or {})
    return cfg, constraints, study_meta


__all__ = [
    "BocpdObservationMode",
    "CompoundingSizingConfig",
    "DEFAULT_BINANCE_LEVERAGE_BRACKETS",
    "DEFAULT_BINANCE_PERP_CONSTRAINTS",
    "DEFAULT_CORE_SYMBOLS",
    "DEFAULT_EX_BTC_SYMBOLS",
    "DEFAULT_GENERIC_LEVERAGE_BRACKETS",
    "DirectionMode",
    "DrawdownBasis",
    "ENGINE",
    "EquityMode",
    "ExecutionCostConfig",
    "ExpectancyStrategyConfig",
    "KIND",
    "LeverageBracketTier",
    "PerpetualVenueConstraint",
    "PortfolioRiskPolicy",
    "SerialFilterScope",
    "ValueAreaMode",
    "VolumeFilterMode",
    "default_min_intraday_bars",
    "load_config_yaml",
    "resolve_venue_constraint",
]
