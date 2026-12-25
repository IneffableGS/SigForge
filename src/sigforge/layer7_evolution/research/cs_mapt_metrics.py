"""Unified, versioned performance-metrics calculator for CS-MAPT research runners & persisted runs.

Schema version: ``cs_mapt_metrics/2``

Fixes historical discrepancies discovered during the first real 334-day L2 backtests:
  1. Initial-equity anchor inclusion: ensures the first return step ``(t_0, initial_equity) -> (t_1, eq_1)``
     and peak-to-trough drawdown from ``initial_equity`` are never omitted.
  2. Complete metric suite: ``total_return``, ``annualized_return`` (CAGR, ``None`` if ``< 30d``),
     ``annualized_volatility``, ``sharpe``, ``sortino`` (RMS downside deviation relative to 0),
     ``max_drawdown``, and ``calmar`` (``None`` on zero drawdown or short windows).
  3. Honest edge-case & sampling disclosures: zero-variance / zero-trade periods return ``None``
     for Sharpe/Sortino instead of unstable values; explicitly emits ``equity_sampling_hours`` and
     ``drawdown_basis`` so low-frequency sampled drawdown is never confused with complete intrabar DD.
  4. Active vs halted-time separation: reports ``active_days``, ``halted_days``, ``active_ratio``,
     and ``zero_return_periods``, plus optional ``active_only_window`` and ``common_window`` views
     computed strictly read-only from persisted ``equity_curve`` arrays (zero extra backtest runs).
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

import numpy as np

METRICS_SCHEMA_VERSION = "cs_mapt_metrics/2"
HOUR_MS = 3_600_000
DAY_MS = 24 * HOUR_MS
MIN_CAGR_DAYS = 30.0
DEFAULT_COMMON_START_UTC = "2025-12-26"
DEFAULT_COMMON_END_UTC = "2026-09-26"


def _iso_day_to_ms(day_iso: str) -> int:
    return int(datetime.fromisoformat(day_iso[:10]).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _ms_to_iso(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _extract_ts_eq(
    equity_points: Sequence[Mapping[str, Any]],
    *,
    initial_equity: float | None = None,
    anchor_timestamp_ms: int | None = None,
) -> list[tuple[int, float]]:
    pairs: list[tuple[int, float]] = []
    for p in equity_points:
        ts_raw = p.get("timestamp_ms")
        eq_raw = p.get("equity")
        if ts_raw is None or eq_raw is None:
            continue
        ts_i = int(ts_raw)
        eq_f = float(eq_raw)
        if math.isfinite(eq_f):
            pairs.append((ts_i, eq_f))
    pairs.sort(key=lambda item: item[0])
    if (
        initial_equity is not None
        and anchor_timestamp_ms is not None
        and math.isfinite(float(initial_equity))
    ):
        if not pairs or pairs[0][0] > int(anchor_timestamp_ms):
            pairs.insert(0, (int(anchor_timestamp_ms), float(initial_equity)))
    return pairs


def compute_equity_metrics(
    equity_points: Sequence[Mapping[str, Any]],
    *,
    initial_equity: float | None = None,
    anchor_timestamp_ms: int | None = None,
    nominal_step_hours: float | None = None,
    drawdown_basis: str = "SAMPLED_EQUITY",
    n_trades: int | None = None,
) -> dict[str, Any]:
    """Compute anchored, edge-case-safe performance metrics from an equity curve."""
    pairs = _extract_ts_eq(
        equity_points,
        initial_equity=initial_equity,
        anchor_timestamp_ms=anchor_timestamp_ms,
    )
    if len(pairs) < 2:
        start_eq = pairs[0][1] if pairs else (float(initial_equity) if initial_equity is not None else None)
        return {
            "metrics_version": METRICS_SCHEMA_VERSION,
            "start_utc": _ms_to_iso(pairs[0][0]) if pairs else None,
            "end_utc": _ms_to_iso(pairs[-1][0]) if pairs else None,
            "n_points": len(pairs),
            "n_periods": 0,
            "elapsed_days": 0.0,
            "equity_sampling_hours": round(float(nominal_step_hours), 2) if nominal_step_hours else None,
            "drawdown_basis": drawdown_basis,
            "start_equity": round(start_eq, 2) if start_eq is not None else None,
            "final_equity": round(start_eq, 2) if start_eq is not None else None,
            "total_return": None,
            "annualized_return": None,
            "annualized_volatility": None,
            "sharpe": None,
            "sortino": None,
            "max_drawdown": None,
            "calmar": None,
            "zero_return_periods": 0,
            "active_days": 0.0,
            "halted_days": 0.0,
            "active_ratio": 0.0,
            "has_zero_variance": True,
        }

    ts = np.asarray([p[0] for p in pairs], dtype=np.int64)
    eq = np.asarray([p[1] for p in pairs], dtype=np.float64)
    rets = np.diff(eq) / np.maximum(eq[:-1], 1e-9)
    n_periods = len(rets)

    span_ms = int(ts[-1] - ts[0])
    elapsed_days = max(0.0, span_ms / float(DAY_MS))
    if span_ms > 0 and n_periods > 0:
        avg_step_h = max(0.25, (span_ms / float(n_periods)) / float(HOUR_MS))
    elif nominal_step_hours is not None and nominal_step_hours > 0:
        avg_step_h = float(nominal_step_hours)
    else:
        avg_step_h = 24.0
    ppy = 8760.0 / avg_step_h

    total_ret = float(eq[-1] / max(eq[0], 1e-9) - 1.0)
    years = elapsed_days / 365.0
    ann_ret: float | None = None
    if elapsed_days >= MIN_CAGR_DAYS:
        ann_ret = float((1.0 + total_ret) ** (1.0 / years) - 1.0) if total_ret > -0.99 else -1.0

    zero_mask = np.abs(rets) <= 1e-12
    zero_cnt = int(np.sum(zero_mask))
    nonzero_idx = np.flatnonzero(~zero_mask)

    no_trades = n_trades is not None and int(n_trades) == 0
    sd = float(np.std(rets, ddof=1)) if n_periods >= 2 else None
    has_zero_var = (sd is None) or (not math.isfinite(sd)) or (sd <= 1e-12) or no_trades
    ann_vol = 0.0 if (no_trades and sd is not None and sd <= 1e-12) else (float(sd * math.sqrt(ppy)) if sd is not None else None)
    mean_r = float(np.mean(rets)) if n_periods >= 1 else 0.0
    sharpe = float((mean_r / sd) * math.sqrt(ppy)) if (not has_zero_var and sd is not None) else None

    down_sq = np.minimum(0.0, rets) ** 2
    down_dev = math.sqrt(float(np.mean(down_sq))) if n_periods >= 1 else 0.0
    sortino = float((mean_r / down_dev) * math.sqrt(ppy)) if (not no_trades and down_dev > 1e-12) else None

    peaks = np.maximum.accumulate(eq)
    dds = (peaks - eq) / np.maximum(peaks, 1e-9)
    max_dd = float(np.max(dds)) if len(dds) else 0.0
    calmar = float(ann_ret / max_dd) if (ann_ret is not None and max_dd > 1e-9) else None

    # Active vs trailing/idle flat time (strictly from observed non-zero return timestamps)
    if len(nonzero_idx) > 0 and elapsed_days > 0:
        first_nz = int(nonzero_idx[0])
        last_nz = int(nonzero_idx[-1]) + 1
        active_span_ms = max(0, int(ts[last_nz] - ts[first_nz]))
        active_days = min(elapsed_days, active_span_ms / float(DAY_MS))
        halted_days = max(0.0, elapsed_days - active_days)
        active_ratio = min(1.0, active_days / elapsed_days)
    else:
        active_days = 0.0
        halted_days = elapsed_days
        active_ratio = 0.0

    # Serial dependence & effective sample size diagnostics (AR(1) + Newey-West Bartlett HAC)
    autocorr_lag1: float | None = None
    t_eff_ar1: float | None = None
    t_eff_nw: float | None = None
    se_sharpe_iid: float | None = None
    se_sharpe_hac: float | None = None
    if not has_zero_var and sd is not None and n_periods >= 6:
        centered = rets - mean_r
        denom = float(np.sum(centered * centered))
        if denom > 1e-18:
            max_lag = min(4, max(1, n_periods // 4))
            acfs = [float(np.sum(centered[:-lag] * centered[lag:]) / denom) for lag in range(1, max_lag + 1)]
            rho1 = acfs[0]
            autocorr_lag1 = round(rho1, 4)
            if abs(rho1) < 0.99:
                t_eff_ar1 = round(max(1.0, n_periods * (1.0 - rho1) / (1.0 + rho1)), 2)
            nw_fac = max(
                0.1,
                1.0 + 2.0 * sum((1.0 - lag / (max_lag + 1.0)) * acfs[lag - 1] for lag in range(1, max_lag + 1)),
            )
            t_eff_nw = round(max(1.0, n_periods / nw_fac), 2)
            sr_pp = mean_r / sd
            skew_v = float(np.mean((centered / sd) ** 3))
            kurt_v = float(np.mean((centered / sd) ** 4))
            var_sr_pp = max(1e-12, (1.0 - skew_v * sr_pp + ((kurt_v - 1.0) / 4.0) * (sr_pp ** 2)) / max(1, n_periods - 1))
            se_iid = math.sqrt(var_sr_pp) * math.sqrt(ppy)
            se_sharpe_iid = round(se_iid, 4)
            se_sharpe_hac = round(se_iid * math.sqrt(nw_fac), 4)

    return {
        "metrics_version": METRICS_SCHEMA_VERSION,
        "start_utc": _ms_to_iso(int(ts[0])),
        "end_utc": _ms_to_iso(int(ts[-1])),
        "n_points": len(pairs),
        "n_periods": n_periods,
        "elapsed_days": round(elapsed_days, 2),
        "equity_sampling_hours": round(avg_step_h, 2),
        "drawdown_basis": drawdown_basis,
        "start_equity": round(float(eq[0]), 2),
        "final_equity": round(float(eq[-1]), 2),
        "total_return": round(total_ret, 6),
        "annualized_return": round(ann_ret, 6) if ann_ret is not None else None,
        "annualized_volatility": round(ann_vol, 6) if ann_vol is not None else None,
        "sharpe": round(sharpe, 4) if sharpe is not None else None,
        "sortino": round(sortino, 4) if sortino is not None else None,
        "max_drawdown": round(max_dd, 6),
        "calmar": round(calmar, 4) if calmar is not None else None,
        "autocorr_lag1": autocorr_lag1,
        "t_eff_ar1": t_eff_ar1,
        "t_eff_nw": t_eff_nw,
        "se_sharpe_iid": se_sharpe_iid,
        "se_sharpe_hac": se_sharpe_hac,
        "zero_return_periods": zero_cnt,
        "active_days": round(active_days, 2),
        "halted_days": round(halted_days, 2),
        "active_ratio": round(active_ratio, 4),
        "has_zero_variance": bool(has_zero_var),
    }


def _infer_strategy_anchor_and_basis(result: Mapping[str, Any]) -> tuple[int | None, float, str, float | None]:
    """Infer initial-equity anchor timestamp & sampling basis for legacy persisted runs."""
    sid = str(result.get("strategy_id") or "")
    spec = result.get("spec") if isinstance(result.get("spec"), Mapping) else {}
    params = spec.get("params") if isinstance(spec.get("params"), Mapping) else {}
    init_eq = float(params.get("capital.initial_usdt") or 100000.0)
    start_utc = str(params.get("window.start_utc") or "2025-10-27")
    start_ms = _iso_day_to_ms(start_utc)

    curve = result.get("equity_curve") or []
    first_ts = int(curve[0]["timestamp_ms"]) if curve and curve[0].get("timestamp_ms") is not None else None
    already_anchored = bool(
        curve
        and isinstance(curve[0], Mapping)
        and (
            str(curve[0].get("dd_state") or "") == "ANCHOR"
            or (curve[0].get("equity") is not None and abs(float(curve[0]["equity"]) - init_eq) <= 1e-6)
        )
    )

    if sid == "CS-MAPT-CS":
        reb_h = int(params.get("cs.rebalance_hours", 168))
        if already_anchored:
            return None, init_eq, "WEEKLY_REBALANCE_SAMPLED", float(reb_h)
        warmup_h = max(
            int(params.get("cs.factors.f1_window_days", 60)) * 24,
            int(params.get("cs.factors.f5_beta_window_days", 30)) * 24,
            int(params.get("cs.factors.f6_rvol_window_days", 20)) * 24,
            48,
        )
        anchor = start_ms + warmup_h * HOUR_MS
        if first_ts is not None and anchor >= first_ts:
            anchor = first_ts - reb_h * HOUR_MS
        return anchor, init_eq, "WEEKLY_REBALANCE_SAMPLED", float(reb_h)

    if sid == "CS-MAPT-EVT":
        dl = result.get("dual_ledger") if isinstance(result.get("dual_ledger"), Mapping) else {}
        step_h = int(dl.get("fusion_clock_hours") or 24)
        if already_anchored:
            return None, init_eq, "DAILY_RECONCILIATION_SAMPLED", float(step_h)
        anchor = start_ms + 60 * 24 * HOUR_MS
        if first_ts is not None and anchor >= first_ts:
            anchor = first_ts - step_h * HOUR_MS
        return anchor, init_eq, "DAILY_RECONCILIATION_SAMPLED", float(step_h)

    # CS-MAPT-INTRA (30h warmup = 120 * 15m)
    anchor = start_ms + 30 * HOUR_MS
    if first_ts is not None and anchor > first_ts:
        anchor = first_ts
    return anchor, init_eq, "HOURLY_MTM_SAMPLED", 1.0


def recompute_persisted_run_metrics(
    result: Mapping[str, Any] | None,
    *,
    common_start_utc: str = DEFAULT_COMMON_START_UTC,
    common_end_utc: str = DEFAULT_COMMON_END_UTC,
) -> dict[str, Any] | None:
    """Compute read-only versioned ``cs_mapt_metrics/2`` diagnostics from a persisted run result.

    Never mutates ``result`` and never executes any strategy code or consumes research trials.
    """
    if not isinstance(result, Mapping):
        return None
    if str(result.get("mode") or "L2") != "L2" or result.get("status") != "DONE":
        return None
    curve = result.get("equity_curve")
    if not isinstance(curve, Sequence) or not curve:
        return None

    anchor_ms, init_eq, dd_basis, step_h = _infer_strategy_anchor_and_basis(result)
    summary = result.get("summary") if isinstance(result.get("summary"), Mapping) else {}
    n_trades_raw = summary.get("n_trades")
    n_trades = int(n_trades_raw) if isinstance(n_trades_raw, (int, float)) else None

    full_metrics = compute_equity_metrics(
        curve,
        initial_equity=init_eq,
        anchor_timestamp_ms=anchor_ms,
        nominal_step_hours=step_h,
        drawdown_basis=dd_basis,
        n_trades=n_trades,
    )

    # Common evaluation window [common_start_utc, common_end_utc)
    c_start_ms = _iso_day_to_ms(common_start_utc)
    c_end_ms = _iso_day_to_ms(common_end_utc)
    all_pairs = _extract_ts_eq(curve, initial_equity=init_eq, anchor_timestamp_ms=anchor_ms)
    in_win = [{"timestamp_ms": t, "equity": e} for t, e in all_pairs if c_start_ms <= t < c_end_ms]
    prior = [(t, e) for t, e in all_pairs if t <= c_start_ms]
    if prior and in_win and prior[-1][0] < int(in_win[0]["timestamp_ms"]):
        in_win.insert(0, {"timestamp_ms": prior[-1][0], "equity": prior[-1][1]})
    common_metrics = compute_equity_metrics(
        in_win,
        nominal_step_hours=step_h,
        drawdown_basis=dd_basis,
    )

    # Active-only window when substantial idle/halted trailing flat period exists (>= 1.0 day)
    active_only: dict[str, Any] | None = None
    if full_metrics["halted_days"] >= 1.0 and len(all_pairs) >= 2:
        eq_arr = np.asarray([e for _, e in all_pairs], dtype=np.float64)
        nz = np.flatnonzero(np.abs(np.diff(eq_arr) / np.maximum(eq_arr[:-1], 1e-9)) > 1e-12)
        if len(nz) >= 1:
            lo_i = int(nz[0])
            hi_i = int(nz[-1]) + 1
            act_pts = [{"timestamp_ms": t, "equity": e} for t, e in all_pairs[lo_i : hi_i + 1]]
            active_only = compute_equity_metrics(
                act_pts,
                nominal_step_hours=step_h,
                drawdown_basis=dd_basis,
            )

    # Detect legacy non-monetary by_factor attribution (cs_mapt_cs_runner <= 9002c049)
    attr = result.get("attribution") if isinstance(result.get("attribution"), Mapping) else {}
    by_factor = attr.get("by_factor") if isinstance(attr.get("by_factor"), Mapping) else {}
    by_symbol = attr.get("by_symbol") if isinstance(attr.get("by_symbol"), Mapping) else {}
    legacy_non_monetary_factor = False
    if by_factor and attr.get("by_factor_unit") != "USD_PROPORTIONAL_GROSS_PNL":
        sum_abs_f = sum(abs(float(v)) for v in by_factor.values() if isinstance(v, (int, float)))
        sum_abs_s = sum(abs(float(v)) for v in by_symbol.values() if isinstance(v, (int, float)))
        if sum_abs_s > 1e-6 and sum_abs_f > 1.5 * sum_abs_s:
            legacy_non_monetary_factor = True

    return {
        "metrics_version": METRICS_SCHEMA_VERSION,
        "recomputed_read_only": True,
        "full_window": full_metrics,
        "common_window": {
            "window_utc": [common_start_utc, common_end_utc],
            **common_metrics,
        },
        "active_only_window": active_only,
        "legacy_non_monetary_factor_attribution": legacy_non_monetary_factor,
    }
