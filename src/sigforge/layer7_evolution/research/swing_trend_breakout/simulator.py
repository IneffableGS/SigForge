"""Dual-clock (4H signal / 1H intrabar execution) strictly causal simulator for Swing Trend Breakout.

Enforces:
- Signal confirmation at 4H bar close ``t`` -> execution strictly at the next 1H bar open
  (``ts_1h == bar_4h_close_ts``) with directional slippage and Taker fee.
- Zero same-bar trailing stop self-triggering: Chandelier trailing stop updates computed at
  4H close ``t`` take effect STRICTLY starting on subsequent 1H bars (``ts_1h >= close_ts_4h``).
- Strict conservative worst-case intrabar 1H exit priority:
  Liquidation -> Stop Loss / Trailing Stop / Breakeven Stop -> Gap Forced Exit -> Partial/Fixed TP.
- Partial TP (+1.5R) requires strict penetration, uses Maker fee at 1x (conservative double fee +
  double slippage at 2x stress), quantizes split leg to venue ``step_size``, and moves remaining
  stop to breakeven effective on the NEXT 1H bar.
- Real historical funding accrual from ``derivatives.db`` (supports 1h/2h/4h/8h mixed cadences).
- Multi-bar gap protection (e.g. 120h gaps on SOLUSDT/XRPUSDT): conservative forced settlement.
- Portfolio guardrails: concurrency cap (3), deterministic tie-break
  (``breakout_strength_in_atr DESC -> quote_vol_24h DESC -> symbol ASC``), 5% portfolio risk cap
  (positions with stop at/past breakeven contribute 0 open risk), 6x4H (24h) post-loss symbol
  cooldown, Decimal step/min_notional validation, and dual-track drawdown accounting
  (``would_halt_at_20pct_date`` always tracked; hard halt enforced when ``enforce_drawdown_halt=True``).
"""

from __future__ import annotations

import bisect
import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_DOWN, Decimal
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
from sigforge.indicators.bar_integrity import strict_resample_ohlcv
from sigforge.indicators.series import DAY_MS, MINUTE_MS, OHLCVSeries
from sigforge.layer7_evolution.research.bootstrap import moving_block_bootstrap
from sigforge.layer7_evolution.research.data_hygiene import (
    DataHygieneSummary,
    build_tradable_mask,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    ExecutionCostConfig,
    PerpetualVenueConstraint,
    PortfolioRiskPolicy,
    resolve_venue_constraint,
)
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.margin import (
    compute_isolated_leverage,
    compute_isolated_liquidation_price,
    quantize_order_quantity,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.config import (
    ENGINE,
    KIND,
    ExitMode,
    SwingBreakoutConfig,
)
from sigforge.layer7_evolution.research.swing_trend_breakout.signals import (
    Causal4HSignalBundle,
    compute_causal_4h_signals,
)
from sigforge.layer7_evolution.research.validation_diagnostics import (
    single_run_validation_diagnostics,
)

HOUR_MS = 60 * MINUTE_MS
FOUR_HOUR_MS = 240 * MINUTE_MS


@dataclass(frozen=True)
class PendingBreakoutSignal:
    """4H breakout signal confirmed at ``signal_close_ts`` queued for next 1H open execution."""

    symbol: str
    side: str  # "long" | "short"
    signal_4h_open_ts: int
    signal_close_ts: int
    stop_dist: float
    atr_4h: float
    breakout_strength_atr: float
    quote_volume_24h: float


@dataclass
class ActiveBreakoutPosition:
    """In-flight isolated-margin position managed on dual 4H/1H clocks."""

    trade_id: int
    symbol: str
    side: str
    entry_ts: int
    entry_price: float
    initial_qty: float
    remaining_qty: float
    initial_notional: float
    stop_price: float
    stop_effective_from_ts: int
    stop_kind: str  # "STOP_LOSS" | "BREAKEVEN_STOP" | "TRAILING_STOP"
    breakeven_price: float
    partial_tp_price: float | None
    fixed_tp_price: float | None
    stop_dist: float
    isolated_leverage: int
    initial_margin: float
    isolated_wallet_balance: float
    liq_price: float
    risk_amount_1r: float
    entry_fee: float
    entry_slippage: float
    highest_close_4h: float
    lowest_close_4h: float
    last_funding_ts: int
    partial_taken: bool = False
    partial_realized_gross_pnl: float = 0.0
    partial_realized_fee: float = 0.0
    partial_realized_slippage: float = 0.0
    partial_exit_price: float | None = None
    partial_exit_qty: float = 0.0
    funding_pnl: float = 0.0
    funding_settlements: int = 0
    trail_updates: int = 0
    active_days: set[int] = field(default_factory=set)

    @property
    def remaining_notional(self) -> float:
        return self.remaining_qty * self.entry_price

    def is_at_or_past_breakeven(self) -> bool:
        if self.side == "long":
            return self.stop_price >= self.breakeven_price
        return self.stop_price <= self.breakeven_price

    def current_open_risk_usdt(self) -> float:
        """Open risk remaining in USDT; strictly 0.0 once stop is at or beyond breakeven."""
        if self.is_at_or_past_breakeven():
            return 0.0
        if self.side == "long":
            return max(0.0, (self.entry_price - self.stop_price) * self.remaining_qty)
        return max(0.0, (self.stop_price - self.entry_price) * self.remaining_qty)


@dataclass(frozen=True)
class ClosedBreakoutTrade:
    """Completed single-lifecycle trade record (combining any partial TP + final closing leg)."""

    trade_id: int
    symbol: str
    side: str
    entry_ts: int
    exit_ts: int
    entry_price: float
    exit_price: float
    initial_qty: float
    initial_notional: float
    stop_dist: float
    isolated_leverage: int
    initial_margin: float
    liq_price_at_exit: float
    exit_reason: str
    partial_taken: bool
    partial_exit_price: float | None
    trail_updates: int
    gross_pnl: float
    fee_paid: float
    slippage_paid: float
    funding_pnl: float
    net_pnl: float
    r_multiple: float
    risk_amount_1r: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "trade_id": self.trade_id,
            "symbol": self.symbol,
            "side": self.side,
            "entry_ts": self.entry_ts,
            "exit_ts": self.exit_ts,
            "entry_price": round(self.entry_price, 8),
            "exit_price": round(self.exit_price, 8),
            "initial_qty": round(self.initial_qty, 8),
            "initial_notional": round(self.initial_notional, 6),
            "stop_dist": round(self.stop_dist, 6),
            "isolated_leverage": self.isolated_leverage,
            "exit_reason": self.exit_reason,
            "partial_taken": self.partial_taken,
            "partial_exit_price": round(self.partial_exit_price, 8) if self.partial_exit_price is not None else None,
            "trail_updates": self.trail_updates,
            "gross_pnl": round(self.gross_pnl, 6),
            "fee_paid": round(self.fee_paid, 6),
            "slippage_paid": round(self.slippage_paid, 6),
            "funding_pnl": round(self.funding_pnl, 6),
            "net_pnl": round(self.net_pnl, 6),
            "r_multiple": round(self.r_multiple, 6),
        }


@dataclass
class _SymbolDualClockData:
    symbol: str
    series_1h: OHLCVSeries
    series_4h: OHLCVSeries
    tradable_1h: np.ndarray
    quote_vol_24h_1h: np.ndarray
    signals_4h: Causal4HSignalBundle
    ts_1h_to_idx: dict[int, int]
    close_4h_to_idx: dict[int, int]
    funding_ts: list[int]
    funding_rates: list[float]
    funding_pairs: tuple[tuple[int, float], ...]
    constraint: PerpetualVenueConstraint
    resample_dropped_incomplete_4h: int


def _utc_date_from_ms(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%d")


def _file_sha256(path: Path) -> str | None:
    if not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def _precompute_rolling_quote_volume_24h(series_1h: OHLCVSeries) -> np.ndarray:
    """Strictly causal 24h trailing quote volume on 1H bars for deterministic tie-breaking."""
    n = len(series_1h)
    qvol = (
        np.asarray(series_1h.quote_volume, dtype=np.float64)
        if series_1h.quote_volume is not None
        else np.asarray(series_1h.close, dtype=np.float64) * np.asarray(series_1h.volume, dtype=np.float64)
    )
    qvol = np.where(np.isfinite(qvol) & (qvol > 0.0), qvol, 0.0)
    win = 24
    cs = np.cumsum(qvol)
    out = np.empty(n, dtype=np.float64)
    for i in range(n):
        out[i] = cs[i] if i < win else (cs[i] - cs[i - win])
    return out


def _effective_tp_slip_rate(cost: ExecutionCostConfig) -> float:
    """Maker TP slippage: 0 bps at 1x strict penetration; conservative double slippage at >1x stress."""
    base_tp = cost.effective_tp_slippage_rate()
    if cost.cost_multiplier <= 1.0:
        return base_tp
    return max(base_tp, cost.effective_slippage_rate())


def _quantize_partial_qty(remaining_qty: float, fraction: float, constraint: PerpetualVenueConstraint) -> tuple[float, float]:
    """Split ``remaining_qty`` into ``(partial_qty, leftover_qty)`` aligned strictly to ``step_size``."""
    d_rem = Decimal(str(remaining_qty))
    d_step = Decimal(str(constraint.step_size))
    d_min = Decimal(str(constraint.min_qty))
    raw_partial = d_rem * Decimal(str(fraction))
    steps = (raw_partial / d_step).to_integral_value(rounding=ROUND_DOWN)
    d_partial = steps * d_step
    d_left = d_rem - d_partial
    if d_partial < d_min or d_left < d_min:
        return 0.0, float(d_rem)
    return float(d_partial), float(d_left)


def _apply_funding_settlements(
    pos: ActiveBreakoutPosition,
    *,
    bar_close_ts: int,
    funding_ts: Sequence[int],
    funding_rates: Sequence[float],
    constraint: PerpetualVenueConstraint,
) -> float:
    """Accrue all real historical funding settlements in ``(pos.last_funding_ts, bar_close_ts]``."""
    if not funding_ts:
        pos.last_funding_ts = int(bar_close_ts)
        return 0.0
    lo_idx = bisect.bisect_right(funding_ts, int(pos.last_funding_ts))
    hi_idx = bisect.bisect_right(funding_ts, int(bar_close_ts))
    cash_delta = 0.0
    active_notional = pos.remaining_notional
    for k in range(lo_idx, hi_idx):
        rate = float(funding_rates[k])
        if not math.isfinite(rate):
            continue
        cash = (-active_notional * rate) if pos.side == "long" else (active_notional * rate)
        cash_delta += cash
        pos.funding_settlements += 1
    pos.last_funding_ts = int(bar_close_ts)
    if cash_delta != 0.0:
        pos.funding_pnl += cash_delta
        pos.isolated_wallet_balance += cash_delta
        pos.liq_price = compute_isolated_liquidation_price(
            pos.side,
            entry_price=pos.entry_price,
            qty=pos.remaining_qty,
            isolated_wallet_balance=pos.isolated_wallet_balance,
            constraint=constraint,
        )
    return cash_delta


def _settle_final_exit(
    pos: ActiveBreakoutPosition,
    *,
    exit_ts: int,
    raw_exit_price: float,
    exit_reason: str,
    cost: ExecutionCostConfig,
) -> tuple[ClosedBreakoutTrade, float]:
    """Finalize remaining leg and combine with any realized partial TP into one trade lifecycle.

    Returns ``(closed_trade, final_leg_equity_delta)`` so ``equity`` stays bit-exact with net PnL.
    """
    is_tp = exit_reason == "FIXED_TAKE_PROFIT"
    if exit_reason == "LIQUIDATION":
        fill_price = float(raw_exit_price)
        final_slip = 0.0
        final_fee = abs(pos.remaining_qty * fill_price) * cost.effective_liq_fee_rate()
    else:
        slip_rate = _effective_tp_slip_rate(cost) if is_tp else cost.effective_slippage_rate()
        if pos.side == "long":
            fill_price = float(raw_exit_price) * (1.0 - slip_rate)
            final_slip = abs(pos.remaining_qty * (float(raw_exit_price) - fill_price))
        else:
            fill_price = float(raw_exit_price) * (1.0 + slip_rate)
            final_slip = abs(pos.remaining_qty * (fill_price - float(raw_exit_price)))
        fee_rate = cost.effective_tp_fee_rate() if is_tp else cost.effective_sl_fee_rate()
        final_fee = abs(pos.remaining_qty * fill_price) * fee_rate

    if pos.side == "long":
        final_gross = (fill_price - pos.entry_price) * pos.remaining_qty
    else:
        final_gross = (pos.entry_price - fill_price) * pos.remaining_qty

    total_gross = pos.partial_realized_gross_pnl + final_gross
    total_fee = pos.entry_fee + pos.partial_realized_fee + final_fee
    total_slip = pos.entry_slippage + pos.partial_realized_slippage + final_slip
    total_net = total_gross - total_fee + pos.funding_pnl

    # Partial leg equity delta was already credited upon partial close:
    # partial_equity_delta = partial_realized_gross_pnl - partial_realized_fee
    partial_equity_credited = pos.partial_realized_gross_pnl - pos.partial_realized_fee
    final_equity_delta = total_net - partial_equity_credited

    if exit_reason == "LIQUIDATION":
        # Isolated margin caps loss on remaining leg to remaining wallet balance + entry fee share
        max_total_loss = -(pos.initial_margin + pos.entry_fee)
        if total_net < max_total_loss:
            total_net = max_total_loss
            total_gross = total_net + total_fee - pos.funding_pnl
            final_equity_delta = total_net - partial_equity_credited

    r_mult = (total_net / pos.risk_amount_1r) if pos.risk_amount_1r > 0.0 else 0.0
    rec = ClosedBreakoutTrade(
        trade_id=pos.trade_id,
        symbol=pos.symbol,
        side=pos.side,
        entry_ts=pos.entry_ts,
        exit_ts=int(exit_ts),
        entry_price=pos.entry_price,
        exit_price=fill_price,
        initial_qty=pos.initial_qty,
        initial_notional=pos.initial_notional,
        stop_dist=pos.stop_dist,
        isolated_leverage=pos.isolated_leverage,
        initial_margin=pos.initial_margin,
        liq_price_at_exit=pos.liq_price,
        exit_reason=exit_reason,
        partial_taken=pos.partial_taken,
        partial_exit_price=pos.partial_exit_price,
        trail_updates=pos.trail_updates,
        gross_pnl=total_gross,
        fee_paid=total_fee,
        slippage_paid=total_slip,
        funding_pnl=pos.funding_pnl,
        net_pnl=total_net,
        r_multiple=r_mult,
        risk_amount_1r=pos.risk_amount_1r,
    )
    return rec, final_equity_delta


def _summarize_funding_coverage(
    active_days_by_symbol: Mapping[str, set[int]],
    precomputed: Mapping[str, _SymbolDualClockData],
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


def _symbol_cache_key(sym: str, ser_1h: OHLCVSeries, cfg: SwingBreakoutConfig) -> tuple[Any, ...]:
    return (
        "swing_dual_clock",
        sym,
        int(ser_1h.ts[0]) if len(ser_1h) else -1,
        int(ser_1h.ts[-1]) if len(ser_1h) else -1,
        len(ser_1h),
        cfg.trend_ema_len,
        cfg.breakout_len,
        cfg.atr_period,
        cfg.stop_atr_mult,
        str(cfg.volume_filter),
        cfg.volume_sma_window,
        str(cfg.direction_mode),
        cfg.min_stop_pct,
        cfg.max_stop_pct,
    )


class MultiSymbolSwingBreakoutSimulator:
    """Strictly causal 4H-signal / 1H-execution multi-symbol simulator."""

    def __init__(
        self,
        bars_1h_by_symbol: Mapping[str, OHLCVSeries],
        funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]] | None,
        config: SwingBreakoutConfig,
        *,
        venue_constraints: Mapping[str, PerpetualVenueConstraint] | None = None,
        contract_types: Mapping[str, Any] | None = None,
        precomputed_cache: dict[tuple[Any, ...], Any] | None = None,
    ) -> None:
        self._cfg = config
        self._constraints = dict(venue_constraints or {})
        self._precomputed: dict[str, _SymbolDualClockData] = {}
        self._rejected_max_stop_total = 0

        filtered_1h: dict[str, OHLCVSeries] = {}
        closes_map: dict[str, np.ndarray] = {}
        vols_map: dict[str, np.ndarray] = {}
        for sym in config.symbols:
            norm = sym.upper()
            ser_1h = bars_1h_by_symbol.get(norm)
            if ser_1h is None or len(ser_1h) == 0:
                continue
            if int(ser_1h.timeframe_minutes) != 60:
                raise ValueError(
                    f"bars_1h_by_symbol[{norm}] must have timeframe_minutes=60, got {ser_1h.timeframe_minutes}"
                )
            filtered_1h[norm] = ser_1h
            closes_map[norm] = ser_1h.close
            vols_map[norm] = ser_1h.volume

        masks, hygiene = build_tradable_mask(
            closes_map,
            volumes_by_symbol=vols_map,
            contract_types=contract_types,
            exclude_non_crypto=True,
            min_volume=0.0,
        )
        self._hygiene: DataHygieneSummary = hygiene

        for norm, ser_1h in sorted(filtered_1h.items()):
            tradable_1h = masks.get(norm, np.zeros(len(ser_1h), dtype=bool))
            if not bool(np.any(tradable_1h)):
                continue

            ck = _symbol_cache_key(norm, ser_1h, config)
            cached = precomputed_cache.get(ck) if precomputed_cache is not None else None
            if cached is not None:
                ser_4h, dropped_4h, sigs_4h, qvol_24h, ts_1h_map, close_4h_map = cached
            else:
                resampled = strict_resample_ohlcv(ser_1h, 240)
                ser_4h = resampled.series
                dropped_4h = int(resampled.dropped_incomplete)
                sigs_4h = compute_causal_4h_signals(ser_4h, config)
                qvol_24h = _precompute_rolling_quote_volume_24h(ser_1h)
                ts_1h_map = {int(t): i for i, t in enumerate(ser_1h.ts)}
                close_4h_map = {int(t) + FOUR_HOUR_MS: i for i, t in enumerate(ser_4h.ts)}
                if precomputed_cache is not None:
                    precomputed_cache[ck] = (
                        ser_4h,
                        dropped_4h,
                        sigs_4h,
                        qvol_24h,
                        ts_1h_map,
                        close_4h_map,
                    )

            self._rejected_max_stop_total += int(sigs_4h.rejected_max_stop_count)

            raw_fund = sorted(
                ((int(t), float(r)) for t, r in (funding_by_symbol or {}).get(norm, ())),
                key=lambda x: x[0],
            )
            f_ts = [t for t, _ in raw_fund]
            f_rates = [r for _, r in raw_fund]

            self._precomputed[norm] = _SymbolDualClockData(
                symbol=norm,
                series_1h=ser_1h,
                series_4h=ser_4h,
                tradable_1h=tradable_1h,
                quote_vol_24h_1h=qvol_24h,
                signals_4h=sigs_4h,
                ts_1h_to_idx=ts_1h_map,
                close_4h_to_idx=close_4h_map,
                funding_ts=f_ts,
                funding_rates=f_rates,
                funding_pairs=tuple(raw_fund),
                constraint=resolve_venue_constraint(norm, self._constraints),
                resample_dropped_incomplete_4h=dropped_4h,
            )

        self._hygiene_dict = self._aggregate_hygiene()

    def _aggregate_hygiene(self) -> dict[str, Any]:
        out = self._hygiene.to_dict()
        out["dropped_incomplete_4h_buckets"] = {
            sym: pc.resample_dropped_incomplete_4h for sym, pc in sorted(self._precomputed.items())
        }
        return out

    def run(
        self,
        *,
        eval_start_ts_ms: int | None = None,
        eval_end_ts_ms: int | None = None,
        record_id: str | None = None,
        number_of_trials: int = 1,
        store_paths: Mapping[str, Path] | None = None,
        store_file_hashes: Mapping[str, str] | None = None,
        capture_stop_audit_log: bool = False,
    ) -> dict[str, Any]:
        cfg = self._cfg
        cost = cfg.cost

        # Build sorted global 1H timeline restricted to [eval_start_ts_ms, eval_end_ts_ms]
        all_ts_set: set[int] = set()
        for pc in self._precomputed.values():
            for t in pc.series_1h.ts:
                ti = int(t)
                if eval_start_ts_ms is not None and ti < int(eval_start_ts_ms):
                    continue
                if eval_end_ts_ms is not None and ti > int(eval_end_ts_ms):
                    continue
                all_ts_set.add(ti)
        timeline = sorted(all_ts_set)

        equity = float(cfg.initial_equity)
        peak_equity = equity
        circuit_breaker_triggered = False
        circuit_breaker_ts_ms: int | None = None
        would_halt_at_20pct_ts_ms: int | None = None

        open_positions: dict[str, ActiveBreakoutPosition] = {}
        pending_entries: dict[str, PendingBreakoutSignal] = {}
        closed_trades: list[ClosedBreakoutTrade] = []
        cooldown_until_ts: dict[str, int] = {}
        prev_seen_1h_ts: dict[str, int] = {}
        active_days_by_symbol: dict[str, set[int]] = {s: set() for s in self._precomputed}

        daily_equity_by_day: dict[int, float] = {}
        equity_curve_points: list[float] = [equity]
        stop_audit_log: list[dict[str, Any]] = []

        counters: dict[str, int] = {
            "qualified_signals": 0,
            "rejected_max_stop_4h": self._rejected_max_stop_total,
            "rejected_cooldown": 0,
            "rejected_concurrency_cap": 0,
            "rejected_portfolio_risk_cap": 0,
            "rejected_free_margin": 0,
            "rejected_min_notional_or_step": 0,
            "rejected_untradable_entry_bar": 0,
            "rejected_circuit_breaker": 0,
            "scaled_down_by_risk_cap": 0,
            "partial_tp_fills": 0,
            "partial_tp_unsplit_moved_be": 0,
            "trail_stop_updates": 0,
            "liquidations": 0,
            "gap_events": 0,
            "gap_forced_exits": 0,
        }
        rejected_min_notional_by_symbol: dict[str, int] = {s: 0 for s in self._precomputed}
        next_trade_id = 1

        for ts_1h in timeline:
            close_ts_1h = ts_1h + HOUR_MS
            day_id = ts_1h // DAY_MS

            # Track per-symbol 1H gap status at ts_1h
            sym_is_gap: dict[str, bool] = {}
            for sym, pc in self._precomputed.items():
                if ts_1h in pc.ts_1h_to_idx:
                    prev_t = prev_seen_1h_ts.get(sym)
                    is_gap = prev_t is not None and (ts_1h - prev_t) > HOUR_MS
                    if is_gap:
                        counters["gap_events"] += 1
                    sym_is_gap[sym] = is_gap
                    prev_seen_1h_ts[sym] = ts_1h

            # ------------------------------------------------------------------
            # PHASE A: Execute pending 4H signals strictly at next 1H bar open
            # ------------------------------------------------------------------
            due_signals: list[PendingBreakoutSignal] = []
            for sym in list(pending_entries.keys()):
                sig = pending_entries[sym]
                if sig.signal_close_ts == ts_1h:
                    due_signals.append(pending_entries.pop(sym))
                elif sig.signal_close_ts < ts_1h:
                    # Stale signal across a data gap: drop safely
                    pending_entries.pop(sym)

            if due_signals:
                # Deterministic tie-break: breakout_strength_in_atr DESC -> quote_vol_24h DESC -> symbol ASC
                due_signals.sort(key=lambda s: (-s.breakout_strength_atr, -s.quote_volume_24h, s.symbol))
                for sig in due_signals:
                    sym = sig.symbol
                    if circuit_breaker_triggered:
                        counters["rejected_circuit_breaker"] += 1
                        continue
                    if sym in open_positions:
                        continue
                    if ts_1h < cooldown_until_ts.get(sym, -1):
                        counters["rejected_cooldown"] += 1
                        continue
                    pc = self._precomputed[sym]
                    idx_1h = pc.ts_1h_to_idx.get(ts_1h)
                    if idx_1h is None or not bool(pc.tradable_1h[idx_1h]) or sym_is_gap.get(sym, False):
                        counters["rejected_untradable_entry_bar"] += 1
                        continue
                    if len(open_positions) >= cfg.max_concurrent_positions:
                        counters["rejected_concurrency_cap"] += 1
                        continue

                    # Open risk cap check (positions at/past breakeven contribute 0 risk)
                    current_open_risk = sum(p.current_open_risk_usdt() for p in open_positions.values())
                    risk_cap_usdt = max(0.0, cfg.portfolio_risk_cap * equity)
                    avail_risk = max(0.0, risk_cap_usdt - current_open_risk)
                    target_risk = max(0.0, cfg.risk_per_trade_pct * equity)

                    if target_risk > avail_risk + 1e-12:
                        if cfg.portfolio_risk_policy is PortfolioRiskPolicy.REJECT or avail_risk <= 0.0:
                            counters["rejected_portfolio_risk_cap"] += 1
                            continue
                        effective_risk = avail_risk
                        counters["scaled_down_by_risk_cap"] += 1
                    else:
                        effective_risk = target_risk

                    raw_open = float(pc.series_1h.open[idx_1h])
                    if not (math.isfinite(raw_open) and raw_open > 0.0):
                        counters["rejected_untradable_entry_bar"] += 1
                        continue

                    slip_rate = cost.effective_slippage_rate()
                    if sig.side == "long":
                        entry_px = raw_open * (1.0 + slip_rate)
                        stop_px = entry_px * (1.0 - sig.stop_dist)
                    else:
                        entry_px = raw_open * (1.0 - slip_rate)
                        stop_px = entry_px * (1.0 + sig.stop_dist)

                    iso_lev = compute_isolated_leverage(
                        sig.stop_dist,
                        max_leverage=cfg.max_leverage,
                        safety_factor=cfg.leverage_safety_factor,
                    )

                    # Cap notional by available free margin so we never spend negative free cash
                    locked_margin = sum(max(0.0, p.isolated_wallet_balance) for p in open_positions.values())
                    free_margin = max(0.0, equity - locked_margin)
                    if free_margin <= 0.0:
                        counters["rejected_free_margin"] += 1
                        continue

                    target_notional = effective_risk / sig.stop_dist
                    max_affordable_notional = (free_margin * 0.995) * iso_lev
                    if target_notional > max_affordable_notional:
                        target_notional = max_affordable_notional

                    qty, notional, rej = quantize_order_quantity(target_notional, entry_px, pc.constraint)
                    if rej is not None or qty <= 0.0:
                        counters["rejected_min_notional_or_step"] += 1
                        rejected_min_notional_by_symbol[sym] = rejected_min_notional_by_symbol.get(sym, 0) + 1
                        continue

                    entry_fee = notional * cost.effective_entry_fee_rate()
                    entry_slip = abs(qty * (entry_px - raw_open))
                    init_margin = notional / float(iso_lev)
                    if init_margin + entry_fee > free_margin + 1e-9:
                        counters["rejected_free_margin"] += 1
                        continue

                    liq_px = compute_isolated_liquidation_price(
                        sig.side,
                        entry_price=entry_px,
                        qty=qty,
                        isolated_wallet_balance=init_margin,
                        constraint=pc.constraint,
                    )

                    # Breakeven price accounts for roundtrip taker fee + slippage
                    rt_cost_rate = (
                        cost.effective_entry_fee_rate()
                        + cost.effective_sl_fee_rate()
                        + 2.0 * cost.effective_slippage_rate()
                    )
                    r_dist = entry_px * sig.stop_dist
                    if sig.side == "long":
                        be_px = entry_px * (1.0 + rt_cost_rate)
                        partial_tp_px = (
                            entry_px + cfg.partial_tp_r * r_dist
                            if cfg.exit_mode is ExitMode.PARTIAL_BE_TRAILING
                            else None
                        )
                        fixed_tp_px = (
                            entry_px + cfg.fixed_tp_rr * r_dist
                            if cfg.exit_mode is ExitMode.FIXED_RR2_CONTROL
                            else None
                        )
                    else:
                        be_px = entry_px * (1.0 - rt_cost_rate)
                        partial_tp_px = (
                            entry_px - cfg.partial_tp_r * r_dist
                            if cfg.exit_mode is ExitMode.PARTIAL_BE_TRAILING
                            else None
                        )
                        fixed_tp_px = (
                            entry_px - cfg.fixed_tp_rr * r_dist
                            if cfg.exit_mode is ExitMode.FIXED_RR2_CONTROL
                            else None
                        )

                    actual_risk_1r = abs(entry_px - stop_px) * qty
                    pos = ActiveBreakoutPosition(
                        trade_id=next_trade_id,
                        symbol=sym,
                        side=sig.side,
                        entry_ts=ts_1h,
                        entry_price=entry_px,
                        initial_qty=qty,
                        remaining_qty=qty,
                        initial_notional=notional,
                        stop_price=stop_px,
                        stop_effective_from_ts=ts_1h,
                        stop_kind="STOP_LOSS",
                        breakeven_price=be_px,
                        partial_tp_price=partial_tp_px,
                        fixed_tp_price=fixed_tp_px,
                        stop_dist=sig.stop_dist,
                        isolated_leverage=iso_lev,
                        initial_margin=init_margin,
                        isolated_wallet_balance=init_margin,
                        liq_price=liq_px,
                        risk_amount_1r=actual_risk_1r,
                        entry_fee=entry_fee,
                        entry_slippage=entry_slip,
                        highest_close_4h=entry_px,
                        lowest_close_4h=entry_px,
                        last_funding_ts=ts_1h,
                    )
                    next_trade_id += 1
                    open_positions[sym] = pos

            # ------------------------------------------------------------------
            # PHASE B: Accrue real funding & check 1H exits in STRICT conservative order
            #   Liquidation -> Stop / Trail / BE -> Gap Forced Exit -> Partial/Fixed TP
            # ------------------------------------------------------------------
            for sym in sorted(list(open_positions.keys())):
                pos = open_positions[sym]
                pc = self._precomputed[sym]
                idx_1h = pc.ts_1h_to_idx.get(ts_1h)
                if idx_1h is None:
                    continue

                pos.active_days.add(day_id)
                active_days_by_symbol[sym].add(day_id)

                # Accrue exact timestamp historical funding settlements
                _apply_funding_settlements(
                    pos,
                    bar_close_ts=close_ts_1h,
                    funding_ts=pc.funding_ts,
                    funding_rates=pc.funding_rates,
                    constraint=pc.constraint,
                )

                bar_o = float(pc.series_1h.open[idx_1h])
                bar_h = float(pc.series_1h.high[idx_1h])
                bar_l = float(pc.series_1h.low[idx_1h])
                is_gap = sym_is_gap.get(sym, False)

                # Stop price checked on this 1H bar MUST have been set strictly <= ts_1h
                assert pos.stop_effective_from_ts <= ts_1h
                active_stop = pos.stop_price

                if capture_stop_audit_log:
                    stop_audit_log.append(
                        {
                            "trade_id": pos.trade_id,
                            "symbol": sym,
                            "bar_1h_open_ts": ts_1h,
                            "active_stop_checked": active_stop,
                            "stop_effective_from_ts": pos.stop_effective_from_ts,
                            "stop_kind": pos.stop_kind,
                        }
                    )

                exit_reason: str | None = None
                raw_exit_px: float | None = None

                if pos.side == "long":
                    # 1. Liquidation (highest priority)
                    if pos.liq_price > 0.0 and bar_l <= pos.liq_price:
                        exit_reason = "LIQUIDATION"
                        raw_exit_px = min(bar_o, pos.liq_price)
                    # 2. Stop Loss / Trailing Stop / Breakeven Stop
                    elif bar_l <= active_stop:
                        exit_reason = pos.stop_kind
                        raw_exit_px = min(bar_o, active_stop)
                    # 2b. Multi-bar data gap forced exit (never pretend continuous fill across 120h gap)
                    elif is_gap:
                        exit_reason = "GAP_FORCED_EXIT"
                        raw_exit_px = bar_o
                    # 3a. Fixed 1:2 RR Take Profit (control group)
                    elif pos.fixed_tp_price is not None:
                        tp_hit = (
                            (bar_h > pos.fixed_tp_price)
                            if cost.tp_requires_strict_penetration
                            else (bar_h >= pos.fixed_tp_price)
                        )
                        if tp_hit:
                            exit_reason = "FIXED_TAKE_PROFIT"
                            raw_exit_px = pos.fixed_tp_price
                    # 3b. Partial TP (+1.5R) -> close 50% Maker & move remaining stop to BE (effective NEXT 1H bar!)
                    elif pos.partial_tp_price is not None and not pos.partial_taken:
                        tp_hit = (
                            (bar_h > pos.partial_tp_price)
                            if cost.tp_requires_strict_penetration
                            else (bar_h >= pos.partial_tp_price)
                        )
                        if tp_hit:
                            p_qty, left_qty = _quantize_partial_qty(
                                pos.remaining_qty,
                                cfg.partial_tp_fraction,
                                pc.constraint,
                            )
                            pos.partial_taken = True
                            if p_qty > 0.0:
                                tp_slip_rate = _effective_tp_slip_rate(cost)
                                p_fill = pos.partial_tp_price * (1.0 - tp_slip_rate)
                                p_slip = abs(p_qty * (pos.partial_tp_price - p_fill))
                                p_fee = abs(p_qty * p_fill) * cost.effective_tp_fee_rate()
                                p_gross = (p_fill - pos.entry_price) * p_qty

                                old_qty = pos.remaining_qty
                                pos.remaining_qty = left_qty
                                pos.isolated_wallet_balance *= left_qty / old_qty
                                pos.liq_price = compute_isolated_liquidation_price(
                                    pos.side,
                                    entry_price=pos.entry_price,
                                    qty=pos.remaining_qty,
                                    isolated_wallet_balance=pos.isolated_wallet_balance,
                                    constraint=pc.constraint,
                                )
                                pos.partial_realized_gross_pnl += p_gross
                                pos.partial_realized_fee += p_fee
                                pos.partial_realized_slippage += p_slip
                                pos.partial_exit_price = p_fill
                                pos.partial_exit_qty = p_qty
                                equity += p_gross - p_fee
                                counters["partial_tp_fills"] += 1
                            else:
                                counters["partial_tp_unsplit_moved_be"] += 1

                            # Move remaining stop to breakeven STRICTLY for subsequent 1H bars
                            if pos.breakeven_price > pos.stop_price:
                                pos.stop_price = pos.breakeven_price
                                pos.stop_effective_from_ts = close_ts_1h
                                pos.stop_kind = "BREAKEVEN_STOP"
                else:
                    # Exact symmetric short side
                    if math.isfinite(pos.liq_price) and bar_h >= pos.liq_price:
                        exit_reason = "LIQUIDATION"
                        raw_exit_px = max(bar_o, pos.liq_price)
                    elif bar_h >= active_stop:
                        exit_reason = pos.stop_kind
                        raw_exit_px = max(bar_o, active_stop)
                    elif is_gap:
                        exit_reason = "GAP_FORCED_EXIT"
                        raw_exit_px = bar_o
                    elif pos.fixed_tp_price is not None:
                        tp_hit = (
                            (bar_l < pos.fixed_tp_price)
                            if cost.tp_requires_strict_penetration
                            else (bar_l <= pos.fixed_tp_price)
                        )
                        if tp_hit:
                            exit_reason = "FIXED_TAKE_PROFIT"
                            raw_exit_px = pos.fixed_tp_price
                    elif pos.partial_tp_price is not None and not pos.partial_taken:
                        tp_hit = (
                            (bar_l < pos.partial_tp_price)
                            if cost.tp_requires_strict_penetration
                            else (bar_l <= pos.partial_tp_price)
                        )
                        if tp_hit:
                            p_qty, left_qty = _quantize_partial_qty(
                                pos.remaining_qty,
                                cfg.partial_tp_fraction,
                                pc.constraint,
                            )
                            pos.partial_taken = True
                            if p_qty > 0.0:
                                tp_slip_rate = _effective_tp_slip_rate(cost)
                                p_fill = pos.partial_tp_price * (1.0 + tp_slip_rate)
                                p_slip = abs(p_qty * (p_fill - pos.partial_tp_price))
                                p_fee = abs(p_qty * p_fill) * cost.effective_tp_fee_rate()
                                p_gross = (pos.entry_price - p_fill) * p_qty

                                old_qty = pos.remaining_qty
                                pos.remaining_qty = left_qty
                                pos.isolated_wallet_balance *= left_qty / old_qty
                                pos.liq_price = compute_isolated_liquidation_price(
                                    pos.side,
                                    entry_price=pos.entry_price,
                                    qty=pos.remaining_qty,
                                    isolated_wallet_balance=pos.isolated_wallet_balance,
                                    constraint=pc.constraint,
                                )
                                pos.partial_realized_gross_pnl += p_gross
                                pos.partial_realized_fee += p_fee
                                pos.partial_realized_slippage += p_slip
                                pos.partial_exit_price = p_fill
                                pos.partial_exit_qty = p_qty
                                equity += p_gross - p_fee
                                counters["partial_tp_fills"] += 1
                            else:
                                counters["partial_tp_unsplit_moved_be"] += 1

                            if pos.breakeven_price < pos.stop_price:
                                pos.stop_price = pos.breakeven_price
                                pos.stop_effective_from_ts = close_ts_1h
                                pos.stop_kind = "BREAKEVEN_STOP"

                if exit_reason is not None and raw_exit_px is not None:
                    open_positions.pop(sym)
                    rec, eq_delta = _settle_final_exit(
                        pos,
                        exit_ts=close_ts_1h,
                        raw_exit_price=raw_exit_px,
                        exit_reason=exit_reason,
                        cost=cost,
                    )
                    closed_trades.append(rec)
                    equity += eq_delta
                    if exit_reason == "LIQUIDATION":
                        counters["liquidations"] += 1
                    elif exit_reason == "GAP_FORCED_EXIT":
                        counters["gap_forced_exits"] += 1
                    if rec.net_pnl <= 0.0 and cfg.cooldown_4h_bars > 0:
                        cooldown_until_ts[sym] = close_ts_1h + cfg.cooldown_4h_bars * FOUR_HOUR_MS

            # ------------------------------------------------------------------
            # PHASE C: Dual-track intrabar & mark-to-market drawdown accounting
            # ------------------------------------------------------------------
            mtm_close_unrealized = 0.0
            mtm_worst_unrealized = 0.0
            for sym, pos in open_positions.items():
                pc = self._precomputed[sym]
                idx_1h = pc.ts_1h_to_idx.get(ts_1h)
                if idx_1h is None:
                    continue
                c_px = float(pc.series_1h.close[idx_1h])
                if pos.side == "long":
                    u_close = (c_px - pos.entry_price) * pos.remaining_qty - pos.entry_fee + pos.funding_pnl
                    worst_px = max(float(pc.series_1h.low[idx_1h]), pos.stop_price)
                    u_worst = (worst_px - pos.entry_price) * pos.remaining_qty - pos.entry_fee + pos.funding_pnl
                else:
                    u_close = (pos.entry_price - c_px) * pos.remaining_qty - pos.entry_fee + pos.funding_pnl
                    worst_px = min(float(pc.series_1h.high[idx_1h]), pos.stop_price)
                    u_worst = (pos.entry_price - worst_px) * pos.remaining_qty - pos.entry_fee + pos.funding_pnl
                mtm_close_unrealized += u_close
                mtm_worst_unrealized += u_worst

            mtm_close_equity = max(0.0, equity + mtm_close_unrealized)
            mtm_worst_equity = max(0.0, equity + mtm_worst_unrealized)
            peak_equity = max(peak_equity, mtm_close_equity)
            dd_worst = ((peak_equity - mtm_worst_equity) / peak_equity) if peak_equity > 0.0 else 0.0

            if would_halt_at_20pct_ts_ms is None and dd_worst >= cfg.max_account_drawdown_pct:
                would_halt_at_20pct_ts_ms = close_ts_1h

            if cfg.enforce_drawdown_halt and not circuit_breaker_triggered and dd_worst >= cfg.max_account_drawdown_pct:
                circuit_breaker_triggered = True
                circuit_breaker_ts_ms = close_ts_1h
                pending_entries.clear()
                for sym in sorted(list(open_positions.keys())):
                    pos = open_positions.pop(sym)
                    pc = self._precomputed[sym]
                    idx_1h = pc.ts_1h_to_idx.get(ts_1h)
                    exit_px = float(pc.series_1h.close[idx_1h]) if idx_1h is not None else pos.entry_price
                    rec, eq_delta = _settle_final_exit(
                        pos,
                        exit_ts=close_ts_1h,
                        raw_exit_price=exit_px,
                        exit_reason="CIRCUIT_BREAKER",
                        cost=cost,
                    )
                    closed_trades.append(rec)
                    equity += eq_delta
                mtm_close_equity = max(0.0, equity)

            daily_equity_by_day[day_id] = mtm_close_equity
            equity_curve_points.append(mtm_close_equity)

            # ------------------------------------------------------------------
            # PHASE D: 4H Bar-Close Processing (strictly AFTER Phase B 1H checks!)
            #   D1. Monotonic Chandelier trailing stop update -> effective NEXT 1H bar ONLY
            #   D2. New 4H breakout signal evaluation -> queued for NEXT 1H bar open
            # ------------------------------------------------------------------
            for sym, pc in self._precomputed.items():
                idx_4h = pc.close_4h_to_idx.get(close_ts_1h)
                if idx_4h is None:
                    continue

                # D1: Advance Chandelier trailing stop for open positions strictly for subsequent 1H bars
                pos = open_positions.get(sym)
                if (
                    pos is not None
                    and cfg.exit_mode in (ExitMode.TRAILING_PURE, ExitMode.PARTIAL_BE_TRAILING)
                    and pos.entry_ts < close_ts_1h
                ):
                    c4 = float(pc.series_4h.close[idx_4h])
                    atr4 = float(pc.signals_4h.atr[idx_4h])
                    if math.isfinite(c4) and math.isfinite(atr4) and atr4 > 0.0:
                        if pos.side == "long":
                            pos.highest_close_4h = max(pos.highest_close_4h, c4)
                            cand = pos.highest_close_4h - cfg.trail_atr_mult * atr4
                            if cand > pos.stop_price:
                                pos.stop_price = cand
                                pos.stop_effective_from_ts = close_ts_1h
                                pos.stop_kind = "TRAILING_STOP"
                                pos.trail_updates += 1
                                counters["trail_stop_updates"] += 1
                        else:
                            pos.lowest_close_4h = min(pos.lowest_close_4h, c4)
                            cand = pos.lowest_close_4h + cfg.trail_atr_mult * atr4
                            if cand < pos.stop_price:
                                pos.stop_price = cand
                                pos.stop_effective_from_ts = close_ts_1h
                                pos.stop_kind = "TRAILING_STOP"
                                pos.trail_updates += 1
                                counters["trail_stop_updates"] += 1

                # D2: Evaluate new 4H entry signal strictly at 4H close
                if circuit_breaker_triggered or pos is not None:
                    continue
                side = pc.signals_4h.signal_side[idx_4h]
                if side is None:
                    continue
                if close_ts_1h < cooldown_until_ts.get(sym, -1):
                    counters["rejected_cooldown"] += 1
                    continue

                sd = float(pc.signals_4h.stop_dist[idx_4h])
                atr4 = float(pc.signals_4h.atr[idx_4h])
                strength = float(pc.signals_4h.breakout_strength_atr[idx_4h])
                idx_1h = pc.ts_1h_to_idx.get(ts_1h)
                qvol_24h = float(pc.quote_vol_24h_1h[idx_1h]) if idx_1h is not None else 0.0

                counters["qualified_signals"] += 1
                pending_entries[sym] = PendingBreakoutSignal(
                    symbol=sym,
                    side=side,
                    signal_4h_open_ts=int(pc.series_4h.ts[idx_4h]),
                    signal_close_ts=close_ts_1h,
                    stop_dist=sd,
                    atr_4h=atr4,
                    breakout_strength_atr=strength,
                    quote_volume_24h=qvol_24h,
                )

        # Close remaining open positions at final bar close for clean end-of-window accounting
        if timeline:
            final_ts = timeline[-1]
            final_close_ts = final_ts + HOUR_MS
            for sym in sorted(list(open_positions.keys())):
                pos = open_positions.pop(sym)
                pc = self._precomputed[sym]
                idx_1h = pc.ts_1h_to_idx.get(final_ts)
                final_px = float(pc.series_1h.close[idx_1h]) if idx_1h is not None else float(pc.series_1h.close[-1])
                rec, eq_delta = _settle_final_exit(
                    pos,
                    exit_ts=final_close_ts,
                    raw_exit_price=final_px,
                    exit_reason="END_OF_DATA",
                    cost=cost,
                )
                closed_trades.append(rec)
                equity += eq_delta
            final_day = final_ts // DAY_MS
            daily_equity_by_day[final_day] = max(0.0, equity)
            equity_curve_points.append(max(0.0, equity))

        return self._build_result_payload(
            timeline=timeline,
            closed_trades=closed_trades,
            daily_equity_by_day=daily_equity_by_day,
            equity_curve_points=equity_curve_points,
            final_equity=equity,
            circuit_breaker_triggered=circuit_breaker_triggered,
            circuit_breaker_ts_ms=circuit_breaker_ts_ms,
            would_halt_at_20pct_ts_ms=would_halt_at_20pct_ts_ms,
            counters=counters,
            rejected_min_notional_by_symbol=rejected_min_notional_by_symbol,
            active_days_by_symbol=active_days_by_symbol,
            record_id=record_id,
            number_of_trials=number_of_trials,
            store_paths=store_paths,
            store_file_hashes=store_file_hashes,
            stop_audit_log=stop_audit_log if capture_stop_audit_log else None,
        )

    def _build_result_payload(
        self,
        *,
        timeline: list[int],
        closed_trades: list[ClosedBreakoutTrade],
        daily_equity_by_day: Mapping[int, float],
        equity_curve_points: list[float],
        final_equity: float,
        circuit_breaker_triggered: bool,
        circuit_breaker_ts_ms: int | None,
        would_halt_at_20pct_ts_ms: int | None,
        counters: Mapping[str, int],
        rejected_min_notional_by_symbol: Mapping[str, int],
        active_days_by_symbol: Mapping[str, set[int]],
        record_id: str | None,
        number_of_trials: int,
        store_paths: Mapping[str, Path] | None,
        store_file_hashes: Mapping[str, str] | None,
        stop_audit_log: list[dict[str, Any]] | None,
    ) -> dict[str, Any]:
        cfg = self._cfg
        daily_days: list[int] = []
        daily_returns: list[float] = []
        if daily_equity_by_day:
            first_day = min(daily_equity_by_day)
            last_day = max(daily_equity_by_day)
            prev_eq = float(cfg.initial_equity)
            for d in range(first_day, last_day + 1):
                eq_d = float(daily_equity_by_day.get(d, prev_eq))
                r = (eq_d - prev_eq) / prev_eq if prev_eq > 0.0 else 0.0
                daily_days.append(d)
                daily_returns.append(r)
                prev_eq = eq_d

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

        n_trades = len(closed_trades)
        wins = [t for t in closed_trades if t.net_pnl > 0.0]
        losses = [t for t in closed_trades if t.net_pnl <= 0.0]
        long_trades = [t for t in closed_trades if t.side == "long"]
        short_trades = [t for t in closed_trades if t.side == "short"]
        win_rate = (len(wins) / float(n_trades)) if n_trades > 0 else 0.0
        avg_win_r = (sum(t.r_multiple for t in wins) / len(wins)) if wins else 0.0
        avg_loss_r = (abs(sum(t.r_multiple for t in losses)) / len(losses)) if losses else 0.0
        payoff_ratio = (avg_win_r / avg_loss_r) if avg_loss_r > 0.0 else None
        expectancy_r = (sum(t.r_multiple for t in closed_trades) / float(n_trades)) if n_trades > 0 else 0.0
        expectancy_usdt = (sum(t.net_pnl for t in closed_trades) / float(n_trades)) if n_trades > 0 else 0.0

        gross_pnl = sum(t.gross_pnl for t in closed_trades)
        total_fees = sum(t.fee_paid for t in closed_trades)
        total_slippage = sum(t.slippage_paid for t in closed_trades)
        total_funding = sum(t.funding_pnl for t in closed_trades)
        net_pnl = sum(t.net_pnl for t in closed_trades)
        total_return = (final_equity - cfg.initial_equity) / cfg.initial_equity
        gross_return = gross_pnl / cfg.initial_equity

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
            notes="UTC daily mark-to-market compounded portfolio returns (24x7 crypto 365d, dual 4H/1H clock)",
        )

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
            "gross_pnl": round(gross_pnl, 6),
            "net_pnl": round(net_pnl, 6),
            "gross_return": round(gross_return, 6),
            "total_return": round(total_return, 6),
            "total_fees": round(total_fees, 6),
            "total_slippage": round(total_slippage, 6),
            "total_funding": round(total_funding, 6),
            "trades": n_trades,
            "long_trades": len(long_trades),
            "short_trades": len(short_trades),
            "long_expectancy_r": round(
                (sum(t.r_multiple for t in long_trades) / len(long_trades)) if long_trades else 0.0, 6
            ),
            "short_expectancy_r": round(
                (sum(t.r_multiple for t in short_trades) / len(short_trades)) if short_trades else 0.0, 6
            ),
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
            "liquidation_count": int(counters["liquidations"]),
            "step_min_notional_rejections": step_rej_total,
            "step_min_notional_rejection_rate": round(step_rej_rate, 6),
            "step_min_notional_rejections_by_symbol": dict(sorted(rejected_min_notional_by_symbol.items())),
            "enforce_drawdown_halt": bool(cfg.enforce_drawdown_halt),
            "circuit_breaker_triggered": bool(circuit_breaker_triggered),
            "circuit_breaker_ts_ms": circuit_breaker_ts_ms,
            "would_halt_at_20pct_ts_ms": would_halt_at_20pct_ts_ms,
            "would_halt_at_20pct_date": (
                _utc_date_from_ms(would_halt_at_20pct_ts_ms) if would_halt_at_20pct_ts_ms is not None else None
            ),
            "gap_events": int(counters["gap_events"]),
            "gap_forced_exits": int(counters["gap_forced_exits"]),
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
            "end_ts_ms": (timeline[-1] + HOUR_MS) if timeline else None,
            "symbols_active": sorted(self._precomputed.keys()),
            "summary": summary,
            "counters": dict(counters),
            "data_hygiene": self._hygiene_dict,
            "funding_diagnostics": funding_diag,
            "validation_diagnostics": val_diag,
            "daily_days": daily_days,
            "daily_returns": daily_returns,
            "trades": [t.to_dict() for t in closed_trades],
            "store_file_hashes": store_hashes,
        }
        if stop_audit_log is not None:
            payload["stop_audit_log"] = stop_audit_log
        return payload


def run_swing_breakout_backtest(
    bars_1h_by_symbol: Mapping[str, OHLCVSeries],
    funding_by_symbol: Mapping[str, Sequence[tuple[int, float]]] | None,
    config: SwingBreakoutConfig,
    *,
    eval_start_ts_ms: int | None = None,
    eval_end_ts_ms: int | None = None,
    venue_constraints: Mapping[str, PerpetualVenueConstraint] | None = None,
    contract_types: Mapping[str, Any] | None = None,
    record_id: str | None = None,
    number_of_trials: int = 1,
    store_paths: Mapping[str, Path] | None = None,
    store_file_hashes: Mapping[str, str] | None = None,
    capture_stop_audit_log: bool = False,
    precomputed_cache: dict[tuple[Any, ...], Any] | None = None,
) -> dict[str, Any]:
    """Run a strictly causal dual-clock (4H/1H) multi-symbol Swing Trend Breakout backtest."""
    sim = MultiSymbolSwingBreakoutSimulator(
        bars_1h_by_symbol=bars_1h_by_symbol,
        funding_by_symbol=funding_by_symbol,
        config=config,
        venue_constraints=venue_constraints,
        contract_types=contract_types,
        precomputed_cache=precomputed_cache,
    )
    return sim.run(
        eval_start_ts_ms=eval_start_ts_ms,
        eval_end_ts_ms=eval_end_ts_ms,
        record_id=record_id,
        number_of_trials=number_of_trials,
        store_paths=store_paths,
        store_file_hashes=store_file_hashes,
        capture_stop_audit_log=capture_stop_audit_log,
    )


__all__ = [
    "ActiveBreakoutPosition",
    "ClosedBreakoutTrade",
    "MultiSymbolSwingBreakoutSimulator",
    "PendingBreakoutSignal",
    "run_swing_breakout_backtest",
]
