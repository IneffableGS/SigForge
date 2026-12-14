"""Multi-symbol strictly causal event-driven simulator for Gianluca Wave Expectancy.

Enforces:
- Strict bar-close decision (`t`) -> next-bar open execution (`t+1`) with directional slippage & fees.
- Worst-case intrabar exit priority: Liquidation -> Stop Loss -> Structure Boundary / Take Profit.
- Maker TP requires strict price penetration when configured (never optimistic touch-only fill).
- Strict causality on ``SerialLossTracker`` and ``CausalKellySizer``: only closed trades with
  ``exit_ts <= bar_close_ts[t]`` are ever readable; in-flight trades are never peeked at.
- Real historical funding settlement accrual (supports 1h/2h/4h/8h mixed cadences, zero silent 0 fill).
- Multi-bar gap protection (resets structure/VA, conservatively settles pre-gap open positions).
- Portfolio-level guardrails: concurrency cap, deterministic tie-break, 5% risk cap, daily symbol cap,
  loss cooldown, Decimal step/min_notional validation, and 20% account drawdown hard circuit breaker.
"""

from __future__ import annotations

import bisect
import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np

from sigforge.contracts.funding_semantics import (
    FundingCoverageStatus,
    FundingStatus,
    summarize_funding_window,
)
from sigforge.contracts.risk_metrics import (
    MetricsSemantics,
    cagr,
    calmar,
    max_drawdown_from_equity,
    sharpe,
    sortino,
)
from sigforge.indicators.moving_averages import sma as compute_sma
from sigforge.indicators.series import DAY_MS, MINUTE_MS, OHLCVSeries
from sigforge.layer7_evolution.research.bootstrap import moving_block_bootstrap
from sigforge.layer7_evolution.research.data_hygiene import (
    DataHygieneSummary,
    build_tradable_mask,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    ENGINE,
    KIND,
    DirectionMode,
    DrawdownBasis,
    ExecutionCostConfig,
    ExpectancyStrategyConfig,
    PerpetualVenueConstraint,
    PortfolioRiskPolicy,
    SerialFilterScope,
    VolumeFilterMode,
    resolve_venue_constraint,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.margin import (
    compute_dynamic_isolated_leverage,
    compute_effective_equity,
    compute_isolated_leverage,
    compute_isolated_liquidation_price,
    quantize_order_quantity,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.regime import (
    RegimeSnapshot,
    compute_causal_regime_series,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.structure import (
    StructureWaveSnapshot,
    TrendDirection,
    WavePhase,
    compute_causal_structure_wave_series,
)
from sigforge.layer7_evolution.research.validation_diagnostics import (
    single_run_validation_diagnostics,
)

HOUR_MS = 3_600_000


@dataclass(frozen=True)
class PendingEntrySignal:
    """Signal confirmed at closed bar ``t`` queued for ``t+1`` open execution."""

    symbol: str
    side: str  # "long" | "short"
    signal_ts: int
    signal_close_ts: int
    raw_stop_price: float
    struct_cap_price: float
    atr_value: float
    atr_percentile: float
    regime_age: int
    wave_leg_count: int
    is_exhausted: bool
    cycle_id: int
    quality_score: int
    quote_volume_24h: float
    is_recovery_signal: bool


@dataclass
class ActivePosition:
    """In-flight live or virtual isolated-margin position."""

    trade_id: int
    symbol: str
    side: str
    entry_ts: int
    entry_price: float
    qty: float
    notional: float
    stop_price: float
    tp_price: float
    struct_cap_price: float
    stop_dist: float
    isolated_leverage: int
    initial_margin: float
    isolated_wallet_balance: float
    liq_price: float
    risk_amount_1r: float
    entry_fee: float
    entry_slippage: float
    quality_score: int
    cycle_id: int
    is_virtual: bool
    last_funding_ts: int
    funding_pnl: float = 0.0
    funding_settlements: int = 0
    active_days: set[int] = field(default_factory=set)
    maint_margin_rate: float | None = None
    maint_amount: float | None = None
    leverage_bracket: int = 1


@dataclass(frozen=True)
class ClosedTradeRecord:
    """Closed live or virtual trade record with full cost & funding decomposition."""

    trade_id: int
    symbol: str
    side: str
    entry_ts: int
    exit_ts: int
    entry_price: float
    exit_price: float
    qty: float
    notional: float
    stop_price: float
    tp_price: float
    stop_dist: float
    isolated_leverage: int
    initial_margin: float
    liq_price_at_exit: float
    exit_reason: str
    gross_pnl: float
    fee_paid: float
    slippage_paid: float
    funding_pnl: float
    net_pnl: float
    r_multiple: float
    risk_amount_1r: float
    quality_score: int
    cycle_id: int
    is_virtual: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "trade_id": self.trade_id,
            "symbol": self.symbol,
            "side": self.side,
            "entry_ts": self.entry_ts,
            "exit_ts": self.exit_ts,
            "entry_price": round(self.entry_price, 8),
            "exit_price": round(self.exit_price, 8),
            "qty": round(self.qty, 8),
            "notional": round(self.notional, 6),
            "stop_dist": round(self.stop_dist, 6),
            "isolated_leverage": self.isolated_leverage,
            "exit_reason": self.exit_reason,
            "gross_pnl": round(self.gross_pnl, 6),
            "fee_paid": round(self.fee_paid, 6),
            "slippage_paid": round(self.slippage_paid, 6),
            "funding_pnl": round(self.funding_pnl, 6),
            "net_pnl": round(self.net_pnl, 6),
            "r_multiple": round(self.r_multiple, 6),
            "quality_score": self.quality_score,
            "cycle_id": self.cycle_id,
            "is_virtual": self.is_virtual,
        }


class SerialLossTracker:
    """Strictly causal shadow recovery tracker reading ONLY closed trades with ``exit_ts <= decision_ts``."""

    def __init__(self, scope: SerialFilterScope) -> None:
        self._scope = scope
        self._closed_outcomes: dict[str, list[tuple[int, float]]] = {}
        self._recovery_consumed_until_ts: dict[str, int] = {}

    def _key(self, symbol: str) -> str:
        return symbol if self._scope is SerialFilterScope.PER_SYMBOL else "__PORTFOLIO__"

    def record_closed_outcome(self, symbol: str, exit_ts: int, net_pnl: float) -> None:
        """Record a completed trade outcome (live or virtual) at its exact ``exit_ts``."""
        key = self._key(symbol)
        self._closed_outcomes.setdefault(key, []).append((int(exit_ts), float(net_pnl)))

    def _causal_history(self, symbol: str, decision_ts: int) -> list[tuple[int, float]]:
        key = self._key(symbol)
        rows = self._closed_outcomes.get(key)
        if not rows:
            return []
        return [r for r in rows if r[0] <= int(decision_ts)]

    def is_dormant(self, symbol: str, decision_ts: int) -> bool:
        """True iff the latest closed outcome at ``exit_ts <= decision_ts`` was a loss (<= 0)."""
        hist = self._causal_history(symbol, decision_ts)
        if not hist:
            return False
        return hist[-1][1] <= 0.0

    def is_first_win_recovery(self, symbol: str, decision_ts: int) -> bool:
        """True iff the latest closed outcome won after a prior loss and has not yet been consumed."""
        hist = self._causal_history(symbol, decision_ts)
        if len(hist) < 2:
            return False
        last_ts, last_pnl = hist[-1]
        prev_pnl = hist[-2][1]
        if not (last_pnl > 0.0 and prev_pnl <= 0.0):
            return False
        key = self._key(symbol)
        consumed_ts = self._recovery_consumed_until_ts.get(key, -1)
        return last_ts > consumed_ts

    def consume_recovery(self, symbol: str, decision_ts: int) -> None:
        """Mark the current post-loss recovery win as consumed by a live entry."""
        hist = self._causal_history(symbol, decision_ts)
        if hist:
            self._recovery_consumed_until_ts[self._key(symbol)] = hist[-1][0]


class CausalKellySizer:
    """Strictly causal rolling/expanding fractional Kelly sizer (reads only ``exit_ts <= decision_ts``)."""

    def __init__(self, config: ExpectancyStrategyConfig) -> None:
        self._cfg = config
        self._closed_live: list[tuple[int, float]] = []

    def record_closed_live_trade(self, exit_ts: int, net_pnl: float) -> None:
        self._closed_live.append((int(exit_ts), float(net_pnl)))

    def snapshot_stats(self, decision_ts: int) -> tuple[int, float, float]:
        """Return ``(n_closed, win_rate, kelly_f)`` using strictly ``exit_ts <= decision_ts``."""
        causal = [pnl for ts, pnl in self._closed_live if ts <= int(decision_ts)]
        if self._cfg.kelly_window_trades is not None and len(causal) > self._cfg.kelly_window_trades:
            causal = causal[-self._cfg.kelly_window_trades :]
        n = len(causal)
        if n == 0:
            return 0, 0.0, 0.0
        wins = sum(1 for pnl in causal if pnl > 0.0)
        win_rate = wins / float(n)
        kelly_f = win_rate - (1.0 - win_rate) / float(self._cfg.rr)
        return n, win_rate, kelly_f

    def compute_risk_pct(
        self,
        *,
        decision_ts: int,
        quality_score: int,
        is_exhausted: bool,
    ) -> tuple[float, dict[str, float]]:
        """Compute per-trade risk fraction strictly causally at ``decision_ts``."""
        n_closed, win_rate, kelly_f = self.snapshot_stats(decision_ts)

        if not self._cfg.enable_scoring_kelly:
            raw_risk = float(self._cfg.base_risk_pct)
        else:
            max_pts = 6 if (self._cfg.include_wave_score_q6 and self._cfg.enable_wave_exhaustion) else 5
            score_mult = 0.5 + 0.5 * (min(max(quality_score, 0), max_pts) / float(max_pts))
            if n_closed < self._cfg.min_trades_for_kelly or kelly_f <= 0.0:
                raw_risk = float(self._cfg.base_risk_pct) * score_mult
            else:
                raw_risk = float(kelly_f) * float(self._cfg.kelly_fraction_scale) * score_mult
            raw_risk = min(raw_risk, float(self._cfg.max_risk_per_trade_pct))

        if self._cfg.enable_wave_exhaustion and is_exhausted:
            raw_risk *= float(self._cfg.exhaustion_scale)

        final_risk = min(max(0.0, raw_risk), float(self._cfg.max_risk_per_trade_pct))
        diag = {
            "n_closed": float(n_closed),
            "win_rate": float(win_rate),
            "kelly_f": float(kelly_f),
            "risk_pct": float(final_risk),
        }
        return final_risk, diag


@dataclass
class _SymbolPrecomputed:
    symbol: str
    series: OHLCVSeries
    tradable_mask: np.ndarray
    atr: np.ndarray
    vol_sma: np.ndarray
    quote_vol_24h: np.ndarray
    regimes: list[RegimeSnapshot]
    waves: list[StructureWaveSnapshot]
    ts_to_idx: dict[int, int]
    funding_ts: list[int]
    funding_rates: list[float]
    funding_pairs: tuple[tuple[int, float], ...]
    constraint: PerpetualVenueConstraint


def _precompute_rolling_quote_volume_24h(series: OHLCVSeries) -> np.ndarray:
    """Strictly causal 24h rolling quote volume sum for deterministic tie-breaking."""
    n = len(series)
    qvol = (
        np.asarray(series.quote_volume, dtype=np.float64)
        if series.quote_volume is not None
        else np.asarray(series.close, dtype=np.float64) * np.asarray(series.volume, dtype=np.float64)
    )
    qvol = np.where(np.isfinite(qvol) & (qvol > 0.0), qvol, 0.0)
    win = max(1, (24 * 60) // int(series.timeframe_minutes))
    cs = np.cumsum(qvol)
    out = np.empty(n, dtype=np.float64)
    for i in range(n):
        out[i] = cs[i] if i < win else (cs[i] - cs[i - win])
    return out


def _apply_funding_settlements(
    pos: ActivePosition,
    *,
    bar_close_ts: int,
    funding_ts: Sequence[int],
    funding_rates: Sequence[float],
    constraint: PerpetualVenueConstraint,
) -> float:
    """Accrue all real funding settlements in ``(pos.last_funding_ts, bar_close_ts]``."""
    if not funding_ts:
        pos.last_funding_ts = int(bar_close_ts)
        return 0.0
    lo_idx = bisect.bisect_right(funding_ts, int(pos.last_funding_ts))
    hi_idx = bisect.bisect_right(funding_ts, int(bar_close_ts))
    cash_delta = 0.0
    for k in range(lo_idx, hi_idx):
        rate = float(funding_rates[k])
        if not math.isfinite(rate):
            continue
        # Long pays positive funding; short receives positive funding
        cash = (-pos.notional * rate) if pos.side == "long" else (pos.notional * rate)
        cash_delta += cash
        pos.funding_settlements += 1
    pos.last_funding_ts = int(bar_close_ts)
    if cash_delta != 0.0:
        pos.funding_pnl += cash_delta
        pos.isolated_wallet_balance += cash_delta
        pos.liq_price = compute_isolated_liquidation_price(
            pos.side,
            entry_price=pos.entry_price,
            qty=pos.qty,
            isolated_wallet_balance=pos.isolated_wallet_balance,
            constraint=constraint,
            maint_margin_rate=pos.maint_margin_rate,
            maint_amount=pos.maint_amount,
        )
    return cash_delta


def _settle_position_exit(
    pos: ActivePosition,
    *,
    exit_ts: int,
    raw_exit_price: float,
    exit_reason: str,
    cost: ExecutionCostConfig,
) -> ClosedTradeRecord:
    """Finalize gross/fee/slippage/funding/net PnL for a closed position."""
    slip_rate = cost.effective_tp_slippage_rate() if exit_reason == "TAKE_PROFIT" else cost.effective_slippage_rate()
    if exit_reason == "LIQUIDATION":
        fill_price = float(raw_exit_price)
        exit_slip = 0.0
        exit_fee = abs(pos.qty * fill_price) * cost.effective_liq_fee_rate()
    else:
        if pos.side == "long":
            fill_price = float(raw_exit_price) * (1.0 - slip_rate)
            exit_slip = abs(pos.qty * (float(raw_exit_price) - fill_price))
        else:
            fill_price = float(raw_exit_price) * (1.0 + slip_rate)
            exit_slip = abs(pos.qty * (fill_price - float(raw_exit_price)))
        fee_rate = cost.effective_tp_fee_rate() if exit_reason == "TAKE_PROFIT" else cost.effective_sl_fee_rate()
        exit_fee = abs(pos.qty * fill_price) * fee_rate

    if pos.side == "long":
        gross_pnl = (fill_price - pos.entry_price) * pos.qty
    else:
        gross_pnl = (pos.entry_price - fill_price) * pos.qty

    total_fee = pos.entry_fee + exit_fee
    total_slip = pos.entry_slippage + exit_slip
    net_pnl = gross_pnl - total_fee + pos.funding_pnl

    if exit_reason == "LIQUIDATION":
        # Isolated margin caps loss at initial_margin + entry_fee (never negative wallet spill)
        max_isolated_loss = -(pos.initial_margin + pos.entry_fee)
        if net_pnl < max_isolated_loss:
            net_pnl = max_isolated_loss
            gross_pnl = net_pnl + total_fee - pos.funding_pnl

    r_mult = (net_pnl / pos.risk_amount_1r) if pos.risk_amount_1r > 0.0 else 0.0
    return ClosedTradeRecord(
        trade_id=pos.trade_id,
        symbol=pos.symbol,
        side=pos.side,
        entry_ts=pos.entry_ts,
        exit_ts=int(exit_ts),
        entry_price=pos.entry_price,
        exit_price=fill_price,
        qty=pos.qty,
        notional=pos.notional,
        stop_price=pos.stop_price,
        tp_price=pos.tp_price,
        stop_dist=pos.stop_dist,
        isolated_leverage=pos.isolated_leverage,
        initial_margin=pos.initial_margin,
        liq_price_at_exit=pos.liq_price,
        exit_reason=exit_reason,
        gross_pnl=gross_pnl,
        fee_paid=total_fee,
        slippage_paid=total_slip,
        funding_pnl=pos.funding_pnl,
        net_pnl=net_pnl,
        r_multiple=r_mult,
        risk_amount_1r=pos.risk_amount_1r,
        quality_score=pos.quality_score,
        cycle_id=pos.cycle_id,
        is_virtual=pos.is_virtual,
    )


def _evaluate_bar_exit(
    pos: ActivePosition,
    *,
    bar_open: float,
    bar_high: float,
    bar_low: float,
    bar_close_ts: int,
    cost: ExecutionCostConfig,
    is_gap_bar: bool,
) -> tuple[str, float] | None:
    """Evaluate intrabar exits in STRICT conservative order: Liquidation -> Stop Loss -> Struct/TP.

    ``pos.struct_cap_price`` is strictly frozen from pre-entry causal state (never mutated by
    the current bar's own high/low, preventing any intrabar lookahead).
    """
    eff_cap = pos.struct_cap_price

    if pos.side == "long":
        # 1. Liquidation (highest priority)
        if pos.liq_price > 0.0 and bar_low <= pos.liq_price:
            return "LIQUIDATION", min(bar_open, pos.liq_price)
        # 2. Stop Loss
        if bar_low <= pos.stop_price:
            return "STOP_LOSS", min(bar_open, pos.stop_price)
        # 2b. Forced exit across multi-bar timestamp gap (never pretend continuous fill across 120h gap)
        if is_gap_bar:
            return "GAP_FORCED_EXIT", bar_open
        # 3. Structure cap / Take Profit (Maker TP requires strict penetration when configured)
        tp_hit = (bar_high > pos.tp_price) if cost.tp_requires_strict_penetration else (bar_high >= pos.tp_price)
        cap_hit = math.isfinite(eff_cap) and bar_high >= eff_cap
        if tp_hit and cap_hit:
            if eff_cap <= pos.tp_price:
                return "STRUCT_CAP", eff_cap if bar_open <= eff_cap else bar_open
            return "TAKE_PROFIT", pos.tp_price
        if cap_hit:
            return "STRUCT_CAP", eff_cap if bar_open <= eff_cap else bar_open
        if tp_hit:
            return "TAKE_PROFIT", pos.tp_price
        return None

    # Short side (exact symmetric mirror)
    if math.isfinite(pos.liq_price) and bar_high >= pos.liq_price:
        return "LIQUIDATION", max(bar_open, pos.liq_price)
    if bar_high >= pos.stop_price:
        return "STOP_LOSS", max(bar_open, pos.stop_price)
    if is_gap_bar:
        return "GAP_FORCED_EXIT", bar_open
    tp_hit = (bar_low < pos.tp_price) if cost.tp_requires_strict_penetration else (bar_low <= pos.tp_price)
    cap_hit = math.isfinite(eff_cap) and bar_low <= eff_cap
    if tp_hit and cap_hit:
        if eff_cap >= pos.tp_price:
            return "STRUCT_CAP", eff_cap if bar_open >= eff_cap else bar_open
        return "TAKE_PROFIT", pos.tp_price
    if cap_hit:
        return "STRUCT_CAP", eff_cap if bar_open >= eff_cap else bar_open
    if tp_hit:
        return "TAKE_PROFIT", pos.tp_price
    return None


def _in_macro_blackout(ts_ms: int, windows: Sequence[tuple[int, int]]) -> bool:
    for lo, hi in windows:
        if lo <= ts_ms <= hi:
            return True
    return False


def _passes_volume_filter(
    mode: VolumeFilterMode,
    vol_curr: float,
    vol_prev: float,
    vol_sma: float,
) -> bool:
    if mode is VolumeFilterMode.NONE:
        return True
    if not (math.isfinite(vol_curr) and math.isfinite(vol_prev)):
        return False
    if mode is VolumeFilterMode.CONTRACTING:
        below_prev = vol_curr < vol_prev
        below_sma = math.isfinite(vol_sma) and (vol_curr < vol_sma)
        return below_prev or below_sma
    # EXPANDING
    above_prev = vol_curr > vol_prev
    above_sma = (not math.isfinite(vol_sma)) or (vol_curr > vol_sma)
    return above_prev and above_sma


def _summarize_funding_coverage(
    active_days_by_symbol: Mapping[str, set[int]],
    precomputed: Mapping[str, _SymbolPrecomputed],
) -> dict[str, Any]:
    """Audit active-day funding coverage via ``contracts.funding_semantics`` (never silent 0)."""
    total_slots = 0
    observed_slots = 0
    zero_rate_slots = 0
    missing_slots = 0
    unknown_iv_slots = 0
    mixed_iv_slots = 0
    observed_ivs: set[float] = set()
    missing_syms: set[str] = set()

    for sym, days in sorted(active_days_by_symbol.items()):
        pairs = precomputed[sym].funding_pairs
        for day_id in sorted(days):
            total_slots += 1
            lo_ms = int(day_id) * DAY_MS
            hi_ms = lo_ms + DAY_MS
            summary = summarize_funding_window(pairs, lo_ms, hi_ms)
            if summary.status is FundingStatus.MISSING:
                missing_slots += 1
                missing_syms.add(sym)
            elif summary.status is FundingStatus.ZERO_RATE:
                zero_rate_slots += 1
            else:
                observed_slots += 1
            if summary.interval_status is FundingStatus.UNKNOWN_INTERVAL:
                unknown_iv_slots += 1
            elif summary.interval_status is FundingStatus.MIXED_INTERVAL:
                mixed_iv_slots += 1
            if summary.inferred_interval_hours is not None:
                observed_ivs.add(summary.inferred_interval_hours)

    if total_slots == 0:
        status = FundingCoverageStatus.NO_POSITIONS
        cov_ratio: float | None = None
    elif missing_slots == 0:
        status = FundingCoverageStatus.COMPLETE
        cov_ratio = 1.0
    elif missing_slots == total_slots:
        status = FundingCoverageStatus.NO_FUNDING_DATA
        cov_ratio = 0.0
    else:
        status = FundingCoverageStatus.PARTIAL_MISSING
        cov_ratio = round((observed_slots + zero_rate_slots) / total_slots, 6)

    return {
        "status": str(status),
        "total_active_day_slots": total_slots,
        "observed_slots": observed_slots,
        "zero_rate_slots": zero_rate_slots,
        "missing_slots": missing_slots,
        "unknown_interval_slots": unknown_iv_slots,
        "mixed_interval_slots": mixed_iv_slots,
        "observed_intervals_hours": sorted(observed_ivs),
        "funding_interval_source": "inferred",
        "coverage_ratio": cov_ratio,
        "has_silent_zero_fallback": missing_slots > 0,
        "missing_symbols_sample": sorted(missing_syms)[:10],
        "diagnostic_only": True,
        "schema_mutation": False,
    }


def _file_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _symbol_regime_cache_key(
    sym: str,
    ser: OHLCVSeries,
    cfg: ExpectancyStrategyConfig,
) -> tuple[Any, ...]:
    """Deterministic key for causal ATR + ATR percentile + BOCPD series."""
    return (
        "regime",
        sym,
        int(ser.ts[0]) if len(ser) else -1,
        int(ser.ts[-1]) if len(ser) else -1,
        len(ser),
        cfg.timeframe_minutes,
        cfg.atr_period,
        cfg.atr_percentile_window,
        cfg.enable_bocpd,
        str(cfg.bocpd_observation),
        cfg.bocpd_hazard_lambda,
        cfg.bocpd_max_run_length,
        cfg.bocpd_prior_mu,
        cfg.bocpd_prior_kappa,
        cfg.bocpd_prior_alpha,
        cfg.bocpd_prior_beta,
    )


def _symbol_wave_cache_key(
    sym: str,
    ser: OHLCVSeries,
    cfg: ExpectancyStrategyConfig,
) -> tuple[Any, ...]:
    """Deterministic key for causal Value Area + Wave State Machine + volume SMA (independent of BOCPD)."""
    return (
        "wave",
        sym,
        int(ser.ts[0]) if len(ser) else -1,
        int(ser.ts[-1]) if len(ser) else -1,
        len(ser),
        cfg.timeframe_minutes,
        cfg.atr_period,
        str(cfg.value_area_mode),
        cfg.value_area_bins,
        cfg.value_area_pct,
        cfg.min_intraday_bars,
        cfg.min_prev_day_bars,
        cfg.struct_lookback_bars,
        cfg.struct_fallback_bars,
        cfg.k_atr,
        cfg.exhaustion_leg_threshold,
        cfg.exhaustion_momentum_leg,
        cfg.exhaustion_momentum_ratio,
        cfg.volume_sma_window,
    )


class MultiSymbolExpectancySimulator:
    """Synchronous multi-symbol event-driven simulator for Gianluca Wave Expectancy."""

    def __init__(
        self,
        bars_by_symbol: Mapping[str, OHLCVSeries],
        funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]] | None,
        config: ExpectancyStrategyConfig,
        *,
        venue_constraints: Mapping[str, PerpetualVenueConstraint] | None = None,
        contract_types: Mapping[str, Any] | None = None,
        precomputed_cache: dict[tuple[Any, ...], Any] | None = None,
    ) -> None:
        self._cfg = config
        self._bar_ms = int(config.timeframe_minutes) * MINUTE_MS
        self._venue_constraints = venue_constraints

        # 1. Data hygiene via shared `data_hygiene.build_tradable_mask`
        closes_map: dict[str, np.ndarray] = {}
        vols_map: dict[str, np.ndarray] = {}
        filtered_bars: dict[str, OHLCVSeries] = {}
        for sym in config.symbols:
            if sym in bars_by_symbol and len(bars_by_symbol[sym]) > 0:
                ser = bars_by_symbol[sym]
                if ser.timeframe_minutes != config.timeframe_minutes:
                    raise ValueError(
                        f"{sym} timeframe {ser.timeframe_minutes}m != config {config.timeframe_minutes}m"
                    )
                filtered_bars[sym] = ser
                closes_map[sym] = ser.close
                vols_map[sym] = ser.volume

        masks, hygiene = build_tradable_mask(
            closes_map,
            volumes_by_symbol=vols_map,
            contract_types=contract_types,
            exclude_non_crypto=True,
            min_volume=0.0,
        )
        self._hygiene: DataHygieneSummary = hygiene
        self._precomputed: dict[str, _SymbolPrecomputed] = {}

        fmap = funding_by_symbol or {}
        for sym, ser in sorted(filtered_bars.items()):
            mask = masks.get(sym, np.zeros(len(ser), dtype=bool))
            if not bool(np.any(mask)):
                continue
            r_key = _symbol_regime_cache_key(sym, ser, config)
            r_cached = precomputed_cache.get(r_key) if precomputed_cache is not None else None
            if r_cached is not None:
                atr_arr, regimes = r_cached
            else:
                atr_arr, regimes = compute_causal_regime_series(ser, config, tradable_mask=mask)
                if precomputed_cache is not None:
                    precomputed_cache[r_key] = (atr_arr, regimes)

            w_key = _symbol_wave_cache_key(sym, ser, config)
            w_cached = precomputed_cache.get(w_key) if precomputed_cache is not None else None
            if w_cached is not None:
                waves, vol_sma, qvol_24h, ts_to_idx = w_cached
            else:
                waves = compute_causal_structure_wave_series(ser, atr_arr, config, tradable_mask=mask)
                vol_sma = compute_sma(ser.volume, config.volume_sma_window)
                qvol_24h = _precompute_rolling_quote_volume_24h(ser)
                ts_to_idx = {int(ts): idx for idx, ts in enumerate(ser.ts)}
                if precomputed_cache is not None:
                    precomputed_cache[w_key] = (waves, vol_sma, qvol_24h, ts_to_idx)
            raw_f = sorted((int(t), float(r)) for t, r in (fmap.get(sym) or ()))
            self._precomputed[sym] = _SymbolPrecomputed(
                symbol=sym,
                series=ser,
                tradable_mask=mask,
                atr=atr_arr,
                vol_sma=vol_sma,
                quote_vol_24h=qvol_24h,
                regimes=regimes,
                waves=waves,
                ts_to_idx=ts_to_idx,
                funding_ts=[t for t, _ in raw_f],
                funding_rates=[r for _, r in raw_f],
                funding_pairs=tuple(raw_f),
                constraint=resolve_venue_constraint(sym, venue_constraints),
            )

    def run(
        self,
        *,
        record_id: str | None = None,
        number_of_trials: int = 1,
        store_paths: Mapping[str, Path] | None = None,
        store_file_hashes: Mapping[str, str] | None = None,
        capture_kelly_trace: bool = False,
    ) -> dict[str, Any]:
        """Run full causal multi-symbol simulation and return exploratory result payload."""
        cfg = self._cfg
        cost = cfg.cost

        # Build sorted union UTC timestamp grid across all retained symbols
        all_ts_set: set[int] = set()
        for pc in self._precomputed.values():
            all_ts_set.update(int(x) for x in pc.series.ts)
        timeline = sorted(all_ts_set)

        equity = float(cfg.initial_equity)
        peak_equity = equity
        circuit_breaker_triggered = False
        circuit_breaker_ts_ms: int | None = None
        would_halt_ts_ms: int | None = None
        circuit_breaker_peak_equity: float | None = None
        circuit_breaker_threshold_equity: float | None = None

        live_positions: dict[str, ActivePosition] = {}
        virtual_positions: dict[str, ActivePosition] = {}
        pending_entries: dict[str, PendingEntrySignal] = {}
        terminated_cycles: dict[str, int] = {}
        tp_completed_cycles: dict[str, int] = {}
        daily_trade_counts: dict[tuple[str, int], int] = {}
        cooldown_until_bar_ts: dict[str, int] = {}
        prev_seen_ts: dict[str, int] = {}
        active_days_by_symbol: dict[str, set[int]] = {}

        serial_tracker = SerialLossTracker(cfg.serial_filter_scope)
        kelly_sizer = CausalKellySizer(cfg)
        kelly_trace: dict[int, dict[str, float]] = {}

        closed_live: list[ClosedTradeRecord] = []
        closed_virtual: list[ClosedTradeRecord] = []
        next_trade_id = 1

        # Explicit accounting counters
        counters: dict[str, int] = {
            "qualified_signals": 0,
            "live_entries": 0,
            "virtual_only_entries": 0,
            "rejected_stop_too_wide": 0,
            "rejected_stop_too_narrow": 0,
            "rejected_at_struct_boundary": 0,
            "rejected_min_notional_or_step": 0,
            "rejected_concurrency_cap": 0,
            "rejected_portfolio_risk_cap": 0,
            "rejected_daily_symbol_limit": 0,
            "rejected_symbol_cooldown": 0,
            "rejected_serial_filter": 0,
            "rejected_circuit_breaker": 0,
            "rejected_gap_cancelled": 0,
            "rejected_min_quality_score": 0,
            "scaled_down_by_portfolio_risk": 0,
            "gap_events": 0,
            "gap_forced_exits_live": 0,
            "gap_forced_exits_virtual": 0,
            "liquidations_live": 0,
            "liquidations_virtual": 0,
            "bracket_leverage_downgrades": 0,
            "clamped_by_max_notional_per_symbol": 0,
            "derisked_entries_by_drawdown": 0,
        }
        rejected_min_notional_by_symbol: dict[str, int] = {}
        ever_min_notional_rejected: set[str] = set()
        symbols_unlocked_after_compounding: dict[str, dict[str, Any]] = {}

        daily_equity_by_day: dict[int, float] = {}
        equity_curve_points: list[float] = [equity]

        for ts_ms in timeline:
            close_ts = ts_ms + self._bar_ms
            day_id = ts_ms // DAY_MS

            # Identify which symbols have a bar at ts_ms and whether they experienced a gap
            bar_symbols: list[tuple[str, _SymbolPrecomputed, int, bool]] = []
            for sym in sorted(self._precomputed):
                pc = self._precomputed[sym]
                idx = pc.ts_to_idx.get(ts_ms)
                if idx is None:
                    continue
                is_gap = sym in prev_seen_ts and (ts_ms - prev_seen_ts[sym]) > self._bar_ms
                if is_gap:
                    counters["gap_events"] += 1
                bar_symbols.append((sym, pc, idx, is_gap))

            # ------------------------------------------------------------------
            # PHASE A: Execute pending entries queued from bar (t-1) at bar t OPEN
            # ------------------------------------------------------------------
            if pending_entries:
                # Filter entries that belong to symbols present at ts_ms
                ready_candidates: list[tuple[PendingEntrySignal, _SymbolPrecomputed, int]] = []
                for sym, pc, idx, is_gap in bar_symbols:
                    sig = pending_entries.pop(sym, None)
                    if sig is None:
                        continue
                    # Never fill across a multi-bar gap or non-tradable bar
                    if is_gap or (ts_ms - sig.signal_ts) > self._bar_ms or not bool(pc.tradable_mask[idx]):
                        counters["rejected_gap_cancelled"] += 1
                        continue
                    ready_candidates.append((sig, pc, idx))

                # Deterministic priority sort:
                # 6-point score DESC -> |atr_pct - 63| ASC -> quote_vol_24h DESC -> symbol ASC
                ready_candidates.sort(
                    key=lambda item: (
                        -item[0].quality_score,
                        abs(item[0].atr_percentile - 63.0) if math.isfinite(item[0].atr_percentile) else 1e9,
                        -item[0].quote_volume_24h,
                        item[0].symbol,
                    )
                )

                for sig, pc, idx in ready_candidates:
                    sym = sig.symbol
                    bar_open = float(pc.series.open[idx])
                    if not (math.isfinite(bar_open) and bar_open > 0.0):
                        continue

                    slip_rate = cost.effective_slippage_rate()
                    if sig.side == "long":
                        entry_px = bar_open * (1.0 + slip_rate)
                        raw_stop_dist = (entry_px - sig.raw_stop_price) / entry_px
                    else:
                        entry_px = bar_open * (1.0 - slip_rate)
                        raw_stop_dist = (sig.raw_stop_price - entry_px) / entry_px

                    if not math.isfinite(raw_stop_dist) or raw_stop_dist <= 0.0:
                        counters["rejected_stop_too_narrow"] += 1
                        continue
                    if raw_stop_dist > cfg.max_stop_pct:
                        counters["rejected_stop_too_wide"] += 1
                        continue
                    if raw_stop_dist < cfg.min_stop_pct:
                        if cfg.reject_below_min_stop:
                            counters["rejected_stop_too_narrow"] += 1
                            continue
                        stop_dist = float(cfg.min_stop_pct)
                    else:
                        stop_dist = float(raw_stop_dist)

                    if sig.side == "long":
                        stop_px = entry_px * (1.0 - stop_dist)
                        tp_px = entry_px * (1.0 + cfg.rr * stop_dist)
                        if math.isfinite(sig.struct_cap_price) and entry_px >= sig.struct_cap_price:
                            counters["rejected_at_struct_boundary"] += 1
                            continue
                    else:
                        stop_px = entry_px * (1.0 + stop_dist)
                        tp_px = entry_px * (1.0 - cfg.rr * stop_dist)
                        if math.isfinite(sig.struct_cap_price) and entry_px <= sig.struct_cap_price:
                            counters["rejected_at_struct_boundary"] += 1
                            continue

                    iso_lev = compute_isolated_leverage(
                        stop_dist,
                        max_leverage=cfg.max_leverage,
                        safety_factor=cfg.leverage_safety_factor,
                    )

                    # Every qualified signal spawns a faithful virtual position (if none open for symbol)
                    # so SerialLossTracker tracks 100% of qualified signals (live + skipped).
                    if sym not in virtual_positions:
                        v_risk_amt = max(1.0, cfg.initial_equity * cfg.base_risk_pct)
                        v_notional = v_risk_amt / stop_dist
                        v_qty = v_notional / entry_px
                        v_im = v_notional / float(iso_lev)
                        v_entry_fee = v_notional * cost.effective_entry_fee_rate()
                        v_entry_slip = abs(v_qty * (entry_px - bar_open))
                        v_liq = compute_isolated_liquidation_price(
                            sig.side,
                            entry_price=entry_px,
                            qty=v_qty,
                            isolated_wallet_balance=v_im,
                            constraint=pc.constraint,
                        )
                        virtual_positions[sym] = ActivePosition(
                            trade_id=next_trade_id,
                            symbol=sym,
                            side=sig.side,
                            entry_ts=ts_ms,
                            entry_price=entry_px,
                            qty=v_qty,
                            notional=v_notional,
                            stop_price=stop_px,
                            tp_price=tp_px,
                            struct_cap_price=sig.struct_cap_price,
                            stop_dist=stop_dist,
                            isolated_leverage=iso_lev,
                            initial_margin=v_im,
                            isolated_wallet_balance=v_im,
                            liq_price=v_liq,
                            risk_amount_1r=v_risk_amt,
                            entry_fee=v_entry_fee,
                            entry_slippage=v_entry_slip,
                            quality_score=sig.quality_score,
                            cycle_id=sig.cycle_id,
                            is_virtual=True,
                            last_funding_ts=ts_ms,
                            active_days={day_id},
                        )
                        next_trade_id += 1

                    # Now check live execution guardrails
                    if circuit_breaker_triggered:
                        counters["rejected_circuit_breaker"] += 1
                        counters["virtual_only_entries"] += 1
                        continue
                    if sym in live_positions:
                        counters["virtual_only_entries"] += 1
                        continue
                    if cfg.enable_serial_filter and serial_tracker.is_dormant(sym, sig.signal_close_ts):
                        counters["rejected_serial_filter"] += 1
                        counters["virtual_only_entries"] += 1
                        continue
                    if daily_trade_counts.get((sym, day_id), 0) >= cfg.max_trades_per_day_per_symbol:
                        counters["rejected_daily_symbol_limit"] += 1
                        counters["virtual_only_entries"] += 1
                        continue
                    if sym in cooldown_until_bar_ts and ts_ms < cooldown_until_bar_ts[sym]:
                        counters["rejected_symbol_cooldown"] += 1
                        counters["virtual_only_entries"] += 1
                        continue
                    if len(live_positions) >= cfg.max_concurrent_positions:
                        counters["rejected_concurrency_cap"] += 1
                        counters["virtual_only_entries"] += 1
                        continue

                    # Causal Kelly sizing using ONLY closed trades with exit_ts <= sig.signal_close_ts
                    risk_pct, _ = kelly_sizer.compute_risk_pct(
                        decision_ts=sig.signal_close_ts,
                        quality_score=sig.quality_score,
                        is_exhausted=sig.is_exhausted,
                    )

                    if equity <= 0.0 or risk_pct <= 0.0:
                        counters["virtual_only_entries"] += 1
                        continue

                    comp = cfg.compounding
                    effective_equity = compute_effective_equity(
                        equity,
                        initial_equity=cfg.initial_equity,
                        compounding=comp,
                    )
                    if effective_equity <= 0.0:
                        counters["virtual_only_entries"] += 1
                        continue

                    # Optional tiered drawdown de-risking (e.g., halve per-trade risk above 10% DD)
                    if comp.enable_drawdown_risk_scaling:
                        dd_ref = (
                            peak_equity
                            if comp.drawdown_basis is DrawdownBasis.PEAK_EQUITY
                            else float(cfg.initial_equity)
                        )
                        cur_dd = max(0.0, (dd_ref - equity) / dd_ref) if dd_ref > 0.0 else 1.0
                        if cur_dd >= comp.drawdown_derisk_threshold_pct:
                            risk_pct *= float(comp.drawdown_derisk_multiplier)
                            counters["derisked_entries_by_drawdown"] += 1

                    # Portfolio total 1R stop-loss risk cap (anchored to effective equity)
                    open_risk_amt = sum(p.risk_amount_1r for p in live_positions.values())
                    max_port_risk_amt = effective_equity * cfg.portfolio_risk_cap
                    remaining_risk_budget = max_port_risk_amt - open_risk_amt
                    desired_risk_amt = effective_equity * risk_pct

                    if remaining_risk_budget <= 1e-12:
                        counters["rejected_portfolio_risk_cap"] += 1
                        counters["virtual_only_entries"] += 1
                        continue

                    if desired_risk_amt > remaining_risk_budget:
                        if cfg.portfolio_risk_policy is PortfolioRiskPolicy.REJECT:
                            counters["rejected_portfolio_risk_cap"] += 1
                            counters["virtual_only_entries"] += 1
                            continue
                        desired_risk_amt = remaining_risk_budget
                        counters["scaled_down_by_portfolio_risk"] += 1

                    # Notional, per-symbol cap, dynamic Binance leverage bracket & available margin check
                    used_margin = sum(p.initial_margin for p in live_positions.values())
                    free_margin = max(0.0, equity - used_margin)
                    target_notional = desired_risk_amt / stop_dist
                    if (
                        comp.max_notional_per_symbol_usdt is not None
                        and target_notional > comp.max_notional_per_symbol_usdt
                    ):
                        target_notional = float(comp.max_notional_per_symbol_usdt)
                        counters["clamped_by_max_notional_per_symbol"] += 1

                    live_lev, matched_tier, was_downgraded = compute_dynamic_isolated_leverage(
                        stop_dist,
                        target_notional=target_notional,
                        constraint=pc.constraint,
                        max_leverage=cfg.max_leverage,
                        safety_factor=cfg.leverage_safety_factor,
                    )
                    max_notional_by_margin = free_margin * float(live_lev) * 0.98
                    if target_notional > max_notional_by_margin:
                        target_notional = max_notional_by_margin
                        live_lev, matched_tier, was_downgraded = compute_dynamic_isolated_leverage(
                            stop_dist,
                            target_notional=target_notional,
                            constraint=pc.constraint,
                            max_leverage=cfg.max_leverage,
                            safety_factor=cfg.leverage_safety_factor,
                        )

                    qty, actual_notional, rej_reason = quantize_order_quantity(
                        target_notional, entry_px, pc.constraint
                    )
                    if rej_reason is not None or qty <= 0.0:
                        counters["rejected_min_notional_or_step"] += 1
                        rejected_min_notional_by_symbol[sym] = rejected_min_notional_by_symbol.get(sym, 0) + 1
                        ever_min_notional_rejected.add(sym)
                        counters["virtual_only_entries"] += 1
                        continue

                    # Finalize exact Binance bracket for quantized actual_notional
                    live_lev, matched_tier, was_downgraded = compute_dynamic_isolated_leverage(
                        stop_dist,
                        target_notional=actual_notional,
                        constraint=pc.constraint,
                        max_leverage=cfg.max_leverage,
                        safety_factor=cfg.leverage_safety_factor,
                    )
                    if was_downgraded:
                        counters["bracket_leverage_downgrades"] += 1
                    if sym in ever_min_notional_rejected and sym not in symbols_unlocked_after_compounding:
                        symbols_unlocked_after_compounding[sym] = {
                            "ts_ms": int(ts_ms),
                            "equity": round(float(equity), 4),
                            "notional": round(float(actual_notional), 4),
                        }

                    actual_im = actual_notional / float(live_lev)
                    actual_risk_1r = actual_notional * stop_dist
                    entry_fee = actual_notional * cost.effective_entry_fee_rate()
                    entry_slip = abs(qty * (entry_px - bar_open))
                    liq_px = compute_isolated_liquidation_price(
                        sig.side,
                        entry_price=entry_px,
                        qty=qty,
                        isolated_wallet_balance=actual_im,
                        constraint=pc.constraint,
                        maint_margin_rate=matched_tier.maint_margin_ratio,
                        maint_amount=matched_tier.cum,
                    )

                    live_positions[sym] = ActivePosition(
                        trade_id=next_trade_id,
                        symbol=sym,
                        side=sig.side,
                        entry_ts=ts_ms,
                        entry_price=entry_px,
                        qty=qty,
                        notional=actual_notional,
                        stop_price=stop_px,
                        tp_price=tp_px,
                        struct_cap_price=sig.struct_cap_price,
                        stop_dist=stop_dist,
                        isolated_leverage=live_lev,
                        initial_margin=actual_im,
                        isolated_wallet_balance=actual_im,
                        liq_price=liq_px,
                        risk_amount_1r=actual_risk_1r,
                        entry_fee=entry_fee,
                        entry_slippage=entry_slip,
                        quality_score=sig.quality_score,
                        cycle_id=sig.cycle_id,
                        is_virtual=False,
                        last_funding_ts=ts_ms,
                        active_days={day_id},
                        maint_margin_rate=matched_tier.maint_margin_ratio,
                        maint_amount=matched_tier.cum,
                        leverage_bracket=matched_tier.bracket,
                    )
                    next_trade_id += 1
                    counters["live_entries"] += 1
                    daily_trade_counts[(sym, day_id)] = daily_trade_counts.get((sym, day_id), 0) + 1
                    if sig.is_recovery_signal:
                        serial_tracker.consume_recovery(sym, sig.signal_close_ts)

            # ------------------------------------------------------------------
            # PHASE B: Accrue funding & evaluate intrabar exits (Liq -> SL -> Struct/TP)
            # ------------------------------------------------------------------
            for sym, pc, idx, is_gap in bar_symbols:
                bar_open = float(pc.series.open[idx])
                bar_high = float(pc.series.high[idx])
                bar_low = float(pc.series.low[idx])
                w_snap = pc.waves[idx]
                prev_w_snap = pc.waves[idx - 1] if idx > 0 else None

                # Update Virtual position
                vpos = virtual_positions.get(sym)
                if vpos is not None:
                    vpos.active_days.add(day_id)
                    _apply_funding_settlements(
                        vpos,
                        bar_close_ts=close_ts,
                        funding_ts=pc.funding_ts,
                        funding_rates=pc.funding_rates,
                        constraint=pc.constraint,
                    )
                    v_exit = _evaluate_bar_exit(
                        vpos,
                        bar_open=bar_open,
                        bar_high=bar_high,
                        bar_low=bar_low,
                        bar_close_ts=close_ts,
                        cost=cost,
                        is_gap_bar=is_gap,
                    )
                    if v_exit is not None:
                        v_reason, v_px = v_exit
                        v_rec = _settle_position_exit(
                            vpos,
                            exit_ts=close_ts,
                            raw_exit_price=v_px,
                            exit_reason=v_reason,
                            cost=cost,
                        )
                        closed_virtual.append(v_rec)
                        serial_tracker.record_closed_outcome(sym, v_rec.exit_ts, v_rec.net_pnl)
                        if v_reason == "LIQUIDATION":
                            counters["liquidations_virtual"] += 1
                        elif v_reason == "GAP_FORCED_EXIT":
                            counters["gap_forced_exits_virtual"] += 1
                        del virtual_positions[sym]

                # Update Live position
                lpos = live_positions.get(sym)
                if lpos is not None:
                    lpos.active_days.add(day_id)
                    active_days_by_symbol.setdefault(sym, set()).add(day_id)
                    _apply_funding_settlements(
                        lpos,
                        bar_close_ts=close_ts,
                        funding_ts=pc.funding_ts,
                        funding_rates=pc.funding_rates,
                        constraint=pc.constraint,
                    )
                    l_exit = _evaluate_bar_exit(
                        lpos,
                        bar_open=bar_open,
                        bar_high=bar_high,
                        bar_low=bar_low,
                        bar_close_ts=close_ts,
                        cost=cost,
                        is_gap_bar=is_gap,
                    )
                    if l_exit is not None:
                        l_reason, l_px = l_exit
                        l_rec = _settle_position_exit(
                            lpos,
                            exit_ts=close_ts,
                            raw_exit_price=l_px,
                            exit_reason=l_reason,
                            cost=cost,
                        )
                        closed_live.append(l_rec)
                        kelly_sizer.record_closed_live_trade(l_rec.exit_ts, l_rec.net_pnl)
                        equity += l_rec.net_pnl
                        if equity > peak_equity:
                            peak_equity = equity
                        if l_reason == "LIQUIDATION":
                            counters["liquidations_live"] += 1
                        elif l_reason == "GAP_FORCED_EXIT":
                            counters["gap_forced_exits_live"] += 1
                        elif l_reason == "TAKE_PROFIT":
                            tp_completed_cycles[sym] = lpos.cycle_id
                        elif l_reason == "STRUCT_CAP":
                            terminated_cycles[sym] = lpos.cycle_id
                        if l_rec.net_pnl < 0.0 and cfg.symbol_loss_cooldown_bars > 0:
                            cooldown_until_bar_ts[sym] = close_ts + cfg.symbol_loss_cooldown_bars * self._bar_ms
                        del live_positions[sym]

                # Terminate wave cycle if price touched prior-bar known struct_cap after TP while flat
                if (
                    prev_w_snap is not None
                    and prev_w_snap.wave_phase is not WavePhase.IDLE
                    and prev_w_snap.cycle_id > 0
                    and tp_completed_cycles.get(sym) == prev_w_snap.cycle_id
                ):
                    if (
                        prev_w_snap.direction is TrendDirection.LONG
                        and math.isfinite(prev_w_snap.struct_high)
                        and bar_high >= prev_w_snap.struct_high
                    ):
                        terminated_cycles[sym] = prev_w_snap.cycle_id
                    elif (
                        prev_w_snap.direction is TrendDirection.SHORT
                        and math.isfinite(prev_w_snap.struct_low)
                        and bar_low <= prev_w_snap.struct_low
                    ):
                        terminated_cycles[sym] = prev_w_snap.cycle_id

            # ------------------------------------------------------------------
            # PHASE C: Account-level drawdown watermark & optional hard circuit breaker (conservative MTM)
            # ------------------------------------------------------------------
            if not circuit_breaker_triggered:
                worst_unrealized = 0.0
                mtm_close_unrealized = 0.0
                for sym, lpos in live_positions.items():
                    pc = self._precomputed[sym]
                    idx = pc.ts_to_idx.get(ts_ms)
                    if idx is None:
                        continue
                    if lpos.side == "long":
                        adv_pnl = (float(pc.series.low[idx]) - lpos.entry_price) * lpos.qty
                        cls_pnl = (float(pc.series.close[idx]) - lpos.entry_price) * lpos.qty
                    else:
                        adv_pnl = (lpos.entry_price - float(pc.series.high[idx])) * lpos.qty
                        cls_pnl = (lpos.entry_price - float(pc.series.close[idx])) * lpos.qty
                    worst_unrealized += max(-(lpos.initial_margin + lpos.entry_fee), adv_pnl + lpos.funding_pnl)
                    mtm_close_unrealized += max(-(lpos.initial_margin + lpos.entry_fee), cls_pnl + lpos.funding_pnl)

                conservative_mtm_eq = equity + worst_unrealized
                close_mtm_eq = equity + mtm_close_unrealized
                if close_mtm_eq > peak_equity:
                    peak_equity = close_mtm_eq

                cb_ref = (
                    peak_equity
                    if cfg.compounding.drawdown_basis is DrawdownBasis.PEAK_EQUITY
                    else float(cfg.initial_equity)
                )
                if cb_ref > 0.0 and (cb_ref - conservative_mtm_eq) / cb_ref >= cfg.max_account_drawdown_pct:
                    if would_halt_ts_ms is None:
                        would_halt_ts_ms = close_ts
                    if cfg.compounding.halt_on_max_drawdown:
                        circuit_breaker_triggered = True
                        circuit_breaker_ts_ms = close_ts
                        circuit_breaker_peak_equity = float(cb_ref)
                        circuit_breaker_threshold_equity = float(cb_ref) * (1.0 - float(cfg.max_account_drawdown_pct))
                        # Force-flatten all open live positions at bar close conservatively
                        for sym in sorted(list(live_positions.keys())):
                            lpos = live_positions.pop(sym)
                            pc = self._precomputed[sym]
                            idx = pc.ts_to_idx.get(ts_ms)
                            exit_ref_px = float(pc.series.close[idx]) if idx is not None else lpos.entry_price
                            cb_rec = _settle_position_exit(
                                lpos,
                                exit_ts=close_ts,
                                raw_exit_price=exit_ref_px,
                                exit_reason="CIRCUIT_BREAKER",
                                cost=cost,
                            )
                            closed_live.append(cb_rec)
                            kelly_sizer.record_closed_live_trade(cb_rec.exit_ts, cb_rec.net_pnl)
                            equity += cb_rec.net_pnl
                        pending_entries.clear()

            # Track daily mark-to-market equity snapshot
            close_mtm = equity
            for sym, lpos in live_positions.items():
                pc = self._precomputed[sym]
                idx = pc.ts_to_idx.get(ts_ms)
                if idx is not None:
                    cpx = float(pc.series.close[idx])
                    upnl = (cpx - lpos.entry_price) * lpos.qty if lpos.side == "long" else (lpos.entry_price - cpx) * lpos.qty
                    close_mtm += max(-(lpos.initial_margin + lpos.entry_fee), upnl + lpos.funding_pnl)
            daily_equity_by_day[day_id] = max(0.0, close_mtm)
            equity_curve_points.append(max(0.0, close_mtm))

            # ------------------------------------------------------------------
            # PHASE D: Evaluate new entry signals strictly at bar t CLOSE
            # ------------------------------------------------------------------
            if capture_kelly_trace:
                # Record causal Kelly statistics strictly at bar t close (never mutated by future bars)
                _, k_diag_close = kelly_sizer.compute_risk_pct(
                    decision_ts=close_ts,
                    quality_score=3,
                    is_exhausted=False,
                )
                kelly_trace[ts_ms] = k_diag_close

            for sym, pc, idx, is_gap in bar_symbols:
                prev_seen_ts[sym] = ts_ms
                if is_gap or idx < 1 or not bool(pc.tradable_mask[idx]):
                    continue
                if int(pc.series.ts[idx] - pc.series.ts[idx - 1]) > self._bar_ms:
                    continue
                if _in_macro_blackout(close_ts, cfg.macro_blackout_windows_ms):
                    continue

                r_snap = pc.regimes[idx]
                w_snap = pc.waves[idx]
                atr_val = float(r_snap.atr)
                if not (math.isfinite(atr_val) and atr_val > 0.0):
                    continue
                if w_snap.direction is TrendDirection.FLAT or w_snap.wave_phase is WavePhase.IDLE:
                    continue
                if terminated_cycles.get(sym) == w_snap.cycle_id:
                    continue
                if not cfg.allow_continuation_entries and tp_completed_cycles.get(sym) == w_snap.cycle_id:
                    continue

                # Module 1a: ATR percentile volatility regime filter (independent of BOCPD)
                if cfg.enable_regime_filter:
                    if not math.isfinite(r_snap.atr_percentile):
                        continue
                    if not (cfg.allowed_atr_pct_min <= r_snap.atr_percentile <= cfg.allowed_atr_pct_max):
                        continue

                # Module 1b: Causal BOCPD regime-age filter (independent of ATR percentile filter)
                if (
                    cfg.enable_bocpd
                    and cfg.bocpd_max_regime_age is not None
                    and r_snap.regime_age > cfg.bocpd_max_regime_age
                ):
                    continue

                # Directional mode filter (exploratory long/short isolation)
                if cfg.direction_mode is DirectionMode.LONG_ONLY and w_snap.direction is not TrendDirection.LONG:
                    continue
                if cfg.direction_mode is DirectionMode.SHORT_ONLY and w_snap.direction is not TrendDirection.SHORT:
                    continue

                # Module 4: Value Area touch + Breakout + Engulfing + Volume filter
                bar_high = float(pc.series.high[idx])
                bar_low = float(pc.series.low[idx])
                bar_close = float(pc.series.close[idx])
                prev_high = float(pc.series.high[idx - 1])
                prev_low = float(pc.series.low[idx - 1])
                min_bo = cfg.min_breakout_atr * atr_val

                # Overhead structural boundary applies strictly when an established prior-bar swing
                # peak/trough exists in this cycle (never using the initial breakout bar's own wick as an immediate cap).
                prev_wave = pc.waves[idx - 1]
                has_prior_cycle_cap = (
                    prev_wave.wave_phase is not WavePhase.IDLE
                    and prev_wave.cycle_id == w_snap.cycle_id
                    and prev_wave.direction == w_snap.direction
                )

                if w_snap.direction is TrendDirection.LONG:
                    if not (
                        math.isfinite(w_snap.prev_vah)
                        and bar_low <= w_snap.prev_vah
                        and bar_close >= w_snap.prev_vah + min_bo
                        and bar_close > prev_high + min_bo
                    ):
                        continue
                    side = "long"
                    raw_stop = bar_low - cfg.stop_buffer_atr * atr_val
                    struct_cap = prev_wave.struct_high if (cfg.enable_struct_cap and has_prior_cycle_cap) else math.inf
                else:
                    if not (
                        math.isfinite(w_snap.prev_val)
                        and bar_high >= w_snap.prev_val
                        and bar_close <= w_snap.prev_val - min_bo
                        and bar_close < prev_low - min_bo
                    ):
                        continue
                    side = "short"
                    raw_stop = bar_high + cfg.stop_buffer_atr * atr_val
                    struct_cap = prev_wave.struct_low if (cfg.enable_struct_cap and has_prior_cycle_cap) else -math.inf

                vol_curr = float(pc.series.volume[idx])
                vol_prev = float(pc.series.volume[idx - 1])
                vol_sma = float(pc.vol_sma[idx])
                if not _passes_volume_filter(cfg.volume_filter_mode, vol_curr, vol_prev, vol_sma):
                    continue

                # Module 5: 6-Point Quality Score (strictly causal at close_ts)
                q1 = 1 if (math.isfinite(r_snap.atr_percentile) and 51.0 <= r_snap.atr_percentile <= 75.0) else 0
                is_recovery = serial_tracker.is_first_win_recovery(sym, close_ts)
                q2 = 1 if is_recovery else 0
                q3 = 1 if (cfg.enable_bocpd and r_snap.regime_age <= 30) else 0
                q4 = 1 if (vol_curr < vol_prev) else 0
                utc_hour = (ts_ms // HOUR_MS) % 24
                q5 = 1 if (cfg.main_session_utc_hours[0] <= utc_hour < cfg.main_session_utc_hours[1]) else 0
                q6 = (
                    1
                    if (
                        cfg.include_wave_score_q6
                        and cfg.enable_wave_exhaustion
                        and w_snap.leg_count <= 2
                        and not w_snap.is_exhausted
                    )
                    else 0
                )
                quality_score = q1 + q2 + q3 + q4 + q5 + q6
                if quality_score < cfg.min_quality_score:
                    counters["rejected_min_quality_score"] += 1
                    continue

                counters["qualified_signals"] += 1
                pending_entries[sym] = PendingEntrySignal(
                    symbol=sym,
                    side=side,
                    signal_ts=ts_ms,
                    signal_close_ts=close_ts,
                    raw_stop_price=raw_stop,
                    struct_cap_price=struct_cap,
                    atr_value=atr_val,
                    atr_percentile=float(r_snap.atr_percentile),
                    regime_age=int(r_snap.regime_age),
                    wave_leg_count=int(w_snap.leg_count),
                    is_exhausted=bool(w_snap.is_exhausted),
                    cycle_id=int(w_snap.cycle_id),
                    quality_score=int(quality_score),
                    quote_volume_24h=float(pc.quote_vol_24h[idx]),
                    is_recovery_signal=bool(is_recovery),
                )

        # Force close any remaining open positions at final bar close for end-of-sample accounting
        if timeline:
            final_close_ts = timeline[-1] + self._bar_ms
            for sym in sorted(list(live_positions.keys())):
                lpos = live_positions.pop(sym)
                pc = self._precomputed[sym]
                final_px = float(pc.series.close[-1])
                rec = _settle_position_exit(
                    lpos,
                    exit_ts=final_close_ts,
                    raw_exit_price=final_px,
                    exit_reason="END_OF_DATA",
                    cost=cost,
                )
                closed_live.append(rec)
                equity += rec.net_pnl
            for sym in sorted(list(virtual_positions.keys())):
                vpos = virtual_positions.pop(sym)
                pc = self._precomputed[sym]
                final_px = float(pc.series.close[-1])
                v_rec = _settle_position_exit(
                    vpos,
                    exit_ts=final_close_ts,
                    raw_exit_price=final_px,
                    exit_reason="END_OF_DATA",
                    cost=cost,
                )
                closed_virtual.append(v_rec)
            final_day = timeline[-1] // DAY_MS
            daily_equity_by_day[final_day] = max(0.0, equity)
            equity_curve_points.append(max(0.0, equity))

        return self._build_result_payload(
            timeline=timeline,
            closed_live=closed_live,
            closed_virtual=closed_virtual,
            daily_equity_by_day=daily_equity_by_day,
            equity_curve_points=equity_curve_points,
            final_equity=equity,
            peak_equity=peak_equity,
            circuit_breaker_triggered=circuit_breaker_triggered,
            circuit_breaker_ts_ms=circuit_breaker_ts_ms,
            would_halt_ts_ms=would_halt_ts_ms,
            circuit_breaker_peak_equity=circuit_breaker_peak_equity,
            circuit_breaker_threshold_equity=circuit_breaker_threshold_equity,
            counters=counters,
            rejected_min_notional_by_symbol=rejected_min_notional_by_symbol,
            symbols_unlocked_after_compounding=symbols_unlocked_after_compounding,
            active_days_by_symbol=active_days_by_symbol,
            record_id=record_id,
            number_of_trials=number_of_trials,
            store_paths=store_paths,
            store_file_hashes=store_file_hashes,
            kelly_trace=kelly_trace if capture_kelly_trace else None,
        )

    def _build_result_payload(
        self,
        *,
        timeline: list[int],
        closed_live: list[ClosedTradeRecord],
        closed_virtual: list[ClosedTradeRecord],
        daily_equity_by_day: Mapping[int, float],
        equity_curve_points: list[float],
        final_equity: float,
        peak_equity: float,
        circuit_breaker_triggered: bool,
        circuit_breaker_ts_ms: int | None,
        would_halt_ts_ms: int | None,
        circuit_breaker_peak_equity: float | None,
        circuit_breaker_threshold_equity: float | None,
        counters: Mapping[str, int],
        rejected_min_notional_by_symbol: Mapping[str, int],
        symbols_unlocked_after_compounding: Mapping[str, dict[str, Any]],
        active_days_by_symbol: Mapping[str, set[int]],
        record_id: str | None,
        number_of_trials: int,
        store_paths: Mapping[str, Path] | None,
        store_file_hashes: Mapping[str, str] | None,
        kelly_trace: dict[int, dict[str, float]] | None,
    ) -> dict[str, Any]:
        cfg = self._cfg
        # Build contiguous UTC daily return series & daily equity curve over [first_day .. last_day]
        daily_days: list[int] = []
        daily_returns: list[float] = []
        daily_curve_raw: list[dict[str, Any]] = []
        if daily_equity_by_day:
            first_day = min(daily_equity_by_day)
            last_day = max(daily_equity_by_day)
            prev_eq = float(cfg.initial_equity)
            running_peak = float(cfg.initial_equity)
            for d in range(first_day, last_day + 1):
                eq_d = float(daily_equity_by_day.get(d, prev_eq))
                if eq_d > running_peak:
                    running_peak = eq_d
                r = (eq_d - prev_eq) / prev_eq if prev_eq > 0.0 else 0.0
                dd_d = max(0.0, (running_peak - eq_d) / running_peak) if running_peak > 0.0 else 0.0
                ts_d = int(d) * DAY_MS
                day_iso = datetime.fromtimestamp(ts_d / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")
                daily_days.append(d)
                daily_returns.append(r)
                daily_curve_raw.append(
                    {
                        "date": day_iso,
                        "ts_ms": ts_d,
                        "equity": round(eq_d, 4),
                        "drawdown": round(dd_d, 6),
                    }
                )
                prev_eq = eq_d

        # Shape-preserving downsampling for API/UI equity curve (max 320 points)
        max_curve_pts = 320
        if len(daily_curve_raw) <= max_curve_pts:
            equity_curve = daily_curve_raw
        else:
            step = max(1, len(daily_curve_raw) // max_curve_pts)
            keep: set[int] = set(range(0, len(daily_curve_raw), step))
            keep.add(0)
            keep.add(len(daily_curve_raw) - 1)
            peak_idx = max(range(len(daily_curve_raw)), key=lambda i: daily_curve_raw[i]["equity"])
            max_dd_idx = max(range(len(daily_curve_raw)), key=lambda i: daily_curve_raw[i]["drawdown"])
            keep.add(peak_idx)
            keep.add(max_dd_idx)
            if circuit_breaker_ts_ms is not None:
                cb_day = circuit_breaker_ts_ms // DAY_MS
                for i, d_val in enumerate(daily_days):
                    if d_val == cb_day:
                        keep.add(i)
                        break
            equity_curve = [daily_curve_raw[i] for i in sorted(keep)]

        ppy = 365.0
        sharpe_val = sharpe(daily_returns, periods_per_year=ppy) if len(daily_returns) >= 2 else None
        sortino_val = sortino(daily_returns, periods_per_year=ppy) if len(daily_returns) >= 2 else None
        cagr_val = cagr(daily_returns, periods_per_year=ppy) if daily_returns else None
        mdd_val = max_drawdown_from_equity(equity_curve_points)
        calmar_val = (
            calmar(annualized_return=cagr_val, max_dd=mdd_val)
            if (cagr_val is not None and mdd_val > 0.0)
            else None
        )

        # Trade-level expectancy decomposition
        n_trades = len(closed_live)
        wins = [t for t in closed_live if t.net_pnl > 0.0]
        losses = [t for t in closed_live if t.net_pnl <= 0.0]
        win_rate = (len(wins) / float(n_trades)) if n_trades > 0 else 0.0
        avg_win_r = (sum(t.r_multiple for t in wins) / len(wins)) if wins else 0.0
        avg_loss_r = (abs(sum(t.r_multiple for t in losses)) / len(losses)) if losses else 0.0
        payoff_ratio = (avg_win_r / avg_loss_r) if avg_loss_r > 0.0 else None
        expectancy_r = (sum(t.r_multiple for t in closed_live) / float(n_trades)) if n_trades > 0 else 0.0
        expectancy_usdt = (sum(t.net_pnl for t in closed_live) / float(n_trades)) if n_trades > 0 else 0.0

        gross_pnl = sum(t.gross_pnl for t in closed_live)
        total_fees = sum(t.fee_paid for t in closed_live)
        total_slippage = sum(t.slippage_paid for t in closed_live)
        total_funding = sum(t.funding_pnl for t in closed_live)
        net_pnl = sum(t.net_pnl for t in closed_live)
        total_return = (final_equity - cfg.initial_equity) / cfg.initial_equity
        gross_return = gross_pnl / cfg.initial_equity

        # Moving-block bootstrap & DSR on daily returns
        boot = moving_block_bootstrap(
            daily_returns,
            block_size=cfg.bootstrap_block_size,
            n_boot=cfg.bootstrap_n_boot,
            seed=cfg.seed,
        )
        val_diag = single_run_validation_diagnostics(
            daily_returns,
            number_of_trials=max(1, int(number_of_trials)),
            purge_gap=24,
            post_test_embargo="NOT_APPLICABLE",
        )
        funding_diag = _summarize_funding_coverage(active_days_by_symbol, self._precomputed)

        metrics_sem = MetricsSemantics(
            return_compounding="compounded",
            annualization_basis="crypto_daily_365",
            periods_per_year=ppy,
            ddof=1,
            risk_free_rate=0.0,
            mdd_basis="equity_curve",
            notes="UTC daily mark-to-market compounded portfolio returns (24x7 crypto 365d)",
        )

        # Store hashes (reuse precomputed dict when provided to avoid re-hashing multi-GB DBs)
        store_hashes: dict[str, str] | None = dict(store_file_hashes) if store_file_hashes else None
        if store_hashes is None and store_paths:
            sh: dict[str, str] = {}
            for label, path in sorted(store_paths.items()):
                dig = _file_sha256(Path(path))
                if dig is not None:
                    sh[str(label)] = dig
            store_hashes = sh or None

        step_rej_total = int(counters["rejected_min_notional_or_step"])
        qual_total = int(counters["qualified_signals"])
        step_rej_rate = (step_rej_total / float(qual_total)) if qual_total > 0 else 0.0

        summary: dict[str, Any] = {
            "initial_equity": float(cfg.initial_equity),
            "final_equity": round(final_equity, 6),
            "peak_equity": round(peak_equity, 6),
            "equity_mode": str(cfg.compounding.equity_mode),
            "direction_mode": str(cfg.direction_mode),
            "drawdown_basis": str(cfg.compounding.drawdown_basis),
            "halt_on_max_drawdown": bool(cfg.compounding.halt_on_max_drawdown),
            "gross_pnl": round(gross_pnl, 6),
            "net_pnl": round(net_pnl, 6),
            "gross_return": round(gross_return, 6),
            "total_return": round(total_return, 6),
            "total_fees": round(total_fees, 6),
            "total_slippage": round(total_slippage, 6),
            "total_funding": round(total_funding, 6),
            "trades": n_trades,
            "virtual_trades": len(closed_virtual),
            "win_rate": round(win_rate, 6),
            "avg_win_r": round(avg_win_r, 6),
            "avg_loss_r": round(avg_loss_r, 6),
            "payoff_ratio": round(payoff_ratio, 6) if payoff_ratio is not None else None,
            "expectancy_r": round(expectancy_r, 6),
            "expectancy_usdt": round(expectancy_usdt, 6),
            "sharpe_annualized": round(sharpe_val, 6) if sharpe_val is not None else None,
            "sortino_annualized": round(sortino_val, 6) if sortino_val is not None else None,
            "cagr": round(cagr_val, 6) if cagr_val is not None else None,
            "calmar": round(calmar_val, 6) if calmar_val is not None else None,
            "max_drawdown": round(mdd_val, 6),
            "liquidation_count": int(counters["liquidations_live"]),
            "virtual_liquidation_count": int(counters["liquidations_virtual"]),
            "step_min_notional_rejections": step_rej_total,
            "step_min_notional_rejection_rate": round(step_rej_rate, 6),
            "step_min_notional_rejections_by_symbol": dict(sorted(rejected_min_notional_by_symbol.items())),
            "bracket_leverage_downgrades": int(counters["bracket_leverage_downgrades"]),
            "clamped_by_max_notional_per_symbol": int(counters["clamped_by_max_notional_per_symbol"]),
            "derisked_entries_by_drawdown": int(counters["derisked_entries_by_drawdown"]),
            "symbols_unlocked_after_compounding": dict(sorted(symbols_unlocked_after_compounding.items())),
            "circuit_breaker_triggered": bool(circuit_breaker_triggered),
            "circuit_breaker_ts_ms": circuit_breaker_ts_ms,
            "would_halt_ts_ms": would_halt_ts_ms,
            "circuit_breaker_peak_equity": (
                round(circuit_breaker_peak_equity, 6) if circuit_breaker_peak_equity is not None else None
            ),
            "circuit_breaker_threshold_equity": (
                round(circuit_breaker_threshold_equity, 6) if circuit_breaker_threshold_equity is not None else None
            ),
            "gap_events": int(counters["gap_events"]),
            "gap_forced_exits_live": int(counters["gap_forced_exits_live"]),
            "periods": len(daily_returns),
            "p_positive": boot.p_positive,
            "bootstrap": boot.to_dict(),
            "metrics_semantics": metrics_sem.to_dict(),
        }

        payload: dict[str, Any] = {
            "record_id": record_id,
            "kind": KIND,
            "engine": ENGINE,
            "stat_kind": "EXPLORATORY",
            "authorizes_orders": False,
            "spec": cfg.to_dict(),
            "spec_sha256": cfg.spec_sha256(),
            "start_ts_ms": timeline[0] if timeline else None,
            "end_ts_ms": (timeline[-1] + self._bar_ms) if timeline else None,
            "symbols_active": sorted(self._precomputed.keys()),
            "summary": summary,
            "counters": dict(counters),
            "data_hygiene": self._hygiene.to_dict(),
            "funding_diagnostics": funding_diag,
            "validation_diagnostics": val_diag,
            "daily_days": daily_days,
            "daily_returns": daily_returns,
            "equity_curve": equity_curve,
            "trades": [t.to_dict() for t in closed_live],
            "store_file_hashes": store_hashes,
        }
        if kelly_trace is not None:
            payload["kelly_trace"] = kelly_trace
        return payload


def run_expectancy_backtest(
    bars_by_symbol: Mapping[str, OHLCVSeries],
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]] | None,
    config: ExpectancyStrategyConfig,
    *,
    venue_constraints: Mapping[str, PerpetualVenueConstraint] | None = None,
    contract_types: Mapping[str, Any] | None = None,
    record_id: str | None = None,
    number_of_trials: int = 1,
    store_paths: Mapping[str, Path] | None = None,
    store_file_hashes: Mapping[str, str] | None = None,
    capture_kelly_trace: bool = False,
    precomputed_cache: dict[tuple[Any, ...], Any] | None = None,
) -> dict[str, Any]:
    """Run a strictly causal multi-symbol Gianluca Wave Expectancy exploratory backtest."""
    sim = MultiSymbolExpectancySimulator(
        bars_by_symbol=bars_by_symbol,
        funding_by_symbol=funding_by_symbol,
        config=config,
        venue_constraints=venue_constraints,
        contract_types=contract_types,
        precomputed_cache=precomputed_cache,
    )
    return sim.run(
        record_id=record_id,
        number_of_trials=number_of_trials,
        store_paths=store_paths,
        store_file_hashes=store_file_hashes,
        capture_kelly_trace=capture_kelly_trace,
    )


__all__ = [
    "ActivePosition",
    "CausalKellySizer",
    "ClosedTradeRecord",
    "MultiSymbolExpectancySimulator",
    "PendingEntrySignal",
    "SerialLossTracker",
    "run_expectancy_backtest",
]
