"""Causal dual-leg pair portfolio backtest for Statistical Arbitrage research (Batch 5).

Exploratory research engine only (``ENGINE = "stat_arb_pairs/1"``,
``stat_kind = "EXPLORATORY"``, ``authorizes_orders = False``). Never connects to
``layer5_execution`` or alters Phase 2-5 closed contracts.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np

from sigforge.contracts.funding_semantics import (
    FundingIndex,
    FundingCoverageStatus,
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
from sigforge.layer7_evolution.research.cointegration import (
    adf_test,
    engle_granger_test,
    estimate_ols_hedge_ratio,
    estimate_ou_half_life,
    evaluate_rolling_stability,
    johansen_trace_test,
    kpss_test,
)
from sigforge.layer7_evolution.research.validation_diagnostics import (
    single_run_validation_diagnostics,
)

ENGINE = "stat_arb_pairs/1"
KIND = "stat_arb_pair"


@dataclass(frozen=True)
class PairBacktestSpec:
    """Immutable specification for a causal dual-leg spread backtest."""

    symbol_y: str
    symbol_x: str
    estimation_window: int = 60
    zscore_window: int = 20
    rebalance_every: int = 1
    entry_z: float = 2.0
    exit_z: float = 0.5
    stop_z: float | None = 4.0
    stop_cooldown_bars: int = 1
    require_reset_after_stop: bool = False
    hedge_weight_mode: str = "notional_normalized"
    max_holding_bars: int | None = None
    use_log_prices: bool = False
    cost_bps_per_side: float = 8.5
    bar_hours: float = 24.0
    block_size: int = 4
    n_boot: int = 500
    seed: int = 0

    def __post_init__(self) -> None:
        if not str(self.symbol_y).strip() or not str(self.symbol_x).strip():
            raise ValueError("symbol_y and symbol_x must be non-empty")
        if str(self.symbol_y).strip() == str(self.symbol_x).strip():
            raise ValueError("symbol_y and symbol_x must be distinct")
        if self.estimation_window < 20:
            raise ValueError("estimation_window must be >= 20")
        if self.zscore_window < 5:
            raise ValueError("zscore_window must be >= 5")
        if self.rebalance_every < 1:
            raise ValueError("rebalance_every must be >= 1")
        if self.entry_z <= 0.0:
            raise ValueError("entry_z must be > 0")
        if self.exit_z < 0.0 or self.exit_z >= self.entry_z:
            raise ValueError("exit_z must satisfy 0 <= exit_z < entry_z")
        if self.stop_z is not None and self.stop_z <= self.entry_z:
            raise ValueError("stop_z must be > entry_z when specified")
        if self.stop_cooldown_bars < 1:
            raise ValueError("stop_cooldown_bars must be >= 1 to forbid same-bar stop re-entry")
        if self.hedge_weight_mode not in ("notional_normalized", "price_beta_units"):
            raise ValueError("hedge_weight_mode must be 'notional_normalized' or 'price_beta_units'")
        if self.max_holding_bars is not None and self.max_holding_bars < 1:
            raise ValueError("max_holding_bars must be >= 1 when specified")
        if self.cost_bps_per_side < 0.0:
            raise ValueError("cost_bps_per_side must be >= 0")
        if self.bar_hours <= 0.0:
            raise ValueError("bar_hours must be > 0")
        if self.block_size < 1 or self.n_boot < 1:
            raise ValueError("block_size and n_boot must be >= 1")

    def to_dict(self) -> dict[str, Any]:
        return {
            "engine": ENGINE,
            "symbol_y": str(self.symbol_y).strip().upper(),
            "symbol_x": str(self.symbol_x).strip().upper(),
            "estimation_window": int(self.estimation_window),
            "zscore_window": int(self.zscore_window),
            "rebalance_every": int(self.rebalance_every),
            "entry_z": float(self.entry_z),
            "exit_z": float(self.exit_z),
            "stop_z": float(self.stop_z) if self.stop_z is not None else None,
            "stop_cooldown_bars": int(self.stop_cooldown_bars),
            "require_reset_after_stop": bool(self.require_reset_after_stop),
            "hedge_weight_mode": str(self.hedge_weight_mode),
            "max_holding_bars": int(self.max_holding_bars) if self.max_holding_bars is not None else None,
            "use_log_prices": bool(self.use_log_prices),
            "cost_bps_per_side": float(self.cost_bps_per_side),
            "bar_hours": float(self.bar_hours),
            "block_size": int(self.block_size),
            "n_boot": int(self.n_boot),
            "seed": int(self.seed),
        }

    def spec_sha256(self) -> str:
        return hashlib.sha256(canonical_json(self.to_dict()).encode("utf-8")).hexdigest()


def validate_bar_clock(timestamps_ms: Sequence[int], bar_hours: float) -> np.ndarray:
    """Annualized fixed-grid metrics require an integer-ms, gap-free clock."""
    raw = np.asarray(timestamps_ms)
    step = float(bar_hours) * 3_600_000
    if (raw.ndim != 1 or raw.dtype.kind not in "iu" or not step.is_integer()
            or step <= 0 or np.any(raw > np.iinfo(np.int64).max)):
        raise ValueError("INVALID_BAR_CLOCK")
    ts = raw.astype(np.int64, copy=False)
    if np.any(ts[1:] <= ts[:-1]):
        raise ValueError("INVALID_BAR_CLOCK: timestamps_ms must be strictly increasing")
    if np.any(np.diff(ts) != int(step)):
        raise ValueError("BAR_CLOCK_MISMATCH: missing bar or wrong bar_hours")
    return ts


def _validate_inputs(
    timestamps_ms: Sequence[int],
    prices_y: Sequence[float],
    prices_x: Sequence[float],
    spec: PairBacktestSpec,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ts = validate_bar_clock(timestamps_ms, spec.bar_hours)
    py = np.asarray(prices_y, dtype=np.float64)
    px = np.asarray(prices_x, dtype=np.float64)
    if ts.ndim != 1 or py.ndim != 1 or px.ndim != 1:
        raise ValueError("timestamps_ms, prices_y, prices_x must be 1D sequences")
    if not (ts.size == py.size == px.size):
        raise ValueError("timestamps_ms, prices_y, and prices_x must have equal length")
    min_bars = max(spec.estimation_window, spec.zscore_window) + 5
    if ts.size < min_bars:
        raise ValueError(f"need at least {min_bars} aligned bars, got {ts.size}")
    if not (np.all(np.isfinite(py)) and np.all(np.isfinite(px))):
        raise ValueError("prices_y and prices_x must be finite")
    if np.any(py <= 0.0) or np.any(px <= 0.0):
        raise ValueError("prices_y and prices_x must be strictly positive")
    return ts, py, px


def _funding_coverage_summary(
    *,
    total_slots: int,
    observed_slots: int,
    zero_slots: int,
    missing_slots: int,
    unknown_interval_slots: int,
    mixed_interval_slots: int,
    intervals_hours: set[float],
    missing_symbols: set[str],
    funding_supplied: bool,
) -> dict[str, Any]:
    if not funding_supplied:
        return {
            "status": "NOT_MODELED",
            "total_weight_slots": total_slots,
            "observed_slots": 0,
            "zero_rate_slots": 0,
            "missing_slots": total_slots,
            "unknown_interval_slots": 0,
            "mixed_interval_slots": 0,
            "observed_intervals_hours": [],
            "funding_interval_source": "inferred",
            "coverage_ratio": None,
            "has_silent_zero_fallback": False,
            "missing_symbols_sample": [],
            "diagnostic_only": True,
            "schema_mutation": False,
        }

    if total_slots == 0:
        status = FundingCoverageStatus.NO_POSITIONS
        ratio: float | None = None
    elif missing_slots == 0:
        status = FundingCoverageStatus.COMPLETE
        ratio = 1.0
    elif missing_slots == total_slots:
        status = FundingCoverageStatus.NO_FUNDING_DATA
        ratio = 0.0
    else:
        status = FundingCoverageStatus.PARTIAL_MISSING
        ratio = round((observed_slots + zero_slots) / total_slots, 6)

    return {
        "status": str(status),
        "total_weight_slots": total_slots,
        "observed_slots": observed_slots,
        "zero_rate_slots": zero_slots,
        "missing_slots": missing_slots,
        "unknown_interval_slots": unknown_interval_slots,
        "mixed_interval_slots": mixed_interval_slots,
        "observed_intervals_hours": sorted(intervals_hours),
        "funding_interval_source": "inferred",
        "coverage_ratio": ratio,
        "has_silent_zero_fallback": missing_slots > 0,
        "missing_symbols_sample": sorted(missing_symbols)[:10],
        "diagnostic_only": True,
        "schema_mutation": False,
    }


def _safe_pbo_like_cointegration(
    py: np.ndarray, px: np.ndarray, spec: PairBacktestSpec
) -> dict[str, Any]:
    eg = engle_granger_test(py, px, use_log_prices=spec.use_log_prices)
    adf = adf_test(eg.residuals, include_constant=True)
    kpss = kpss_test(eg.residuals)
    mat = np.column_stack([py, px])
    johansen = johansen_trace_test(mat, k_ar_diff=1, use_log_prices=spec.use_log_prices)
    ou = estimate_ou_half_life(eg.residuals)
    roll_win = max(30, min(spec.estimation_window, py.size // 2))
    roll_step = max(10, roll_win // 3)
    rolling = evaluate_rolling_stability(
        py,
        px,
        window=roll_win,
        step=roll_step,
        use_log_prices=spec.use_log_prices,
    )
    return {
        "engle_granger": eg.to_dict(),
        "residual_adf": adf.to_dict(),
        "residual_kpss": kpss.to_dict(),
        "johansen": johansen.to_dict(),
        "ou_process": ou.to_dict(),
        "rolling_stability": rolling.to_dict(),
    }


def run_pair_backtest(
    timestamps_ms: Sequence[int],
    prices_y: Sequence[float],
    prices_x: Sequence[float],
    spec: PairBacktestSpec | Mapping[str, Any],
    *,
    funding_y: Sequence[tuple[int, float]] | None = None,
    funding_x: Sequence[tuple[int, float]] | None = None,
    settlement_calendar: Mapping[str, Sequence[int]] | None = None,
    number_of_trials: int | None = None,
    record_id: str | None = None,
    name: str | None = None,
) -> dict[str, Any]:
    """Run a strictly causal dual-leg cointegration/OU spread pair backtest."""
    cfg = spec if isinstance(spec, PairBacktestSpec) else PairBacktestSpec(
        **{k: v for k, v in dict(spec).items() if k != "engine"}
    )
    ts, py, px = _validate_inputs(timestamps_ms, prices_y, prices_x, cfg)
    n = int(ts.size)
    series_y = np.log(py) if cfg.use_log_prices else py
    series_x = np.log(px) if cfg.use_log_prices else px
    funding_supplied = funding_y is not None or funding_x is not None
    fy_sorted = FundingIndex(funding_y if funding_y is not None else ())
    fx_sorted = FundingIndex(funding_x if funding_x is not None else ())

    # Only an independently supplied schedule can distinguish no payment due
    # from a missing observation. Never infer a venue schedule from its rates.
    calendar_digest = None
    not_due = 0
    if settlement_calendar is not None:
        if funding_y is None or funding_x is None or set(settlement_calendar) != {cfg.symbol_y, cfg.symbol_x}:
            raise ValueError("CALENDAR_REQUIRES_BOTH_LEGS")
        matched = {}
        for symbol, index in ((cfg.symbol_y, fy_sorted), (cfg.symbol_x, fx_sorted)):
            expected = FundingIndex([(t, 0.) for t in settlement_calendar[symbol]])
            scheduled = expected.window(int(ts[0]), int(ts[-1]))
            actual = index.window(int(ts[0]), int(ts[-1]))
            if [t for t, _ in scheduled] != [t for t, _ in actual]:
                raise ValueError(f"CALENDAR_MISMATCH:{symbol}")
            matched[symbol] = actual
        calendar_digest = hashlib.sha256(canonical_json(matched).encode()).hexdigest()

    warmup_end = max(cfg.estimation_window, cfg.zscore_window) - 1
    state = 0
    holding_bars = 0
    current_alpha = 0.0
    current_beta = 0.0
    prev_wy = 0.0
    prev_wx = 0.0
    cooldown_remaining = 0
    awaiting_stop_reset = False

    periods: list[dict[str, Any]] = []
    trades: list[dict[str, Any]] = []
    open_trade: dict[str, Any] | None = None

    total_slots = 0
    observed_slots = 0
    zero_slots = 0
    missing_slots = 0
    unknown_interval_slots = 0
    mixed_interval_slots = 0
    intervals_hours: set[float] = set()
    missing_symbols: set[str] = set()

    for t in range(warmup_end, n - 1):
        if (t == warmup_end) or ((t - (cfg.estimation_window - 1)) % cfg.rebalance_every == 0):
            win_start = t - cfg.estimation_window + 1
            ols = estimate_ols_hedge_ratio(
                py[win_start : t + 1],
                px[win_start : t + 1],
                use_log_prices=cfg.use_log_prices,
                include_intercept=True,
            )
            current_alpha = ols.alpha
            current_beta = ols.beta

        z_win = series_y[t - cfg.zscore_window + 1 : t + 1] - current_alpha - current_beta * series_x[
            t - cfg.zscore_window + 1 : t + 1
        ]
        z_mean = float(np.mean(z_win))
        z_std = float(np.std(z_win, ddof=1))
        z_val: float | None = (float(z_win[-1]) - z_mean) / z_std if z_std > 1e-12 else None

        if awaiting_stop_reset and z_val is not None and abs(z_val) < cfg.entry_z:
            awaiting_stop_reset = False

        exited_this_bar = False
        entered_this_bar = False
        exit_reason: str | None = None
        if state != 0:
            holding_bars += 1
            if cfg.max_holding_bars is not None and holding_bars >= cfg.max_holding_bars:
                exit_reason = "max_holding_bars"
            elif z_val is not None:
                if cfg.stop_z is not None and abs(z_val) >= cfg.stop_z:
                    exit_reason = "stop_z"
                elif state == 1 and z_val >= -cfg.exit_z:
                    exit_reason = "mean_revert"
                elif state == -1 and z_val <= cfg.exit_z:
                    exit_reason = "mean_revert"

        if exit_reason is not None and open_trade is not None:
            close_turnover = abs(prev_wy) + abs(prev_wx)
            close_cost = close_turnover * cfg.cost_bps_per_side / 1e4
            open_trade["exit_ts_ms"] = int(ts[t])
            open_trade["exit_signal_ts_ms"] = int(ts[t])
            open_trade["exit_fill_ts_ms"] = int(ts[t])
            open_trade["exit_bar"] = t
            open_trade["exit_z"] = z_val
            open_trade["exit_reason"] = exit_reason
            open_trade["holding_bars"] = holding_bars
            open_trade["close_turnover"] = close_turnover
            open_trade["close_cost"] = close_cost
            open_trade["cum_net_return"] = (1.0 + open_trade["cum_net_return"]) * (1.0 - close_cost) - 1.0
            trades.append(open_trade)
            open_trade = None
            state = 0
            holding_bars = 0
            exited_this_bar = True
            if exit_reason == "stop_z":
                # R04 contract: stop_z always flattens and forbids same-bar re-entry.
                cooldown_remaining = max(1, cfg.stop_cooldown_bars)
                if cfg.require_reset_after_stop:
                    awaiting_stop_reset = True

        # Entry timing & band contract (R04):
        # 1. Never re-enter on the same bar as any exit.
        # 2. Respect post-stop cooldown and optional z-score reset.
        # 3. Never enter when |z| >= stop_z (outside valid entry band).
        can_enter = (
            state == 0
            and not exited_this_bar
            and cooldown_remaining == 0
            and not awaiting_stop_reset
            and z_val is not None
            and (cfg.stop_z is None or abs(z_val) < cfg.stop_z)
        )
        if can_enter:
            if z_val <= -cfg.entry_z:
                state = 1
                holding_bars = 0
                entered_this_bar = True
                open_trade = {
                    "direction": 1,
                    "entry_ts_ms": int(ts[t]),
                    "entry_signal_ts_ms": int(ts[t]),
                    "entry_fill_ts_ms": int(ts[t]),
                    "entry_bar": t,
                    "entry_z": z_val,
                    "beta": current_beta,
                    "hedge_weight_mode": cfg.hedge_weight_mode,
                    "cum_net_return": 0.0,
                }
            elif z_val >= cfg.entry_z:
                state = -1
                holding_bars = 0
                entered_this_bar = True
                open_trade = {
                    "direction": -1,
                    "entry_ts_ms": int(ts[t]),
                    "entry_signal_ts_ms": int(ts[t]),
                    "entry_fill_ts_ms": int(ts[t]),
                    "entry_bar": t,
                    "entry_z": z_val,
                    "beta": current_beta,
                    "hedge_weight_mode": cfg.hedge_weight_mode,
                    "cum_net_return": 0.0,
                }

        if state == 0:
            wy, wx = 0.0, 0.0
        elif cfg.hedge_weight_mode == "price_beta_units":
            # Convert price-level beta (units of X per 1 unit of Y) into gross-1 notional weights:
            # notional_y = py[t], notional_x = |beta| * px[t].
            notional_y = float(py[t])
            notional_x = abs(current_beta) * float(px[t])
            denom_n = notional_y + notional_x
            if denom_n <= 1e-12:
                wy, wx = 0.0, 0.0
            else:
                wy = float(state * notional_y / denom_n)
                wx = float(-state * np.sign(current_beta) * notional_x / denom_n) if current_beta != 0.0 else 0.0
        else:
            denom = 1.0 + abs(current_beta)
            wy = float(state / denom)
            wx = float(-state * current_beta / denom)

        ry = float(py[t + 1] / py[t] - 1.0)
        rx = float(px[t + 1] / px[t] - 1.0)
        gross = wy * ry + wx * rx
        if exited_this_bar and entered_this_bar:
            # Defensive accounting invariant: a close + open can never net away round-trip turnover.
            close_to = abs(prev_wy) + abs(prev_wx)
            open_to = abs(wy) + abs(wx)
            turnover = close_to + open_to
        elif exited_this_bar:
            close_to = abs(prev_wy) + abs(prev_wx)
            open_to = 0.0
            turnover = close_to
        elif entered_this_bar:
            close_to = 0.0
            open_to = abs(wy) + abs(wx)
            turnover = open_to
        else:
            close_to = 0.0
            open_to = 0.0
            turnover = abs(wy - prev_wy) + abs(wx - prev_wx)
        cost = turnover * cfg.cost_bps_per_side / 1e4

        if entered_this_bar and open_trade is not None:
            open_trade["open_turnover"] = open_to
            open_trade["open_cost"] = cost

        fund = 0.0
        if (abs(wy) > 0.0 or abs(wx) > 0.0):
            lo_ms, hi_ms = int(ts[t]), int(ts[t + 1])
            for sym, wt, settle in (
                (cfg.symbol_y, wy, fy_sorted),
                (cfg.symbol_x, wx, fx_sorted),
            ):
                if abs(wt) <= 0.0:
                    continue
                total_slots += 1
                if not funding_supplied:
                    continue
                fs = summarize_funding_window(settle, lo_ms, hi_ms)
                if fs.status is FundingStatus.MISSING:
                    if calendar_digest is not None:
                        not_due += 1
                        continue
                    missing_slots += 1
                    missing_symbols.add(sym)
                elif fs.status is FundingStatus.ZERO_RATE:
                    zero_slots += 1
                    fund -= wt * (fs.total_rate or 0.0)
                else:
                    observed_slots += 1
                    fund -= wt * (fs.total_rate or 0.0)
                if fs.interval_status is FundingStatus.UNKNOWN_INTERVAL:
                    unknown_interval_slots += 1
                elif fs.interval_status is FundingStatus.MIXED_INTERVAL:
                    mixed_interval_slots += 1
                if fs.inferred_interval_hours is not None:
                    intervals_hours.add(fs.inferred_interval_hours)

        net = gross + fund - cost
        net_2x = gross + fund - 2.0 * cost
        if open_trade is not None:
            open_trade["cum_net_return"] = (1.0 + open_trade["cum_net_return"]) * (1.0 + net) - 1.0

        periods.append(
            {
                "ts_ms": int(ts[t]),
                "next_ts_ms": int(ts[t + 1]),
                "signal_ts_ms": int(ts[t]),
                "fill_ts_ms": int(ts[t]),
                "state": state,
                "exited_this_bar": exited_this_bar,
                "entered_this_bar": entered_this_bar,
                "exit_reason": exit_reason,
                "cooldown_remaining": cooldown_remaining,
                "zscore": z_val,
                "alpha": current_alpha,
                "beta": current_beta,
                "w_y": wy,
                "w_x": wx,
                "gross_exposure": abs(wy) + abs(wx),
                "gross": gross,
                "funding": fund,
                "cost": cost,
                "close_turnover": close_to,
                "open_turnover": open_to,
                "turnover": turnover,
                "net": net,
                "net_2x_cost": net_2x,
            }
        )
        prev_wy, prev_wx = wy, wx
        if cooldown_remaining > 0:
            cooldown_remaining -= 1

    if open_trade is not None:
        open_trade["exit_ts_ms"] = int(ts[-1])
        open_trade["exit_bar"] = n - 1
        open_trade["exit_z"] = None
        open_trade["exit_reason"] = "OPEN_AT_SAMPLE_END"
        open_trade["holding_bars"] = holding_bars + 1
        trades.append(open_trade)

    nets = [float(p["net"]) for p in periods]
    nets_2x = [float(p["net_2x_cost"]) for p in periods]
    ppy = (365.0 * 24.0) / cfg.bar_hours
    mdd = max_drawdown(nets) if nets else 0.0
    cagr_val = cagr(nets, periods_per_year=ppy) if nets else None
    sharpe_val = sharpe(nets, periods_per_year=ppy) if len(nets) >= 2 else None
    sortino_val = sortino(nets, periods_per_year=ppy) if len(nets) >= 2 else None
    calmar_val = calmar(annualized_return=cagr_val, max_dd=mdd) if cagr_val is not None else None
    eq_1x = 1.0
    eq_2x = 1.0
    for r1, r2 in zip(nets, nets_2x, strict=True):
        eq_1x *= 1.0 + r1
        eq_2x *= 1.0 + r2

    boot_1x = moving_block_bootstrap(nets, block_size=cfg.block_size, n_boot=cfg.n_boot, seed=cfg.seed)
    boot_2x = moving_block_bootstrap(nets_2x, block_size=cfg.block_size, n_boot=cfg.n_boot, seed=cfg.seed)
    metrics_sem = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="crypto_24x7_bars",
        periods_per_year=ppy,
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="compounded_period_returns",
        notes="causal rolling OLS hedge ratio dual-leg pair spread simulation",
    )

    spec_dict = cfg.to_dict()
    spec_dict["funding_modeled"] = funding_supplied
    summary = {
        "periods": len(periods),
        "active_bars": sum(1 for p in periods if p["state"] != 0),
        "trades": len(trades),
        "total_return": eq_1x - 1.0,
        "total_return_2x_cost": eq_2x - 1.0,
        "cagr": cagr_val,
        "sharpe_annualized": sharpe_val,
        "sortino_annualized": sortino_val,
        "calmar": calmar_val,
        "max_drawdown": mdd,
        "mean_period_return": float(np.mean(nets)) if nets else None,
        "period_std": float(np.std(nets, ddof=1)) if len(nets) >= 2 else None,
        "mean_turnover": float(np.mean([p["turnover"] for p in periods])) if periods else None,
        "total_cost": sum(float(p["cost"]) for p in periods),
        "total_funding": sum(float(p["funding"]) for p in periods),
        "p_positive": boot_1x.p_positive,
        "p_positive_2x_cost": boot_2x.p_positive,
        "metrics_semantics": metrics_sem.to_dict(),
    }

    funding_diag = _funding_coverage_summary(
        total_slots=total_slots,
        observed_slots=observed_slots,
        zero_slots=zero_slots,
        missing_slots=missing_slots,
        unknown_interval_slots=unknown_interval_slots,
        mixed_interval_slots=mixed_interval_slots,
        intervals_hours=intervals_hours,
        missing_symbols=missing_symbols,
        funding_supplied=funding_supplied,
    )
    if calendar_digest is not None:
        funding_diag.update(funding_interval_source="explicit_schedule", not_due_slots=not_due,
                            schedule_rates_sha256=calendar_digest)
    val_diag = single_run_validation_diagnostics(
        nets,
        number_of_trials=number_of_trials,
        purge_gap=None,
        post_test_embargo="NOT_APPLICABLE",
    )
    coint_diag = _safe_pbo_like_cointegration(py, px, cfg)

    return {
        "record_id": record_id,
        "kind": KIND,
        "name": name or f"{cfg.symbol_y}/{cfg.symbol_x}",
        "spec": spec_dict,
        "spec_sha256": cfg.spec_sha256(),
        "stat_kind": "EXPLORATORY",
        "authorizes_orders": False,
        "start_ts_ms": int(ts[0]),
        "end_ts_ms": int(ts[-1]),
        "summary": summary,
        "cointegration_diagnostics": coint_diag,
        "funding_diagnostics": funding_diag,
        "validation_diagnostics": val_diag,
        "periods": periods,
        "trades": trades,
    }


__all__ = [
    "ENGINE",
    "KIND",
    "PairBacktestSpec",
    "run_pair_backtest",
]
