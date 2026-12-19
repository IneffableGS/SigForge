"""True multi-asset shared-capital portfolio research engine.

Replaces independent single-account PnL summation with a unified cash & equity account,
synchronized multi-asset bar clock, next-bar-open causal execution, dynamic weighting,
portfolio gross/net/per-asset risk caps, liquidity-capped partial fills, real Funding
settlement calendar cashflow attribution, historical contract precision checks, and
terminal liquidation accounting.

Strictly EXPLORATORY (``ENGINE = "shared_capital_portfolio/1"``,
``stat_kind = "EXPLORATORY"``, ``authorizes_orders = False``). Never touches
``layer5_execution`` or closed Phase 2-5 contracts.
"""
from __future__ import annotations

import hashlib
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from sigforge.contracts.funding_semantics import (
    FundingCoverageStatus,
    FundingIndex,
    FundingStatus,
    summarize_funding_window,
)
from sigforge.contracts.risk_metrics import (
    MetricsSemantics,
    cagr,
    calmar,
    max_drawdown,
    sharpe,
    sortino,
)
from sigforge.core.canonical_json import canonical_json
from sigforge.layer7_evolution.research.bootstrap import moving_block_bootstrap
from sigforge.layer7_evolution.research.historical_precision import (
    HistoricalPrecisionRegistry,
    audit_universe_historical_precision,
)
from sigforge.layer7_evolution.research.shared_events import SharedExecution, _EventAccount
from sigforge.layer7_evolution.research.stat_arb_backtest import validate_bar_clock
from sigforge.layer7_evolution.research.validation_diagnostics import (
    single_run_validation_diagnostics,
)

ENGINE = "shared_capital_portfolio/1"
KIND = "shared_capital_portfolio"


@dataclass(frozen=True)
class AssetBarPanel:
    """Aligned OHLCV bars for one contract on the shared portfolio clock."""

    symbol: str
    open: np.ndarray
    high: np.ndarray
    low: np.ndarray
    close: np.ndarray
    volume: np.ndarray

    def __post_init__(self) -> None:
        if not str(self.symbol).strip():
            raise ValueError("symbol must be non-empty")
        lens = {len(self.open), len(self.high), len(self.low), len(self.close), len(self.volume)}
        if len(lens) != 1 or next(iter(lens)) == 0:
            raise ValueError(f"OHLCV arrays for {self.symbol} must be non-empty and equal length")
        for arr_name, arr in (
            ("open", self.open),
            ("high", self.high),
            ("low", self.low),
            ("close", self.close),
        ):
            if not np.all(np.isfinite(arr)) or np.any(arr <= 0.0):
                raise ValueError(f"{self.symbol}.{arr_name} must be finite and strictly positive")
        if not np.all(np.isfinite(self.volume)) or np.any(self.volume < 0.0):
            raise ValueError(f"{self.symbol}.volume must be finite and >= 0")


@dataclass(frozen=True)
class SharedPortfolioSpec:
    """Immutable specification for a shared-capital multi-asset portfolio simulation."""

    symbols: tuple[str, ...]
    bar_hours: float = 1.0
    initial_equity: float = 100_000.0
    weighting_mode: str = "inverse_vol"  # "inverse_vol" | "equal_signal" | "vol_target"
    vol_window: int = 24
    target_annual_vol: float = 0.25
    max_gross_leverage: float = 1.0
    max_net_exposure: float = 1.0
    max_weight_per_asset: float = 0.50
    rebalance_threshold: float = 0.02
    fee_bps: float = 5.0
    slippage_bps: float = 3.5
    max_volume_participation: float | None = 0.10
    max_drawdown_halt: float | None = None
    liquidate_at_end: bool = True
    require_historical_precision: bool = False
    pit_universe_status: str = "FIXED_SURVIVING_UNIVERSE_DISCLOSED"
    block_size: int = 4
    n_boot: int = 500
    seed: int = 0

    def __post_init__(self) -> None:
        syms = tuple(str(s).strip().upper() for s in self.symbols)
        if len(syms) < 2 or len(set(syms)) != len(syms):
            raise ValueError("SharedPortfolioSpec requires >= 2 distinct symbols")
        if self.bar_hours <= 0.0 or self.initial_equity <= 0.0:
            raise ValueError("bar_hours and initial_equity must be > 0")
        if self.weighting_mode not in ("inverse_vol", "equal_signal", "vol_target"):
            raise ValueError("weighting_mode must be inverse_vol, equal_signal, or vol_target")
        if self.vol_window < 3:
            raise ValueError("vol_window must be >= 3")
        if self.target_annual_vol <= 0.0:
            raise ValueError("target_annual_vol must be > 0")
        if self.max_gross_leverage <= 0.0 or self.max_net_exposure <= 0.0 or self.max_weight_per_asset <= 0.0:
            raise ValueError("exposure limits must be > 0")
        if self.rebalance_threshold < 0.0 or self.fee_bps < 0.0 or self.slippage_bps < 0.0:
            raise ValueError("rebalance_threshold, fee_bps, slippage_bps must be >= 0")
        if self.max_volume_participation is not None and not (0.0 < self.max_volume_participation <= 1.0):
            raise ValueError("max_volume_participation must be in (0, 1]")
        if self.max_drawdown_halt is not None and not (0.0 < self.max_drawdown_halt < 1.0):
            raise ValueError("max_drawdown_halt must be in (0, 1)")

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": ENGINE,
            "symbols": list(self.symbols),
            "bar_hours": float(self.bar_hours),
            "initial_equity": float(self.initial_equity),
            "weighting_mode": self.weighting_mode,
            "vol_window": int(self.vol_window),
            "target_annual_vol": float(self.target_annual_vol),
            "max_gross_leverage": float(self.max_gross_leverage),
            "max_net_exposure": float(self.max_net_exposure),
            "max_weight_per_asset": float(self.max_weight_per_asset),
            "rebalance_threshold": float(self.rebalance_threshold),
            "fee_bps": float(self.fee_bps),
            "slippage_bps": float(self.slippage_bps),
            "max_volume_participation": self.max_volume_participation,
            "max_drawdown_halt": self.max_drawdown_halt,
            "liquidate_at_end": bool(self.liquidate_at_end),
            "require_historical_precision": bool(self.require_historical_precision),
            "pit_universe_status": self.pit_universe_status,
            "block_size": int(self.block_size),
            "n_boot": int(self.n_boot),
            "seed": int(self.seed),
        }

    def spec_sha256(self) -> str:
        return hashlib.sha256(canonical_json(self.to_dict()).encode("utf-8")).hexdigest()


def _quantize_down(qty: float, step: float | None) -> float:
    if step is None or step <= 0.0:
        return qty
    return math.floor((abs(qty) + 1e-12) / step) * step * (1.0 if qty >= 0 else -1.0)


def _compute_target_weights(
    raw_signals: Mapping[str, float],
    vols: Mapping[str, float],
    spec: SharedPortfolioSpec,
    periods_per_year: float,
) -> dict[str, float]:
    """Compute risk-budgeted, capped multi-asset target weights simultaneously."""
    active = {s: float(v) for s, v in raw_signals.items() if math.isfinite(v) and abs(v) > 1e-12}
    weights = {s: 0.0 for s in spec.symbols}
    if not active:
        return weights

    raw_w: dict[str, float] = {}
    if spec.weighting_mode == "equal_signal":
        norm = sum(abs(v) for v in active.values())
        for s, sig in active.items():
            raw_w[s] = (sig / norm) * spec.max_gross_leverage
    elif spec.weighting_mode == "inverse_vol":
        inv = {}
        for s, sig in active.items():
            v = vols.get(s, 0.0)
            if v > 1e-12:
                inv[s] = math.copysign(1.0, sig) * (abs(sig) / v)
        denom = sum(abs(x) for x in inv.values())
        if denom > 1e-12:
            for s, val in inv.items():
                raw_w[s] = (val / denom) * spec.max_gross_leverage
    else:  # vol_target
        n_act = len(active)
        per_asset_vol = spec.target_annual_vol / math.sqrt(max(1, n_act))
        for s, sig in active.items():
            ann_vol = vols.get(s, 0.0) * math.sqrt(periods_per_year)
            if ann_vol > 1e-12:
                raw_w[s] = math.copysign(min(spec.max_weight_per_asset, per_asset_vol / ann_vol), sig)

    # Enforce per-asset cap.
    for s, w in raw_w.items():
        weights[s] = max(-spec.max_weight_per_asset, min(spec.max_weight_per_asset, w))

    # Enforce gross leverage cap.
    gross = sum(abs(w) for w in weights.values())
    if gross > spec.max_gross_leverage and gross > 1e-12:
        scale = spec.max_gross_leverage / gross
        weights = {s: w * scale for s, w in weights.items()}

    # Enforce net exposure cap without flipping signs.
    net = sum(weights.values())
    if abs(net) > spec.max_net_exposure and abs(net) > 1e-12:
        excess = abs(net) - spec.max_net_exposure
        dom_sign = 1.0 if net > 0 else -1.0
        dom_sum = sum(abs(w) for w in weights.values() if w * dom_sign > 0)
        if dom_sum > 1e-12:
            shrink = max(0.0, (dom_sum - excess) / dom_sum)
            weights = {
                s: (w * shrink if w * dom_sign > 0 else w)
                for s, w in weights.items()
            }
    return weights


def run_shared_capital_portfolio(
    timestamps_ms: Sequence[int],
    panels: Mapping[str, AssetBarPanel],
    signals: Mapping[str, Sequence[float]],
    spec: SharedPortfolioSpec,
    *,
    funding_rates: Mapping[str, Sequence[tuple[int, float]]] | None = None,
    settlement_calendar: Mapping[str, Sequence[int]] | None = None,
    precision_registry: HistoricalPrecisionRegistry | None = None,
    number_of_trials: int | None = None,
    record_id: str | None = None,
    name: str | None = None,
    execution: SharedExecution | None = None,
) -> dict[str, Any]:
    """Run the shared-capital simulation. Omit execution for legacy compatibility.

    Strict mode uses signed target weights only at explicitly timed instructions,
    a full delay after close, prior-volume caps and per-event settlement marks.
    The historical path below retains its original approximations, including
    same-boundary order submission and contemporaneous participation volume.

    Legacy execution clock:
      - Signals observed at bar ``t`` close (``visible_ts_ms = ts[t] + bar_ms``).
      - Rebalance orders execute at bar ``t + 1`` open (``fill_ts_ms = ts[t + 1]``).
      - Legacy funding windows are half-open, using an interval price proxy.
    """
    ts = validate_bar_clock(timestamps_ms, spec.bar_hours)
    n = int(ts.size)
    if n < spec.vol_window + 3:
        raise ValueError(f"need at least {spec.vol_window + 3} bars, got {n}")
    bar_ms = int(round(spec.bar_hours * 3_600_000))
    syms = tuple(str(s).strip().upper() for s in spec.symbols)
    if execution is not None and (precision_registry is None or settlement_calendar is None
                                  or funding_rates is None or set(funding_rates) != set(syms)
                                  or set(signals) != set(syms) or tuple(spec.symbols) != syms):
        raise ValueError("BLOCKED_STRICT_ACCOUNT_INPUTS")

    for sym in syms:
        if sym not in panels or sym not in signals:
            raise ValueError(f"missing panel or signals for {sym}")
        if len(panels[sym].close) != n or len(signals[sym]) != n:
            raise ValueError(f"length mismatch for {sym}")

    # Historical precision audit (never backfills live exchangeInfo).
    precision_audit = None
    qty_steps: dict[str, float | None] = {s: None for s in syms}
    min_qtys: dict[str, float] = {s: 0.0 for s in syms}
    if precision_registry is not None:
        precision_audit = audit_universe_historical_precision(
            syms,
            window_start_ms=int(ts[0]),
            window_end_ms=int(ts[-1]) + (bar_ms if execution is not None else 0),
            registry=precision_registry,
        )
        if (spec.require_historical_precision or execution is not None) and precision_audit["blocked_count"] > 0:
            blocked_names = sorted(precision_audit["blocked_symbols"])
            raise ValueError(f"BLOCKED_MISSING_HISTORICAL_PRECISION:{','.join(blocked_names)}")
        for s in syms:
            rec = precision_audit["resolutions"][s].get("record")
            if rec is not None:
                qty_steps[s] = float(rec["qty_step"])
                min_qtys[s] = float(rec["min_qty"])
    elif spec.require_historical_precision:
        raise ValueError("BLOCKED_MISSING_HISTORICAL_PRECISION:NO_REGISTRY")

    # Funding calendar verification (never infer exchange schedule from rates).
    funding_supplied = funding_rates is not None
    funding_indices: dict[str, FundingIndex] = {
        s: FundingIndex(funding_rates.get(s, ()) if funding_rates is not None else ())
        for s in syms
    }
    calendar_digest = None
    if settlement_calendar is not None:
        if funding_rates is None or set(settlement_calendar) != set(syms):
            raise ValueError("CALENDAR_REQUIRES_ALL_SYMBOLS")
        matched = {}
        for s in syms:
            expected = FundingIndex([(int(t), 0.0) for t in settlement_calendar[s]])
            scheduled = expected.window(int(ts[0]), int(ts[-1]))
            actual = funding_indices[s].window(int(ts[0]), int(ts[-1]))
            if [t for t, _ in scheduled] != [t for t, _ in actual]:
                raise ValueError(f"CALENDAR_MISMATCH:{s}")
            matched[s] = actual
        calendar_digest = hashlib.sha256(canonical_json(matched).encode("utf-8")).hexdigest()

    periods_per_year = (365.0 * 24.0) / spec.bar_hours
    close_arrs = {s: np.asarray(panels[s].close, dtype=np.float64) for s in syms}
    open_arrs = {s: np.asarray(panels[s].open, dtype=np.float64) for s in syms}
    vol_arrs = {s: np.asarray(panels[s].volume, dtype=np.float64) for s in syms}
    sig_arrs = {s: np.asarray(signals[s], dtype=np.float64) for s in syms}
    log_rets = {s: np.diff(np.log(close_arrs[s]), prepend=np.log(close_arrs[s][0])) for s in syms}
    event_account = None
    if execution is not None:
        event_account = _EventAccount(
            execution, spec, ts, bar_ms, panels, sig_arrs, precision_audit,
            funding_indices, settlement_calendar,
        )

    # Shared-capital account state (1x cost and parallel 2x cost stress tracker).
    cash = float(spec.initial_equity)
    positions: dict[str, float] = {s: 0.0 for s in syms}
    avg_entry: dict[str, float] = {s: 0.0 for s in syms}
    peak_equity = float(spec.initial_equity)
    halted = False

    pending_targets: dict[str, float] | None = None
    pending_decision_ts: int | None = None
    pending_visible_ts: int | None = None

    periods: list[dict[str, Any]] = []
    fills: list[dict[str, Any]] = []
    funding_events: list[dict[str, Any]] = []
    partial_fill_count = 0
    total_fees = 0.0
    total_slippage = 0.0
    total_funding = 0.0
    total_turnover_notional = 0.0
    terminal_liquidation_cost = 0.0

    # Funding coverage diagnostics
    f_total_slots = 0
    f_observed_slots = 0
    f_zero_slots = 0
    f_missing_slots = 0
    f_not_due_slots = 0
    f_missing_symbols: set[str] = set()
    f_intervals: set[float] = set()

    def mark_equity(bar_idx: int, use_open: bool = False) -> float:
        px_map = open_arrs if use_open else close_arrs
        unreal = sum(
            positions[s] * (float(px_map[s][bar_idx]) - avg_entry[s])
            for s in syms
            if abs(positions[s]) > 1e-12
        )
        return cash + unreal

    prev_equity = float(spec.initial_equity)

    for i in range(spec.vol_window, n):
        if event_account is not None:
            periods.append(event_account.step(i))
            continue
        bar_ts = int(ts[i])
        prev_bar_ts = int(ts[i - 1])
        bar_fee = 0.0
        bar_slip = 0.0
        bar_funding = 0.0
        bar_turnover = 0.0

        # Step 1: Real funding settlement cashflows for positions held across (ts[i-1], ts[i]].
        for s in syms:
            pos_qty = positions[s]
            if abs(pos_qty) <= 1e-12:
                continue
            f_total_slots += 1
            if not funding_supplied:
                continue
            fs = summarize_funding_window(funding_indices[s], prev_bar_ts, bar_ts)
            if fs.status is FundingStatus.MISSING:
                if calendar_digest is not None:
                    f_not_due_slots += 1
                    continue
                f_missing_slots += 1
                f_missing_symbols.add(s)
            else:
                if fs.status is FundingStatus.ZERO_RATE:
                    f_zero_slots += 1
                else:
                    f_observed_slots += 1
                rate = float(fs.total_rate or 0.0)
                settle_px = float(open_arrs[s][i])
                # Long pays positive funding (-), short receives positive funding (+).
                cf = -pos_qty * settle_px * rate
                cash += cf
                bar_funding += cf
                total_funding += cf
                funding_events.append(
                    {
                        "symbol": s,
                        "interval_start_ms": prev_bar_ts,
                        "interval_end_ms": bar_ts,
                        "position_qty": pos_qty,
                        "mark_price": settle_px,
                        "funding_rate": rate,
                        "cashflow_usdt": cf,
                    }
                )
            if fs.inferred_interval_hours is not None:
                f_intervals.add(fs.inferred_interval_hours)

        # Step 2: Execute pending rebalance orders at bar i OPEN (strictly causal).
        if pending_targets is not None:
            eq_open = mark_equity(i, use_open=True)
            for s in syms:
                px_open = float(open_arrs[s][i])
                cur_qty = positions[s]
                cur_notional = cur_qty * px_open
                cur_w = cur_notional / eq_open if eq_open > 1e-9 else 0.0
                tgt_w = 0.0 if halted else float(pending_targets.get(s, 0.0))

                if abs(tgt_w - cur_w) < spec.rebalance_threshold and not (halted and abs(cur_qty) > 1e-12):
                    continue

                tgt_qty_raw = (tgt_w * eq_open) / px_open if eq_open > 0 else 0.0
                delta_qty_raw = tgt_qty_raw - cur_qty
                delta_qty = _quantize_down(delta_qty_raw, qty_steps[s])
                if abs(delta_qty) < min_qtys[s] or abs(delta_qty) <= 1e-12:
                    continue

                # Liquidity-capped partial fill simulation.
                partial = False
                requested_qty = delta_qty
                if spec.max_volume_participation is not None:
                    max_qty = float(vol_arrs[s][i]) * spec.max_volume_participation
                    if abs(delta_qty) > max_qty:
                        delta_qty = math.copysign(max_qty, delta_qty)
                        delta_qty = _quantize_down(delta_qty, qty_steps[s])
                        partial = True
                        if abs(delta_qty) < min_qtys[s] or abs(delta_qty) <= 1e-12:
                            continue
                        partial_fill_count += 1

                side = "buy" if delta_qty > 0 else "sell"
                slip_mult = 1.0 + (spec.slippage_bps / 1e4) if side == "buy" else 1.0 - (spec.slippage_bps / 1e4)
                fill_px = px_open * slip_mult
                notional = abs(delta_qty) * fill_px
                fee_amt = notional * (spec.fee_bps / 1e4)
                slip_amt = abs(fill_px - px_open) * abs(delta_qty)

                # Realize PnL when reducing or flipping position; update average entry price cleanly.
                new_qty = cur_qty + delta_qty
                realized_pnl = 0.0
                if cur_qty == 0.0 or (cur_qty * new_qty > 0 and abs(new_qty) > abs(cur_qty)):
                    # Opening or increasing position
                    new_notional = abs(cur_qty) * avg_entry[s] + abs(delta_qty) * fill_px
                    avg_entry[s] = new_notional / abs(new_qty)
                elif cur_qty * new_qty >= 0 and abs(new_qty) < abs(cur_qty):
                    # Reducing or closing position
                    closed_qty = abs(delta_qty)
                    realized_pnl = math.copysign(1.0, cur_qty) * (fill_px - avg_entry[s]) * closed_qty
                    if abs(new_qty) <= 1e-12:
                        new_qty = 0.0
                        avg_entry[s] = 0.0
                else:
                    # Flipping direction: close full cur_qty, then open remaining new_qty at fill_px
                    realized_pnl = math.copysign(1.0, cur_qty) * (fill_px - avg_entry[s]) * abs(cur_qty)
                    avg_entry[s] = fill_px

                positions[s] = new_qty
                cash += realized_pnl - fee_amt
                bar_fee += fee_amt
                bar_slip += slip_amt
                bar_turnover += notional
                total_fees += fee_amt
                total_slippage += slip_amt
                total_turnover_notional += notional
                fills.append(
                    {
                        "symbol": s,
                        "decision_ts_ms": pending_decision_ts,
                        "visible_ts_ms": pending_visible_ts,
                        "fill_ts_ms": bar_ts,
                        "fill_bar": i,
                        "side": side,
                        "requested_qty": requested_qty,
                        "filled_qty": delta_qty,
                        "partial_fill": partial,
                        "raw_open_price": px_open,
                        "fill_price": fill_px,
                        "notional_usdt": notional,
                        "fee_usdt": fee_amt,
                        "slippage_usdt": slip_amt,
                        "realized_pnl_usdt": realized_pnl,
                        "post_position_qty": new_qty,
                    }
                )
            pending_targets = None

        # Step 3: Mark-to-market at bar i CLOSE and check drawdown circuit-breaker.
        eq_close = mark_equity(i, use_open=False)
        if eq_close > peak_equity:
            peak_equity = eq_close
        dd_now = (peak_equity - eq_close) / peak_equity if peak_equity > 0 else 0.0
        if spec.max_drawdown_halt is not None and dd_now >= spec.max_drawdown_halt:
            halted = True

        period_ret = (eq_close / prev_equity - 1.0) if prev_equity > 1e-9 else 0.0
        extra_cost_ret = ((bar_fee + bar_slip) / prev_equity) if prev_equity > 1e-9 else 0.0
        period_ret_2x = period_ret - extra_cost_ret

        gross_exp = (
            sum(abs(positions[s]) * float(close_arrs[s][i]) for s in syms) / eq_close
            if eq_close > 1e-9
            else 0.0
        )
        net_exp = (
            sum(positions[s] * float(close_arrs[s][i]) for s in syms) / eq_close
            if eq_close > 1e-9
            else 0.0
        )
        periods.append(
            {
                "bar": i,
                "ts_ms": bar_ts,
                "equity": eq_close,
                "cash": cash,
                "net_return": period_ret,
                "net_return_2x_cost": period_ret_2x,
                "gross_exposure": gross_exp,
                "net_exposure": net_exp,
                "turnover_notional": bar_turnover,
                "fee_usdt": bar_fee,
                "slippage_usdt": bar_slip,
                "funding_usdt": bar_funding,
                "halted": halted,
            }
        )
        prev_equity = eq_close

        # Step 4: Evaluate causal signals at bar i CLOSE -> schedule targets for bar i+1 OPEN.
        if i < n - 1:
            raw_sigs = {s: float(sig_arrs[s][i]) for s in syms}
            vols = {
                s: float(np.std(log_rets[s][i - spec.vol_window + 1 : i + 1], ddof=1))
                for s in syms
            }
            pending_targets = (
                {s: 0.0 for s in syms}
                if halted
                else _compute_target_weights(raw_sigs, vols, spec, periods_per_year)
            )
            pending_decision_ts = bar_ts
            pending_visible_ts = bar_ts + bar_ms

    # Step 5: Explicit terminal liquidation at final bar close (if requested).
    terminal_fills: list[dict[str, Any]] = []
    if event_account is not None:
        fills, funding_events = event_account.fills, event_account.funding
        terminal_fills = [f for f in fills if f["reason"] == "terminal_liquidation"]
        total_fees = math.fsum(f["fee_usdt"] for f in fills)
        total_slippage = math.fsum(f["slippage_usdt"] for f in fills)
        total_turnover_notional = math.fsum(f["notional_usdt"] for f in fills)
        terminal_liquidation_cost = math.fsum(f["fee_usdt"] + f["slippage_usdt"] for f in terminal_fills)
        total_funding = math.fsum(f["cashflow_usdt"] for f in funding_events)
        partial_fill_count = event_account.partial
        calendar_digest = event_account.calendar_digest
        f_total_slots = len(funding_events)
        f_zero_slots = sum(f["funding_rate"] == 0 for f in funding_events)
        f_observed_slots = f_total_slots - f_zero_slots
        f_intervals = event_account.intervals
        halted = event_account.halted
    elif spec.liquidate_at_end:
        last_idx = n - 1
        last_ts = int(ts[last_idx])
        for s in syms:
            cur_qty = positions[s]
            if abs(cur_qty) <= 1e-12:
                continue
            px_close = float(close_arrs[s][last_idx])
            side = "sell" if cur_qty > 0 else "buy"
            slip_mult = 1.0 + (spec.slippage_bps / 1e4) if side == "buy" else 1.0 - (spec.slippage_bps / 1e4)
            fill_px = px_close * slip_mult
            notional = abs(cur_qty) * fill_px
            fee_amt = notional * (spec.fee_bps / 1e4)
            slip_amt = abs(fill_px - px_close) * abs(cur_qty)
            realized_pnl = math.copysign(1.0, cur_qty) * (fill_px - avg_entry[s]) * abs(cur_qty)
            cash += realized_pnl - fee_amt
            positions[s] = 0.0
            avg_entry[s] = 0.0
            total_fees += fee_amt
            total_slippage += slip_amt
            total_turnover_notional += notional
            terminal_liquidation_cost += fee_amt + slip_amt
            rec = {
                "symbol": s,
                "fill_ts_ms": last_ts,
                "fill_bar": last_idx,
                "side": side,
                "filled_qty": -cur_qty,
                "raw_close_price": px_close,
                "fill_price": fill_px,
                "notional_usdt": notional,
                "fee_usdt": fee_amt,
                "slippage_usdt": slip_amt,
                "realized_pnl_usdt": realized_pnl,
                "reason": "terminal_liquidation",
            }
            terminal_fills.append(rec)
            fills.append(rec)
        if periods and terminal_fills:
            prev_before_last = periods[-2]["equity"] if len(periods) >= 2 else spec.initial_equity
            periods[-1]["equity"] = cash
            periods[-1]["cash"] = cash
            periods[-1]["gross_exposure"] = 0.0
            periods[-1]["net_exposure"] = 0.0
            periods[-1]["net_return"] = (cash / prev_before_last - 1.0) if prev_before_last > 1e-9 else 0.0
            periods[-1]["net_return_2x_cost"] = periods[-1]["net_return"] - (
                terminal_liquidation_cost / prev_before_last if prev_before_last > 1e-9 else 0.0
            )

    if event_account is not None:
        ending_equity = periods[-1]["equity"]
    else:
        ending_equity = mark_equity(n - 1, use_open=False) if not spec.liquidate_at_end else cash
    nets = [float(p["net_return"]) for p in periods]
    nets_2x = [float(p["net_return_2x_cost"]) for p in periods]
    mdd = max_drawdown(nets) if nets else 0.0
    cagr_val = cagr(nets, periods_per_year=periods_per_year) if nets else None
    sharpe_val = sharpe(nets, periods_per_year=periods_per_year) if len(nets) >= 2 else None
    sortino_val = sortino(nets, periods_per_year=periods_per_year) if len(nets) >= 2 else None
    calmar_val = calmar(annualized_return=cagr_val, max_dd=mdd) if cagr_val is not None else None
    eq_2x = 1.0
    for r2 in nets_2x:
        eq_2x *= 1.0 + r2
    boot_1x = moving_block_bootstrap(nets, block_size=spec.block_size, n_boot=spec.n_boot, seed=spec.seed)
    boot_2x = moving_block_bootstrap(nets_2x, block_size=spec.block_size, n_boot=spec.n_boot, seed=spec.seed)

    if not funding_supplied:
        f_status = "NOT_MODELED"
        f_ratio: float | None = None
    elif f_total_slots == 0:
        f_status = str(FundingCoverageStatus.NO_POSITIONS)
        f_ratio = None
    elif f_missing_slots == 0:
        f_status = str(FundingCoverageStatus.COMPLETE)
        f_ratio = 1.0
    elif f_missing_slots == f_total_slots:
        f_status = str(FundingCoverageStatus.NO_FUNDING_DATA)
        f_ratio = 0.0
    else:
        f_status = str(FundingCoverageStatus.PARTIAL_MISSING)
        f_ratio = round((f_observed_slots + f_zero_slots) / f_total_slots, 6)

    funding_diag = {
        "status": f_status,
        "funding_modeled": funding_supplied,
        "total_weight_slots": f_total_slots,
        "observed_slots": f_observed_slots,
        "zero_rate_slots": f_zero_slots,
        "missing_slots": f_missing_slots,
        "not_due_slots": f_not_due_slots,
        "coverage_ratio": f_ratio,
        "observed_intervals_hours": sorted(f_intervals),
        "funding_interval_source": "explicit_schedule" if calendar_digest is not None else "inferred",
        "schedule_rates_sha256": calendar_digest,
        "missing_symbols_sample": sorted(f_missing_symbols)[:10],
        "total_funding_cashflow_usdt": total_funding,
        "settlement_event_count": len(funding_events),
    }

    metrics_sem = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="crypto_24x7_bars",
        periods_per_year=periods_per_year,
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="compounded_period_returns",
        notes=("synchronized multi-asset shared-capital account, next-bar-open causal execution"
               if event_account is None else "delayed IOC, 1x isolated, same fills at double trading cost"),
    )
    val_diag = single_run_validation_diagnostics(
        nets,
        number_of_trials=number_of_trials,
        purge_gap=None,
        post_test_embargo="NOT_APPLICABLE",
    )

    summary = {
        "initial_equity": spec.initial_equity,
        "ending_equity": ending_equity,
        "total_return": (ending_equity / spec.initial_equity) - 1.0,
        "total_return_2x_cost": eq_2x - 1.0,
        "cagr": cagr_val,
        "sharpe_annualized": sharpe_val,
        "sortino_annualized": sortino_val,
        "calmar": calmar_val,
        "max_drawdown": mdd,
        "periods": len(periods),
        "fills": len(fills),
        "partial_fills": partial_fill_count,
        "terminal_liquidation_fills": len(terminal_fills),
        "terminal_liquidation_cost_usdt": terminal_liquidation_cost,
        "total_fees_usdt": total_fees,
        "total_slippage_usdt": total_slippage,
        "total_funding_usdt": total_funding,
        "total_turnover_notional_usdt": total_turnover_notional,
        "max_gross_exposure_observed": max((p["gross_exposure"] for p in periods), default=0.0),
        "max_abs_net_exposure_observed": max((abs(p["net_exposure"]) for p in periods), default=0.0),
        "halted_by_drawdown": halted,
        "p_positive": boot_1x.p_positive,
        "p_positive_2x_cost": boot_2x.p_positive,
        "metrics_semantics": metrics_sem.to_dict(),
    }

    payload = {
        "record_id": record_id,
        "kind": KIND,
        "name": name or f"SharedPortfolio({len(syms)})",
        "engine": ENGINE,
        "spec": spec.to_dict(),
        "spec_sha256": spec.spec_sha256(),
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "execution_timing": {
            "decision_basis": "BAR_CLOSE",
            "fill_basis": "NEXT_BAR_OPEN",
            "same_bar_close_fill": False,
        },
        "pit_universe_disclosure": {
            "status": spec.pit_universe_status,
            "survivorship_bias_disclosed": True,
            "historical_precision_audit": precision_audit,
        },
        "start_ts_ms": int(ts[0]),
        "end_ts_ms": int(ts[-1]),
        "summary": summary,
        "funding_diagnostics": funding_diag,
        "validation_diagnostics": val_diag,
        "periods": periods,
        "fills": fills,
        "funding_events": funding_events,
    }
    if event_account is not None:
        reconcile = (
            periods[-1]["cash"] - spec.initial_equity - total_funding
            - math.fsum(f["realized_pnl_usdt"] for f in fills) + total_fees
        )
        if abs(reconcile) > max(1e-8, spec.initial_equity * 1e-11):
            raise ArithmeticError("SHARED_CASH_MISMATCH")
        # The shared primitive's historical p_positive field counts means <= 0.
        # Keep the compatibility path intact and name the tail explicitly here.
        summary.update({
            "reconciliation_usdt": reconcile,
            "margin_model": "RESTRICTED_ISOLATED_1X_FLAT_MMR",
            "p_positive": None, "p_positive_2x_cost": None,
            "bootstrap_nonpositive_share": boot_1x.p_positive,
            "bootstrap_nonpositive_share_2x_cost": boot_2x.p_positive,
        })
        payload["spec"]["event_contract"] = event_account.settings
        payload["spec_sha256"] = hashlib.sha256(canonical_json(payload["spec"]).encode()).hexdigest()
        payload["end_ts_ms"] = int(ts[-1]) + bar_ms
        payload["execution_timing"].update({
            "fill_basis": "DELAYED_OPEN_IOC", "funding_priority": "BEFORE_BOUNDARY_FILLS",
            "intrabar_priority": "LIQUIDATION_STOP_TARGET", "volume_proxy": "LAGGED_BASE_VOLUME",
            "target_basis": "SPARSE_SIGNED_EQUITY_WEIGHTS",
        })
        payload["orders"] = event_account.orders
        payload["artifact_sha256"] = hashlib.sha256(canonical_json(payload).encode()).hexdigest()
        return payload
    payload["artifact_sha256"] = hashlib.sha256(
        canonical_json({"spec_sha256": payload["spec_sha256"], "summary": summary}).encode("utf-8")
    ).hexdigest()
    return payload


__all__ = [
    "AssetBarPanel",
    "ENGINE",
    "KIND",
    "SharedPortfolioSpec",
    "run_shared_capital_portfolio",
]
