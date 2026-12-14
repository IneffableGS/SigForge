"""Application service for Gianluca Wave Expectancy interactive config, validation & offline backtests.

Strictly exploratory (``stat_kind="EXPLORATORY"``, ``authorizes_orders=False``):
- Zero SQLite schema changes; all local research DB reads use ``mode=ro`` + ``PRAGMA query_only=ON``.
- User config persists atomically to ``<data_dir>/research/gianluca_wave_expectancy/config.json``.
- Run summaries append to ``<data_dir>/research/gianluca_wave_expectancy/runs.jsonl``.
- Non-blocking single-flight lock rejects concurrent backtests with ``BacktestInProgressError`` (HTTP 409).
- All outbound payloads pass through recursive finite-float JSON sanitization (``NaN/Inf -> None``).
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import sqlite3
import threading
import time
from collections.abc import Mapping
from contextlib import closing
from dataclasses import replace
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from sigforge.core.canonical_json import canonical_json
from sigforge.layer7_evolution.research.gianluca_wave_expectancy import (
    DEFAULT_CORE_SYMBOLS,
    ENGINE,
    KIND,
    CompoundingSizingConfig,
    DirectionMode,
    DrawdownBasis,
    EquityMode,
    ExpectancyStrategyConfig,
    LocalPerpetualDataset,
    PortfolioRiskPolicy,
    SerialFilterScope,
    ValueAreaMode,
    VolumeFilterMode,
    default_min_intraday_bars,
    iso_day_to_utc_ms,
    load_config_yaml,
    load_local_perpetual_dataset,
    run_expectancy_backtest,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.data_loader import (
    MINUTE_DB_RELPATH,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_YAML_PATH = REPO_ROOT / "config" / "research" / "gianluca_wave_expectancy.yaml"

CONFIG_RELPATH = Path("research") / "gianluca_wave_expectancy" / "config.json"
RUNS_RELPATH = Path("research") / "gianluca_wave_expectancy" / "runs.jsonl"
CONFIG_SCHEMA_VERSION = 2

HIGH_LEVERAGE_WARNING_THRESHOLD = 15
FIXED_LEVERAGE_SAFETY_FACTOR = 0.45
FIXED_KELLY_FRACTION_SCALE = 0.25
FIXED_EQUITY_ALLOCATION_PCT = 1.0
DEFAULT_ATR_FILTER_MIN = 25.0
DEFAULT_ATR_FILTER_MAX = 85.0
MIN_WINDOW_DAYS = 14
MAX_WINDOW_DAYS_15M = 365
MAX_WINDOW_DAYS_1H_4H = 2500
MIN_TRADES_EXPLORATORY = 30

DEFAULT_START_DATE = "2025-01-01"
DEFAULT_END_DATE = "2026-12-06"

# Verified mainstream Binance USDT-M perpetual whitelist (matches BINANCE_USDT_PERP_CATALOG U local crypto store)
WHITELISTED_PERP_SYMBOLS: tuple[str, ...] = (
    "1000PEPEUSDT",
    "AAVEUSDT",
    "ADAUSDT",
    "APTUSDT",
    "ARBUSDT",
    "AVAXUSDT",
    "BCHUSDT",
    "BNBUSDT",
    "BTCUSDT",
    "DOGEUSDT",
    "ENAUSDT",
    "ETHUSDT",
    "LINKUSDT",
    "LTCUSDT",
    "NEARUSDT",
    "OPUSDT",
    "PEPEUSDT",
    "PUMPUSDT",
    "SOLUSDT",
    "SUIUSDT",
    "TAOUSDT",
    "TONUSDT",
    "TRXUSDT",
    "UNIUSDT",
    "WIFUSDT",
    "WLDUSDT",
    "XRPUSDT",
    "ZECUSDT",
)
_WHITELIST_SET: frozenset[str] = frozenset(WHITELISTED_PERP_SYMBOLS)

_BACKTEST_LOCK = threading.Lock()


class BacktestInProgressError(RuntimeError):
    """Raised when an interactive Gianluca Wave backtest is already executing (HTTP 409)."""


class BacktestDataError(RuntimeError):
    """Raised when required local read-only kline data is missing or empty for the requested window."""


def sanitize_json_value(obj: Any) -> Any:
    """Recursively replace NaN/Infinity floats with ``None`` for strict RFC-8259 JSON compliance."""
    if obj is None or isinstance(obj, bool):
        return obj
    if isinstance(obj, float):
        return obj if math.isfinite(obj) else None
    if isinstance(obj, dict):
        return {str(k): sanitize_json_value(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_json_value(v) for v in obj]
    return obj


def _parse_iso_day(value: str, field_name: str) -> date:
    text = str(value).strip()
    if len(text) != 10:
        raise ValueError(f"{field_name} must be YYYY-MM-DD, got {value!r}")
    try:
        return date.fromisoformat(text)
    except ValueError as exc:
        raise ValueError(f"{field_name} must be a valid YYYY-MM-DD date, got {value!r}") from exc


class GianlucaWaveConfigModel(BaseModel):
    """Strict safety-bounded v2 configuration payload for Gianluca Wave Expectancy interactive backtests."""

    model_config = ConfigDict(extra="forbid")

    # 1. Core — Universe, Window & Direction
    symbols: list[str] = Field(
        default_factory=lambda: list(DEFAULT_CORE_SYMBOLS),
        min_length=1,
        max_length=12,
        description="Whitelisted Binance USDT-M perpetual contracts",
    )
    timeframe_minutes: Literal[15, 60, 240] = Field(default=60)
    start_date: str = Field(default=DEFAULT_START_DATE)
    end_date: str = Field(default=DEFAULT_END_DATE)
    initial_equity: float = Field(default=10_000.0, ge=50.0, le=1_000_000.0)
    direction_mode: Literal["both", "long_only", "short_only"] = Field(default="both")

    # 2. Core — Dynamic Compounding & Position Sizing
    equity_mode: Literal["compound_live_equity", "fixed_base_equity"] = Field(default="compound_live_equity")
    risk_sizing_mode: Literal["fixed", "scoring_kelly"] = Field(default="scoring_kelly")
    risk_per_trade_pct: float = Field(default=0.015, ge=0.002, le=0.05)
    max_risk_per_trade_pct: float = Field(default=0.02, ge=0.002, le=0.05)
    max_leverage: int = Field(default=15, ge=1, le=30)

    # 3. Core — Strategy Entry & Exit Mechanics
    rr: float = Field(default=2.0, ge=0.5, le=8.0)
    min_stop_pct: float = Field(default=0.006, ge=0.002, le=0.05)
    max_stop_pct: float = Field(default=0.045, ge=0.01, le=0.15)
    stop_buffer_atr: float = Field(default=0.20, ge=0.0, le=2.0)
    min_breakout_atr: float = Field(default=0.15, ge=0.0, le=1.5)
    volume_filter_mode: Literal["none", "contracting", "expanding"] = Field(default="contracting")
    enable_struct_cap: bool = Field(default=True)
    allow_continuation_entries: bool = Field(default=True)

    # 4. Core — Portfolio Risk & Peak-Watermark Drawdown Protection
    max_concurrent_positions: int = Field(default=3, ge=1, le=6)
    portfolio_risk_cap: float = Field(default=0.05, ge=0.01, le=0.15)
    drawdown_basis: Literal["peak_equity", "initial_equity"] = Field(default="peak_equity")
    halt_on_max_drawdown: bool = Field(default=True)
    max_account_drawdown_pct: float = Field(default=0.20, ge=0.05, le=0.50)
    enable_drawdown_risk_scaling: bool = Field(default=False)
    drawdown_derisk_threshold_pct: float = Field(default=0.10, ge=0.02, le=0.40)
    drawdown_derisk_multiplier: float = Field(default=0.50, ge=0.10, le=1.00)

    # 5. Advanced — Large-Capital Guardrails, Structure Filters & Cadence
    max_equity_cap_usdt: float | None = Field(default=None, ge=50.0, le=10_000_000.0)
    max_notional_per_symbol_usdt: float | None = Field(default=None, ge=20.0, le=50_000_000.0)
    value_area_mode: Literal["intraday_expanding", "rolling_24h"] = Field(default="intraday_expanding")
    min_stop_policy: Literal["clamp", "reject"] = Field(default="clamp")
    enable_atr_regime_filter: bool = Field(default=False)
    allowed_atr_pct_min: float = Field(default=DEFAULT_ATR_FILTER_MIN, ge=0.0, le=95.0)
    allowed_atr_pct_max: float = Field(default=DEFAULT_ATR_FILTER_MAX, ge=5.0, le=100.0)
    enable_bocpd: bool = Field(default=True)
    bocpd_max_regime_age: int | None = Field(default=60, ge=5, le=240)
    enable_wave_exhaustion: bool = Field(default=True)
    exhaustion_scale: float = Field(default=0.50, ge=0.10, le=1.00)
    enable_serial_filter: bool = Field(default=True)
    serial_filter_scope: Literal["per_symbol", "portfolio"] = Field(default="per_symbol")
    min_quality_score: int = Field(default=0, ge=0, le=6)
    max_trades_per_day_per_symbol: int = Field(default=3, ge=1, le=10)
    symbol_loss_cooldown_bars: int = Field(default=0, ge=0, le=96)
    portfolio_risk_policy: Literal["scale_down", "reject"] = Field(default="scale_down")

    @field_validator("symbols")
    @classmethod
    def _validate_symbols(cls, value: list[str]) -> list[str]:
        cleaned: list[str] = []
        seen: set[str] = set()
        for raw in value:
            sym = str(raw).strip().upper()
            if not sym:
                continue
            if sym not in _WHITELIST_SET:
                raise ValueError(f"symbol {sym!r} is not in the whitelisted Binance USDT-M perpetual list")
            if sym not in seen:
                seen.add(sym)
                cleaned.append(sym)
        if not cleaned:
            raise ValueError("symbols must contain at least one whitelisted contract")
        return cleaned

    @model_validator(mode="after")
    def _validate_cross_fields(self) -> GianlucaWaveConfigModel:
        for fname, fval in self.model_dump().items():
            if isinstance(fval, float) and not math.isfinite(fval):
                raise ValueError(f"{fname} must be a finite number")

        s_day = _parse_iso_day(self.start_date, "start_date")
        e_day = _parse_iso_day(self.end_date, "end_date")
        if s_day >= e_day:
            raise ValueError("start_date must be strictly earlier than end_date")
        span_days = (e_day - s_day).days
        max_days = MAX_WINDOW_DAYS_15M if self.timeframe_minutes == 15 else MAX_WINDOW_DAYS_1H_4H
        if span_days < MIN_WINDOW_DAYS:
            raise ValueError(f"date range must be at least {MIN_WINDOW_DAYS} days (got {span_days})")
        if span_days > max_days:
            raise ValueError(
                f"date range for {self.timeframe_minutes}m timeframe must be <= {max_days} days (got {span_days})"
            )

        if self.risk_sizing_mode == "scoring_kelly" and self.risk_per_trade_pct > self.max_risk_per_trade_pct:
            raise ValueError("risk_per_trade_pct must be <= max_risk_per_trade_pct in scoring_kelly mode")
        if self.risk_per_trade_pct > self.portfolio_risk_cap:
            raise ValueError("risk_per_trade_pct must be <= portfolio_risk_cap")
        if self.min_stop_pct >= self.max_stop_pct:
            raise ValueError("min_stop_pct must be strictly less than max_stop_pct")
        if self.enable_atr_regime_filter and self.allowed_atr_pct_min >= self.allowed_atr_pct_max:
            raise ValueError("allowed_atr_pct_min must be strictly less than allowed_atr_pct_max")
        if self.max_equity_cap_usdt is not None and self.max_equity_cap_usdt < self.initial_equity:
            raise ValueError(
                f"max_equity_cap_usdt ({self.max_equity_cap_usdt}) must be >= initial_equity ({self.initial_equity:.2f})"
            )
        if (
            self.enable_drawdown_risk_scaling
            and self.halt_on_max_drawdown
            and self.drawdown_derisk_threshold_pct >= self.max_account_drawdown_pct
        ):
            raise ValueError("drawdown_derisk_threshold_pct must be strictly less than max_account_drawdown_pct")
        return self

    def spec_sha256(self) -> str:
        return hashlib.sha256(canonical_json(self.model_dump()).encode("utf-8")).hexdigest()

    def to_strategy_config(self, base: ExpectancyStrategyConfig | None = None) -> ExpectancyStrategyConfig:
        """Convert validated UI/API payload into immutable ``ExpectancyStrategyConfig``."""
        template = base or ExpectancyStrategyConfig()
        use_kelly = self.risk_sizing_mode == "scoring_kelly"
        eff_max_risk = float(self.max_risk_per_trade_pct) if use_kelly else float(self.risk_per_trade_pct)

        compounding = CompoundingSizingConfig(
            equity_mode=EquityMode(self.equity_mode),
            equity_allocation_pct=FIXED_EQUITY_ALLOCATION_PCT,
            max_equity_cap_usdt=float(self.max_equity_cap_usdt) if self.max_equity_cap_usdt is not None else None,
            max_notional_per_symbol_usdt=(
                float(self.max_notional_per_symbol_usdt) if self.max_notional_per_symbol_usdt is not None else None
            ),
            drawdown_basis=DrawdownBasis(self.drawdown_basis),
            halt_on_max_drawdown=bool(self.halt_on_max_drawdown),
            enable_drawdown_risk_scaling=bool(self.enable_drawdown_risk_scaling),
            drawdown_derisk_threshold_pct=float(self.drawdown_derisk_threshold_pct),
            drawdown_derisk_multiplier=float(self.drawdown_derisk_multiplier),
        )
        return replace(
            template,
            symbols=tuple(self.symbols),
            timeframe_minutes=int(self.timeframe_minutes),
            direction_mode=DirectionMode(self.direction_mode),
            initial_equity=float(self.initial_equity),
            base_risk_pct=float(self.risk_per_trade_pct),
            max_risk_per_trade_pct=eff_max_risk,
            max_leverage=int(self.max_leverage),
            leverage_safety_factor=FIXED_LEVERAGE_SAFETY_FACTOR,
            value_area_mode=ValueAreaMode(self.value_area_mode),
            min_intraday_bars=default_min_intraday_bars(int(self.timeframe_minutes)),
            volume_filter_mode=VolumeFilterMode(self.volume_filter_mode),
            enable_regime_filter=bool(self.enable_atr_regime_filter),
            allowed_atr_pct_min=float(self.allowed_atr_pct_min),
            allowed_atr_pct_max=float(self.allowed_atr_pct_max),
            enable_bocpd=bool(self.enable_bocpd),
            bocpd_max_regime_age=int(self.bocpd_max_regime_age) if self.bocpd_max_regime_age is not None else None,
            min_breakout_atr=float(self.min_breakout_atr),
            stop_buffer_atr=float(self.stop_buffer_atr),
            min_stop_pct=float(self.min_stop_pct),
            max_stop_pct=float(self.max_stop_pct),
            reject_below_min_stop=(self.min_stop_policy == "reject"),
            rr=float(self.rr),
            enable_struct_cap=bool(self.enable_struct_cap),
            allow_continuation_entries=bool(self.allow_continuation_entries),
            enable_wave_exhaustion=bool(self.enable_wave_exhaustion),
            exhaustion_scale=float(self.exhaustion_scale),
            enable_serial_filter=bool(self.enable_serial_filter),
            serial_filter_scope=SerialFilterScope(self.serial_filter_scope),
            enable_scoring_kelly=use_kelly,
            include_wave_score_q6=bool(self.enable_wave_exhaustion),
            min_quality_score=int(self.min_quality_score),
            kelly_fraction_scale=FIXED_KELLY_FRACTION_SCALE,
            max_concurrent_positions=int(self.max_concurrent_positions),
            portfolio_risk_cap=float(self.portfolio_risk_cap),
            portfolio_risk_policy=PortfolioRiskPolicy(self.portfolio_risk_policy),
            max_trades_per_day_per_symbol=int(self.max_trades_per_day_per_symbol),
            symbol_loss_cooldown_bars=int(self.symbol_loss_cooldown_bars),
            max_account_drawdown_pct=float(self.max_account_drawdown_pct),
            compounding=compounding,
        )


class GianlucaWaveBacktestRequest(BaseModel):
    """Request body for triggering one controlled read-only offline backtest."""

    model_config = ConfigDict(extra="forbid")

    config: GianlucaWaveConfigModel | None = Field(default=None)
    save_config: bool = Field(default=False)
    cost_stress_2x: bool = Field(default=True)


def parameter_bounds_metadata() -> dict[str, Any]:
    """Return UI/client safety bounds metadata mirrored from ``GianlucaWaveConfigModel`` (v2)."""
    return {
        "whitelisted_symbols": list(WHITELISTED_PERP_SYMBOLS),
        "default_core_symbols": list(DEFAULT_CORE_SYMBOLS),
        "timeframe_minutes": [15, 60, 240],
        "direction_modes": ["both", "long_only", "short_only"],
        "window_days": {
            "min": MIN_WINDOW_DAYS,
            "max_15m": MAX_WINDOW_DAYS_15M,
            "max_1h_4h": MAX_WINDOW_DAYS_1H_4H,
        },
        "initial_equity": {"min": 50.0, "max": 1_000_000.0},
        "equity_modes": ["compound_live_equity", "fixed_base_equity"],
        "risk_sizing_modes": ["fixed", "scoring_kelly"],
        "max_equity_cap_usdt": {"min": 50.0, "max": 10_000_000.0, "nullable": True},
        "max_notional_per_symbol_usdt": {"min": 20.0, "max": 50_000_000.0, "nullable": True},
        "risk_per_trade_pct": {"min": 0.002, "max": 0.05},
        "max_risk_per_trade_pct": {"min": 0.002, "max": 0.05},
        "max_leverage": {
            "min": 1,
            "max": 30,
            "high_risk_warning_threshold": HIGH_LEVERAGE_WARNING_THRESHOLD,
        },
        "value_area_modes": ["intraday_expanding", "rolling_24h"],
        "min_stop_policies": ["clamp", "reject"],
        "volume_filter_modes": ["none", "contracting", "expanding"],
        "allowed_atr_pct_min": {"min": 0.0, "max": 95.0},
        "allowed_atr_pct_max": {"min": 5.0, "max": 100.0},
        "bocpd_max_regime_age": {"min": 5, "max": 240, "nullable": True},
        "min_breakout_atr": {"min": 0.0, "max": 1.5},
        "stop_buffer_atr": {"min": 0.0, "max": 2.0},
        "min_stop_pct": {"min": 0.002, "max": 0.05},
        "max_stop_pct": {"min": 0.01, "max": 0.15},
        "rr": {"min": 0.5, "max": 8.0},
        "exhaustion_scale": {"min": 0.10, "max": 1.00},
        "serial_filter_scopes": ["per_symbol", "portfolio"],
        "min_quality_score": {"min": 0, "max": 6},
        "max_concurrent_positions": {"min": 1, "max": 6},
        "portfolio_risk_cap": {"min": 0.01, "max": 0.15},
        "portfolio_risk_policies": ["scale_down", "reject"],
        "max_trades_per_day_per_symbol": {"min": 1, "max": 10},
        "symbol_loss_cooldown_bars": {"min": 0, "max": 96},
        "drawdown_bases": ["peak_equity", "initial_equity"],
        "max_account_drawdown_pct": {"min": 0.05, "max": 0.50},
        "drawdown_derisk_threshold_pct": {"min": 0.02, "max": 0.40},
        "drawdown_derisk_multiplier": {"min": 0.10, "max": 1.00},
    }


def _execution_assumptions_metadata(strat_cfg: ExpectancyStrategyConfig, timeframe_minutes: int) -> dict[str, Any]:
    """Read-only cost & backend safety invariants surfaced transparently to the UI."""
    c = strat_cfg.cost
    return {
        "entry_fee_bps": float(c.entry_fee_bps),
        "tp_fee_bps": float(c.tp_fee_bps),
        "sl_fee_bps": float(c.sl_fee_bps),
        "liquidation_fee_bps": float(c.liquidation_fee_bps),
        "slippage_bps": float(c.slippage_bps),
        "tp_slippage_bps": float(c.tp_slippage_bps),
        "tp_requires_strict_penetration": bool(c.tp_requires_strict_penetration),
        "leverage_safety_factor": FIXED_LEVERAGE_SAFETY_FACTOR,
        "kelly_fraction_scale": FIXED_KELLY_FRACTION_SCALE,
        "auto_min_intraday_bars": default_min_intraday_bars(int(timeframe_minutes)),
    }


def _migrate_stored_config_dict(raw: Mapping[str, Any]) -> dict[str, Any]:
    """Smoothly migrate persisted v1 config.json dicts to v2 schema (drops retired knobs, preserves intent)."""
    data = dict(raw)
    if "risk_sizing_mode" not in data and "enable_scoring_kelly" in data:
        data["risk_sizing_mode"] = "scoring_kelly" if bool(data["enable_scoring_kelly"]) else "fixed"
    if "min_stop_policy" not in data and "reject_below_min_stop" in data:
        data["min_stop_policy"] = "reject" if bool(data["reject_below_min_stop"]) else "clamp"
    if "enable_atr_regime_filter" not in data and "enable_regime_filter" in data:
        old_en = bool(data["enable_regime_filter"])
        old_min = float(data.get("allowed_atr_pct_min", 0.0))
        old_max = float(data.get("allowed_atr_pct_max", 100.0))
        if old_en and old_min <= 0.0 and old_max >= 100.0:
            data["enable_atr_regime_filter"] = False
            data["allowed_atr_pct_min"] = DEFAULT_ATR_FILTER_MIN
            data["allowed_atr_pct_max"] = DEFAULT_ATR_FILTER_MAX
        else:
            data["enable_atr_regime_filter"] = old_en

    # Drop v1-only retired/renamed keys before strict v2 validation
    for legacy_key in (
        "equity_allocation_pct",
        "leverage_safety_factor",
        "min_intraday_bars",
        "include_wave_score_q6",
        "kelly_fraction_scale",
        "enable_regime_filter",
        "enable_scoring_kelly",
        "reject_below_min_stop",
    ):
        data.pop(legacy_key, None)

    return data


def _empirical_risk_notice() -> dict[str, Any]:
    return {
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "historical_6y_status": "INSUFFICIENT",
        "isolated_from_live_books": ["S1", "S2", "S4"],
        "high_leverage_warning_threshold": HIGH_LEVERAGE_WARNING_THRESHOLD,
        "summary_code": "EXPLORATORY_OFFLINE_ONLY_NOT_CERTIFIED",
    }


def _default_config_from_yaml(yaml_path: Path = DEFAULT_YAML_PATH) -> tuple[GianlucaWaveConfigModel, ExpectancyStrategyConfig, dict[str, Any]]:
    if yaml_path.is_file():
        strat_cfg, venue_constraints, study_meta = load_config_yaml(yaml_path)
    else:
        strat_cfg = ExpectancyStrategyConfig()
        venue_constraints = {}
        study_meta = {}

    start_d = str(study_meta.get("oos_start") or DEFAULT_START_DATE)[:10]
    end_d = str(study_meta.get("oos_end") or DEFAULT_END_DATE)[:10]
    # Avoid exposing a no-op [0, 100] ATR filter as enabled by default
    is_noop_atr = float(strat_cfg.allowed_atr_pct_min) <= 0.0 and float(strat_cfg.allowed_atr_pct_max) >= 100.0
    atr_filter_enabled = bool(strat_cfg.enable_regime_filter) and not is_noop_atr
    atr_min = DEFAULT_ATR_FILTER_MIN if is_noop_atr else float(strat_cfg.allowed_atr_pct_min)
    atr_max = DEFAULT_ATR_FILTER_MAX if is_noop_atr else float(strat_cfg.allowed_atr_pct_max)

    model = GianlucaWaveConfigModel(
        symbols=list(strat_cfg.symbols),
        timeframe_minutes=strat_cfg.timeframe_minutes,  # type: ignore[arg-type]
        start_date=start_d,
        end_date=end_d,
        initial_equity=float(strat_cfg.initial_equity),
        direction_mode=str(strat_cfg.direction_mode),  # type: ignore[arg-type]
        equity_mode=str(strat_cfg.compounding.equity_mode),  # type: ignore[arg-type]
        risk_sizing_mode="scoring_kelly" if bool(strat_cfg.enable_scoring_kelly) else "fixed",
        risk_per_trade_pct=float(strat_cfg.base_risk_pct),
        max_risk_per_trade_pct=float(strat_cfg.max_risk_per_trade_pct),
        max_leverage=int(strat_cfg.max_leverage),
        rr=float(strat_cfg.rr),
        min_stop_pct=float(strat_cfg.min_stop_pct),
        max_stop_pct=float(strat_cfg.max_stop_pct),
        stop_buffer_atr=float(strat_cfg.stop_buffer_atr),
        min_breakout_atr=float(strat_cfg.min_breakout_atr),
        volume_filter_mode=str(strat_cfg.volume_filter_mode),  # type: ignore[arg-type]
        enable_struct_cap=bool(strat_cfg.enable_struct_cap),
        allow_continuation_entries=bool(strat_cfg.allow_continuation_entries),
        max_concurrent_positions=int(strat_cfg.max_concurrent_positions),
        portfolio_risk_cap=float(strat_cfg.portfolio_risk_cap),
        drawdown_basis=str(strat_cfg.compounding.drawdown_basis),  # type: ignore[arg-type]
        halt_on_max_drawdown=bool(strat_cfg.compounding.halt_on_max_drawdown),
        max_account_drawdown_pct=float(strat_cfg.max_account_drawdown_pct),
        enable_drawdown_risk_scaling=bool(strat_cfg.compounding.enable_drawdown_risk_scaling),
        drawdown_derisk_threshold_pct=float(strat_cfg.compounding.drawdown_derisk_threshold_pct),
        drawdown_derisk_multiplier=float(strat_cfg.compounding.drawdown_derisk_multiplier),
        max_equity_cap_usdt=strat_cfg.compounding.max_equity_cap_usdt,
        max_notional_per_symbol_usdt=strat_cfg.compounding.max_notional_per_symbol_usdt,
        value_area_mode=str(strat_cfg.value_area_mode),  # type: ignore[arg-type]
        min_stop_policy="reject" if bool(strat_cfg.reject_below_min_stop) else "clamp",
        enable_atr_regime_filter=atr_filter_enabled,
        allowed_atr_pct_min=atr_min,
        allowed_atr_pct_max=atr_max,
        enable_bocpd=bool(strat_cfg.enable_bocpd),
        bocpd_max_regime_age=strat_cfg.bocpd_max_regime_age,
        enable_wave_exhaustion=bool(strat_cfg.enable_wave_exhaustion),
        exhaustion_scale=float(strat_cfg.exhaustion_scale),
        enable_serial_filter=bool(strat_cfg.enable_serial_filter),
        serial_filter_scope=str(strat_cfg.serial_filter_scope),  # type: ignore[arg-type]
        min_quality_score=int(strat_cfg.min_quality_score),
        max_trades_per_day_per_symbol=int(strat_cfg.max_trades_per_day_per_symbol),
        symbol_loss_cooldown_bars=int(strat_cfg.symbol_loss_cooldown_bars),
        portfolio_risk_policy=str(strat_cfg.portfolio_risk_policy),  # type: ignore[arg-type]
    )
    return model, strat_cfg, {"venue_constraints": venue_constraints, "study_meta": study_meta}


def _probe_local_kline_symbols_ro(data_dir: Path) -> tuple[list[str], str | None]:
    """Sub-10ms read-only index skip-scan of ``minute_klines.db`` for whitelisted local symbols & latest date."""
    db_path = data_dir / MINUTE_DB_RELPATH
    if not db_path.is_file():
        return [], None
    try:
        with closing(sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True, timeout=2.0)) as conn:
            conn.execute("PRAGMA query_only = ON")
            rows = conn.execute(
                """
                WITH RECURSIVE syms(s) AS (
                    SELECT MIN(symbol) FROM klines_1m
                    UNION ALL
                    SELECT (SELECT MIN(symbol) FROM klines_1m WHERE symbol > s)
                    FROM syms WHERE s IS NOT NULL
                )
                SELECT s FROM syms WHERE s IS NOT NULL ORDER BY s
                """
            ).fetchall()
            syms = [str(r[0]).strip().upper() for r in rows if str(r[0]).strip().upper() in _WHITELIST_SET]
            latest_ts: int | None = None
            for sym in syms[:5]:
                max_row = conn.execute("SELECT MAX(ts) FROM klines_1m WHERE symbol = ?", (sym,)).fetchone()
                if max_row and max_row[0] is not None:
                    ts_val = int(max_row[0])
                    if latest_ts is None or ts_val > latest_ts:
                        latest_ts = ts_val
            latest_day = (
                datetime.fromtimestamp(latest_ts / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
                if latest_ts is not None
                else None
            )
            return syms, latest_day
    except sqlite3.Error:
        return [], None


def _atomic_write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    raw = json.dumps(sanitize_json_value(dict(payload)), ensure_ascii=False, indent=2, allow_nan=False)
    tmp_path.write_text(raw + "\n", encoding="utf-8")
    os.replace(tmp_path, path)


def get_config_view(data_dir: Path | str, *, yaml_path: Path = DEFAULT_YAML_PATH) -> dict[str, Any]:
    """Return active saved/default config, factory default config, safety bounds, and empirical risk notice."""
    root = Path(data_dir)
    default_model, template_cfg, _ = _default_config_from_yaml(yaml_path)
    local_syms, latest_local_day = _probe_local_kline_symbols_ro(root)

    if latest_local_day and latest_local_day > default_model.start_date:
        try:
            default_model = default_model.model_copy(update={"end_date": latest_local_day})
            GianlucaWaveConfigModel.model_validate(default_model.model_dump())
        except Exception:
            pass

    saved_path = root / CONFIG_RELPATH
    active_model = default_model
    source = "default_yaml"
    updated_at_utc: str | None = None

    if saved_path.is_file():
        try:
            stored = json.loads(saved_path.read_text(encoding="utf-8"))
            if isinstance(stored, Mapping) and isinstance(stored.get("config"), Mapping):
                migrated = _migrate_stored_config_dict(stored["config"])
                active_model = GianlucaWaveConfigModel.model_validate(migrated)
                source = "user_saved"
                updated_at_utc = str(stored.get("updated_at_utc") or "") or None
        except (OSError, ValueError):
            # Fall back safely to default YAML if saved file is corrupt
            active_model = default_model
            source = "default_yaml"
            updated_at_utc = None

    return sanitize_json_value(
        {
            "engine": ENGINE,
            "kind": KIND,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "schema_version": CONFIG_SCHEMA_VERSION,
            "source": source,
            "updated_at_utc": updated_at_utc,
            "spec_sha256": active_model.spec_sha256(),
            "high_leverage_warning": active_model.max_leverage > HIGH_LEVERAGE_WARNING_THRESHOLD,
            "config": active_model.model_dump(),
            "default_config": default_model.model_dump(),
            "bounds": parameter_bounds_metadata(),
            "execution_assumptions": _execution_assumptions_metadata(template_cfg, active_model.timeframe_minutes),
            "available_local_symbols": local_syms,
            "latest_local_date": latest_local_day,
            "empirical_risk_notice": _empirical_risk_notice(),
        }
    )


def save_config(
    data_dir: Path | str,
    config: GianlucaWaveConfigModel,
    *,
    yaml_path: Path = DEFAULT_YAML_PATH,
) -> dict[str, Any]:
    """Validate and atomically persist user config JSON under ``<data_dir>/research/gianluca_wave_expectancy/``."""
    root = Path(data_dir)
    validated = GianlucaWaveConfigModel.model_validate(config.model_dump())
    now_utc = datetime.now(timezone.utc).isoformat()
    spec_hash = validated.spec_sha256()

    record = {
        "schema_version": CONFIG_SCHEMA_VERSION,
        "engine": ENGINE,
        "kind": KIND,
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "updated_at_utc": now_utc,
        "spec_sha256": spec_hash,
        "config": validated.model_dump(),
    }
    _atomic_write_json(root / CONFIG_RELPATH, record)

    view = get_config_view(root, yaml_path=yaml_path)
    return sanitize_json_value({"ok": True, **view})


def reset_config(data_dir: Path | str, *, yaml_path: Path = DEFAULT_YAML_PATH) -> dict[str, Any]:
    """Reset user saved overrides back to factory YAML defaults."""
    root = Path(data_dir)
    saved_path = root / CONFIG_RELPATH
    if saved_path.is_file():
        saved_path.unlink()
    view = get_config_view(root, yaml_path=yaml_path)
    return sanitize_json_value({"ok": True, **view})


def evaluate_interactive_verdict(
    summary_1x: Mapping[str, Any],
    summary_2x: Mapping[str, Any] | None,
) -> tuple[str, list[str]]:
    """Fail-closed exploratory verdict: PASS_EXPLORATORY only when 1x/2x net > 0, Sharpe(2x) > 0, 0 liq, >= 30 trades."""
    reasons: list[str] = []
    trades = int(summary_1x.get("trades") or 0)
    ret_1x = float(summary_1x.get("total_return") or 0.0)
    liq_1x = int(summary_1x.get("liquidation_count") or 0)
    cb_1x = bool(summary_1x.get("circuit_breaker_triggered"))

    if trades < MIN_TRADES_EXPLORATORY:
        reasons.append(f"TRADES_BELOW_{MIN_TRADES_EXPLORATORY}({trades})")
    if not math.isfinite(ret_1x) or ret_1x <= 0.0:
        reasons.append("NET_RETURN_1X_NON_POSITIVE")
    if liq_1x > 0:
        reasons.append(f"LIQUIDATION_OCCURRED_1X({liq_1x})")
    if cb_1x:
        reasons.append("CIRCUIT_BREAKER_TRIGGERED")

    if summary_2x is None:
        reasons.append("COST_STRESS_2X_NOT_RUN")
    else:
        ret_2x = float(summary_2x.get("total_return") or 0.0)
        sharpe_2x = summary_2x.get("sharpe_annualized")
        liq_2x = int(summary_2x.get("liquidation_count") or 0)
        if not math.isfinite(ret_2x) or ret_2x <= 0.0:
            reasons.append("NET_RETURN_2X_NON_POSITIVE")
        if sharpe_2x is None or not math.isfinite(float(sharpe_2x)) or float(sharpe_2x) <= 0.0:
            reasons.append("SHARPE_2X_NON_POSITIVE")
        if liq_2x > 0:
            reasons.append(f"LIQUIDATION_OCCURRED_2X({liq_2x})")

    if reasons:
        return "INSUFFICIENT", reasons
    return "PASS_EXPLORATORY", []


def _append_run_summary(data_dir: Path, entry: Mapping[str, Any]) -> None:
    runs_path = data_dir / RUNS_RELPATH
    runs_path.parent.mkdir(parents=True, exist_ok=True)
    line = json.dumps(sanitize_json_value(dict(entry)), ensure_ascii=False, allow_nan=False)
    with runs_path.open("a", encoding="utf-8") as fh:
        fh.write(line + "\n")


def list_runs(data_dir: Path | str, *, limit: int = 20) -> dict[str, Any]:
    """Read-only listing of recent completed Gianluca Wave exploratory backtest summaries."""
    root = Path(data_dir)
    runs_path = root / RUNS_RELPATH
    cap = max(1, min(100, int(limit)))
    entries: list[dict[str, Any]] = []
    if runs_path.is_file():
        try:
            lines = runs_path.read_text(encoding="utf-8").splitlines()
            for raw_line in reversed(lines):
                if len(entries) >= cap:
                    break
                text = raw_line.strip()
                if not text:
                    continue
                try:
                    parsed = json.loads(text)
                except ValueError:
                    continue
                if isinstance(parsed, dict):
                    entries.append(parsed)
        except OSError:
            entries = []
    return sanitize_json_value(
        {
            "engine": ENGINE,
            "kind": KIND,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "count": len(entries),
            "runs": entries,
        }
    )


def run_interactive_backtest(
    data_dir: Path | str,
    req: GianlucaWaveBacktestRequest | None = None,
    *,
    yaml_path: Path = DEFAULT_YAML_PATH,
    dataset_override: LocalPerpetualDataset | None = None,
) -> dict[str, Any]:
    """Execute one controlled read-only offline backtest under a non-blocking single-flight lock."""
    if not _BACKTEST_LOCK.acquire(blocking=False):
        raise BacktestInProgressError("Another Gianluca Wave backtest is currently running; retry shortly.")

    t0 = time.perf_counter()
    try:
        root = Path(data_dir)
        request = req or GianlucaWaveBacktestRequest()
        _, template_cfg, meta = _default_config_from_yaml(yaml_path)
        venue_constraints = meta.get("venue_constraints") or None

        if request.config is not None:
            active_model = GianlucaWaveConfigModel.model_validate(request.config.model_dump())
            if request.save_config:
                save_config(root, active_model, yaml_path=yaml_path)
        else:
            view = get_config_view(root, yaml_path=yaml_path)
            active_model = GianlucaWaveConfigModel.model_validate(view["config"])

        strat_cfg_1x = active_model.to_strategy_config(template_cfg)
        start_ms = iso_day_to_utc_ms(active_model.start_date, end_of_day=False)
        end_ms = iso_day_to_utc_ms(active_model.end_date, end_of_day=True)

        if dataset_override is not None:
            dataset = dataset_override
        else:
            try:
                dataset = load_local_perpetual_dataset(
                    root,
                    active_model.symbols,
                    timeframe_minutes=active_model.timeframe_minutes,
                    start_ts_ms=start_ms,
                    end_ts_ms=end_ms,
                )
            except FileNotFoundError as exc:
                raise BacktestDataError(str(exc)) from exc

        total_bars = sum(len(ser) for ser in dataset.bars_by_symbol.values())
        if total_bars == 0:
            raise BacktestDataError(
                f"No complete {active_model.timeframe_minutes}m bars found for {active_model.symbols} "
                f"in [{active_model.start_date}, {active_model.end_date}]"
            )

        now_dt = datetime.now(timezone.utc)
        spec_hash = active_model.spec_sha256()
        run_id = f"GW-{now_dt.strftime('%Y%m%dT%H%M%SZ')}-{spec_hash[:8]}"

        feature_cache: dict[tuple[Any, ...], Any] = {}
        res_1x = run_expectancy_backtest(
            dataset.bars_by_symbol,
            dataset.funding_by_symbol,
            strat_cfg_1x,
            venue_constraints=venue_constraints,
            contract_types=dataset.contract_types,
            record_id=run_id,
            precomputed_cache=feature_cache,
        )

        res_2x: dict[str, Any] | None = None
        if request.cost_stress_2x:
            strat_cfg_2x = replace(strat_cfg_1x, cost=strat_cfg_1x.cost.with_multiplier(2.0))
            res_2x = run_expectancy_backtest(
                dataset.bars_by_symbol,
                dataset.funding_by_symbol,
                strat_cfg_2x,
                venue_constraints=venue_constraints,
                contract_types=dataset.contract_types,
                record_id=f"{run_id}-2x",
                precomputed_cache=feature_cache,
            )

        s1 = res_1x["summary"]
        s2 = res_2x["summary"] if res_2x is not None else None
        verdict, verdict_reasons = evaluate_interactive_verdict(s1, s2)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        cb_date_1x: str | None = None
        if s1.get("circuit_breaker_ts_ms") is not None:
            cb_date_1x = datetime.fromtimestamp(
                int(s1["circuit_breaker_ts_ms"]) / 1000.0, tz=timezone.utc
            ).strftime("%Y-%m-%d")

        run_summary_record = {
            "run_id": run_id,
            "created_at_utc": now_dt.isoformat(),
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "spec_sha256": spec_hash,
            "symbols": list(active_model.symbols),
            "timeframe_minutes": active_model.timeframe_minutes,
            "direction_mode": active_model.direction_mode,
            "window": [active_model.start_date, active_model.end_date],
            "equity_mode": active_model.equity_mode,
            "cost_stress_2x": bool(request.cost_stress_2x),
            "initial_equity": active_model.initial_equity,
            "final_equity_1x": s1.get("final_equity"),
            "final_equity_2x": s2.get("final_equity") if s2 else None,
            "total_return_1x": s1.get("total_return"),
            "total_return_2x": s2.get("total_return") if s2 else None,
            "sharpe_1x": s1.get("sharpe_annualized"),
            "sharpe_2x": s2.get("sharpe_annualized") if s2 else None,
            "max_drawdown_1x": s1.get("max_drawdown"),
            "trades": s1.get("trades"),
            "win_rate": s1.get("win_rate"),
            "payoff_ratio": s1.get("payoff_ratio"),
            "liquidation_count": s1.get("liquidation_count"),
            "step_min_notional_rejections": s1.get("step_min_notional_rejections"),
            "circuit_breaker_triggered": s1.get("circuit_breaker_triggered"),
            "circuit_breaker_date": cb_date_1x,
            "funding_status": res_1x["funding_diagnostics"].get("status"),
            "verdict": verdict,
            "verdict_reasons": verdict_reasons,
            "elapsed_ms": elapsed_ms,
        }
        _append_run_summary(root, run_summary_record)

        payload = {
            "run_id": run_id,
            "created_at_utc": now_dt.isoformat(),
            "engine": ENGINE,
            "kind": KIND,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "spec_sha256": spec_hash,
            "config": active_model.model_dump(),
            "window": [active_model.start_date, active_model.end_date],
            "symbols_active": res_1x["symbols_active"],
            "high_leverage_warning": active_model.max_leverage > HIGH_LEVERAGE_WARNING_THRESHOLD,
            "verdict": verdict,
            "verdict_reasons": verdict_reasons,
            "cost_1x": s1,
            "cost_2x": s2,
            "circuit_breaker_date_1x": cb_date_1x,
            "equity_curve_1x": res_1x.get("equity_curve") or [],
            "equity_curve_2x": (res_2x.get("equity_curve") or []) if res_2x is not None else [],
            "funding_diagnostics": res_1x["funding_diagnostics"],
            "counters": res_1x["counters"],
            "compounding_diagnostics": {
                "equity_mode": s1.get("equity_mode"),
                "drawdown_basis": s1.get("drawdown_basis"),
                "halt_on_max_drawdown": s1.get("halt_on_max_drawdown"),
                "peak_equity": s1.get("peak_equity"),
                "bracket_leverage_downgrades": s1.get("bracket_leverage_downgrades"),
                "clamped_by_max_notional_per_symbol": s1.get("clamped_by_max_notional_per_symbol"),
                "derisked_entries_by_drawdown": s1.get("derisked_entries_by_drawdown"),
                "step_min_notional_rejections_by_symbol": s1.get("step_min_notional_rejections_by_symbol"),
                "symbols_unlocked_after_compounding": s1.get("symbols_unlocked_after_compounding"),
                "would_halt_ts_ms": s1.get("would_halt_ts_ms"),
                "circuit_breaker_peak_equity": s1.get("circuit_breaker_peak_equity"),
                "circuit_breaker_threshold_equity": s1.get("circuit_breaker_threshold_equity"),
            },
            "execution_elapsed_ms": elapsed_ms,
            "execution_assumptions": _execution_assumptions_metadata(strat_cfg_1x, active_model.timeframe_minutes),
            "empirical_risk_notice": _empirical_risk_notice(),
        }
        return sanitize_json_value(payload)
    finally:
        _BACKTEST_LOCK.release()


__all__ = [
    "BacktestDataError",
    "BacktestInProgressError",
    "CONFIG_RELPATH",
    "DEFAULT_END_DATE",
    "DEFAULT_START_DATE",
    "DEFAULT_YAML_PATH",
    "GianlucaWaveBacktestRequest",
    "GianlucaWaveConfigModel",
    "HIGH_LEVERAGE_WARNING_THRESHOLD",
    "MAX_WINDOW_DAYS_15M",
    "MAX_WINDOW_DAYS_1H_4H",
    "MIN_TRADES_EXPLORATORY",
    "MIN_WINDOW_DAYS",
    "RUNS_RELPATH",
    "WHITELISTED_PERP_SYMBOLS",
    "evaluate_interactive_verdict",
    "get_config_view",
    "list_runs",
    "parameter_bounds_metadata",
    "reset_config",
    "run_interactive_backtest",
    "sanitize_json_value",
    "save_config",
]
