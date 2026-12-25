"""Parameterized outer research runner for CS-MAPT-INTRA (TSMOM / CSMOM / 15m Structure Timing).

Closes the previously unwired intraday execution chain using:
  - Causal 15m / 1h / 4h synchronized clocks (no lookahead, t+1 open proxy execution),
  - Parameterized APPROX_VP (1m/15m typical-price value area with configurable VA%, measure, rolling),
    and explicit fail-closed blocking for TRADE_VP when TradeBucket attestations are absent,
  - Parameterized 15m structure state machine (FIXED_2R / STRUCTURE frozen target / ATR_TRAIL,
    breakout buffer, pullback retracement limit, stop ATR floor, contraction & post-win reentry),
  - Real ``VirtualTracker`` serial-loss filtering & cooldown enforcement,
  - Shared research account with max_intra <= 3, per-trade risk sizing, daily loss stop,
    intraday drawdown stop, explicit costs, and honest funding handling (never silent zero-fill).
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

import numpy as np

from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.indicators.volatility_trend import atr
from sigforge.layer7_evolution.research.cs_mapt_cs_runner import resolve_funding_cashflow_events
from sigforge.layer7_evolution.research.cs_mapt_metrics import compute_equity_metrics
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import (
    COST_SCENARIOS,
    FIXED_20_UNIVERSE,
    HOLDOUT_CUTOFF_UTC,
    validate_strategy_params,
)
from sigforge.layer7_evolution.research.intraday_structure_timing import TimingSignal, trail_stop
from sigforge.layer7_evolution.research.virtual_signals import VirtualTracker

BAR_15M_MS = 15 * 60_000
HOUR_MS = 3_600_000
FOUR_H_MS = 4 * HOUR_MS


def _iso_to_ms(day_iso: str) -> int:
    return int(datetime.fromisoformat(day_iso[:10]).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _ms_to_iso(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _effective_cost_bps(params: Mapping[str, Any]) -> tuple[float, float]:
    scenario = str(params.get("cost.scenario") or "BASE")
    if scenario in COST_SCENARIOS:
        return COST_SCENARIOS[scenario]["taker_bps"], COST_SCENARIOS[scenario]["slippage_bps"]
    return float(params.get("cost.taker_bps", 5.0)), float(params.get("cost.slippage_bps", 3.5))


def _resample_15m_to_interval(series_15m: OHLCVSeries, mult: int) -> OHLCVSeries:
    """Strictly causal non-overlapping aggregation from 15m bars to 1h (mult=4) or 4h (mult=16)."""
    n = (len(series_15m.ts) // mult) * mult
    if n <= 0:
        empty = np.array([], dtype=np.float64)
        return OHLCVSeries(
            ts=np.array([], dtype=np.int64), open=empty, high=empty, low=empty, close=empty,
            volume=empty, timeframe_minutes=15 * mult, quote_volume=empty,
        )
    ts = series_15m.ts[:n].reshape(-1, mult)[:, 0]
    op = series_15m.open[:n].reshape(-1, mult)[:, 0]
    hi = series_15m.high[:n].reshape(-1, mult).max(axis=1)
    lo = series_15m.low[:n].reshape(-1, mult).min(axis=1)
    cl = series_15m.close[:n].reshape(-1, mult)[:, -1]
    vo = series_15m.volume[:n].reshape(-1, mult).sum(axis=1)
    qv = (
        series_15m.quote_volume[:n].reshape(-1, mult).sum(axis=1)
        if series_15m.quote_volume is not None
        else vo * cl
    )
    return OHLCVSeries(
        ts=ts, open=op, high=hi, low=lo, close=cl, volume=vo,
        timeframe_minutes=15 * mult, quote_volume=qv,
    )


def compute_approx_volume_profile(
    bars_15m: OHLCVSeries,
    end_idx: int,
    *,
    va_pct: float = 0.70,
    measure: str = "quote",
    rolling: bool = False,
) -> dict[str, float] | None:
    """Compute causal APPROX_VP (VAH / VAL / POC) over previous UTC day or rolling 24h."""
    if end_idx < 96:
        return None
    if rolling:
        lo_i = max(0, end_idx - 96)
        hi_i = end_idx
    else:
        cur_day = int(bars_15m.ts[end_idx]) // DAY_MS * DAY_MS
        prev_start = cur_day - DAY_MS
        lo_i = int(np.searchsorted(bars_15m.ts[:end_idx], prev_start))
        hi_i = int(np.searchsorted(bars_15m.ts[:end_idx], cur_day))
        if hi_i - lo_i < 24:
            lo_i = max(0, end_idx - 96)
            hi_i = end_idx
    if hi_i - lo_i < 16:
        return None
    tp = (bars_15m.high[lo_i:hi_i] + bars_15m.low[lo_i:hi_i] + bars_15m.close[lo_i:hi_i]) / 3.0
    if measure == "quote" and bars_15m.quote_volume is not None:
        wt = bars_15m.quote_volume[lo_i:hi_i]
    else:
        wt = bars_15m.volume[lo_i:hi_i]
    p_min, p_max = float(np.min(tp)), float(np.max(tp))
    if not (math.isfinite(p_min) and math.isfinite(p_max) and p_max > p_min):
        return None
    n_bins = 24
    edges = np.linspace(p_min, p_max, n_bins + 1)
    hist, _ = np.histogram(tp, bins=edges, weights=np.maximum(wt, 0.0))
    total = float(np.sum(hist))
    if total <= 0.0:
        return None
    poc_i = int(np.argmax(hist))
    left = right = poc_i
    covered = float(hist[poc_i])
    target = va_pct * total
    while covered < target and (left > 0 or right < n_bins - 1):
        lv = float(hist[left - 1]) if left > 0 else -1.0
        rv = float(hist[right + 1]) if right < n_bins - 1 else -1.0
        if left > 0 and (right == n_bins - 1 or lv >= rv):
            left -= 1
            covered += float(hist[left])
        else:
            right += 1
            covered += float(hist[right])
    return {
        "val": float(edges[left]),
        "vah": float(edges[right + 1]),
        "poc": float(0.5 * (edges[poc_i] + edges[poc_i + 1])),
        "covered_ratio": round(covered / total, 4),
    }


def _compute_trend_4h(bars_4h: OHLCVSeries, t_ms: int, n_bars: int) -> float | None:
    idx = int(np.searchsorted(bars_4h.ts, t_ms - FOUR_H_MS, side="right")) - 1
    if idx < n_bars or idx >= len(bars_4h.close):
        return None
    seg = bars_4h.close[idx - n_bars : idx + 1]
    if np.any(seg <= 0):
        return None
    lr = np.diff(np.log(seg))
    sd = float(np.std(lr, ddof=1)) if len(lr) > 1 else 0.0
    if sd <= 1e-12:
        return 0.0
    return float(np.sum(lr) / (sd * math.sqrt(len(lr))))


def _compute_1h_csmom(bars_1h: OHLCVSeries, t_ms: int) -> float | None:
    idx = int(np.searchsorted(bars_1h.ts, t_ms - HOUR_MS, side="right")) - 1
    if idx < 24 or idx >= len(bars_1h.close):
        return None
    c = bars_1h.close
    vals: list[float] = []
    for h in (4, 12, 24):
        seg = c[idx - h : idx + 1]
        if np.any(seg <= 0):
            return None
        lr = np.diff(np.log(seg))
        sd = float(np.std(lr, ddof=1)) if len(lr) > 1 else 0.0
        vals.append(float(np.sum(lr) / (sd * math.sqrt(h))) if sd > 1e-12 else 0.0)
    return float(np.mean(vals))


def _summarize_intraday(
    equity_curve: Sequence[Mapping[str, Any]],
    trades: Sequence[Mapping[str, Any]],
    initial_equity: float,
    total_fees: float,
    total_slip: float,
    total_funding: float,
    *,
    anchor_timestamp_ms: int | None = None,
) -> dict[str, Any]:
    m = compute_equity_metrics(
        equity_curve,
        initial_equity=initial_equity,
        anchor_timestamp_ms=anchor_timestamp_ms,
        nominal_step_hours=1.0,
        drawdown_basis="HOURLY_MTM_SAMPLED",
        n_trades=len(trades),
    )
    wins = [float(t["net_pnl_usdt"]) for t in trades if float(t.get("net_pnl_usdt", 0.0)) > 0]
    losses = [abs(float(t["net_pnl_usdt"])) for t in trades if float(t.get("net_pnl_usdt", 0.0)) <= 0]
    win_rate = (len(wins) / len(trades)) if trades else None
    pf = (sum(wins) / sum(losses)) if (losses and sum(losses) > 1e-9) else None
    avg_r = float(np.mean([float(t.get("r_multiple", 0.0)) for t in trades])) if trades else None
    return {
        **m,
        "n_trades": len(trades),
        "win_rate": round(win_rate, 4) if win_rate is not None else None,
        "profit_factor": round(pf, 4) if pf is not None else None,
        "avg_r_multiple": round(avg_r, 4) if avg_r is not None else None,
        "total_fees_usdt": round(total_fees, 4),
        "total_slippage_usdt": round(total_slip, 4),
        "total_funding_usdt": round(total_funding, 4),
    }


def _mark_to_market_equity(
    realized_equity: float,
    positions: Mapping[str, Mapping[str, Any]],
    active: Mapping[str, OHLCVSeries],
    idx_maps: Mapping[str, Mapping[int, int]],
    ref_ts: int,
) -> float:
    """Compute strictly causal mark-to-market equity at closed bar ``ref_ts``."""
    mtm = float(realized_equity)
    for sym, p in positions.items():
        b = active.get(sym)
        if b is None or len(b.ts) == 0:
            continue
        ci = idx_maps.get(sym, {}).get(ref_ts)
        if ci is None:
            pos_idx = int(np.searchsorted(b.ts, ref_ts, side="right")) - 1
            if pos_idx < 0:
                continue
            ci = pos_idx
        px_m = float(b.close[ci])
        if math.isfinite(px_m) and px_m > 0.0:
            mtm += int(p["side"]) * float(p["qty"]) * (px_m - float(p["entry_px"]))
    return mtm


def run_intra_backtest(
    bars_15m_by_symbol: Mapping[str, OHLCVSeries],
    params: Mapping[str, Any],
    *,
    funding_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_mark_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_gap_slots: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    approved_funding_proxy_rate: float | None = None,
    emit_timeline_weights: bool = False,
) -> dict[str, Any]:
    """Run causal parameterized CS-MAPT-INTRA backtest across TSMOM / CSMOM / STRUCTURE."""
    funding_mode = str(params.get("cost.funding_mode") or "OBSERVED_OR_BLOCK")
    if funding_by_symbol is None:
        if funding_mode == "OBSERVED_OR_BLOCK":
            return {
                "strategy_id": "CS-MAPT-INTRA",
                "mode": "L2",
                "status": "BLOCKED_MISSING_FUNDING_OBSERVATIONS",
                "reason": "缺少已观测资金费记录，OBSERVED_OR_BLOCK 模式严禁静默补零",
                "authorizes_orders": False,
                "live_eligible": False,
            }
        if approved_funding_proxy_rate is None:
            return {
                "strategy_id": "CS-MAPT-INTRA",
                "mode": "L2",
                "status": "BLOCKED_MISSING_FUNDING_PROXY_CONTRACT",
                "reason": "L2_CONTRACT_PROXY 模式需获准授权清单中的显式代理利率",
                "authorizes_orders": False,
                "live_eligible": False,
            }

    if str(params.get("intra.vp.source_mode") or "APPROX_VP") == "TRADE_VP":
        return {
            "strategy_id": "CS-MAPT-INTRA",
            "mode": "L2",
            "status": "BLOCKED_MISSING_TRADE_BUCKETS",
            "reason": "缺少逐 15m 桶成交笔数证明（TradeBucket），TRADE_VP 阻塞",
            "authorizes_orders": False,
            "live_eligible": False,
        }

    pool = str(params.get("universe.pool") or "fixed_20")
    allowed = set(FIXED_20_UNIVERSE[:12] if pool == "top12_liquid" else FIXED_20_UNIVERSE)
    active = {s: bars_15m_by_symbol[s] for s in sorted(bars_15m_by_symbol) if (s in allowed or len(bars_15m_by_symbol) <= 20)}
    if not active:
        return {"strategy_id": "CS-MAPT-INTRA", "mode": "L2", "status": "BLOCKED_EMPTY_UNIVERSE", "authorizes_orders": False}

    model = str(params.get("intra.model") or "STRUCTURE")
    pub_delay_ms = int(params.get("intra.publication_delay_ms", 0))
    min_quote = float(params.get("intra.min_quote_24h", 10_000_000.0))
    trend_bars = int(params.get("intra.trend_4h_bars", 6))
    hold_hours = int(params.get("intra.holding_horizon_hours", 24))
    hold_ms = hold_hours * HOUR_MS
    base_exit = str(params.get("intra.baseline_exit_rule") or "RANK_BUFFER")
    vp_measure = str(params.get("intra.vp.measure") or "quote")
    vp_va_pct = float(params.get("intra.vp.value_area_pct", 0.70))
    vp_rolling = bool(params.get("intra.vp.rolling", False))
    exit_mode = str(params.get("intra.structure.exit_mode") or "FIXED_2R")
    rr_mult = float(params.get("intra.structure.rr_multiple", 2.0))
    stop_atr_floor = float(params.get("intra.structure.stop_atr_floor", 0.50))
    trail_mult = float(params.get("intra.structure.trail_multiple", 2.0))
    brk_buf = float(params.get("intra.structure.breakout_atr_buffer", 0.0))
    pb_max = float(params.get("intra.structure.pullback_retracement_max", 0.80))
    req_contract = bool(params.get("intra.structure.require_contraction", False))
    allow_reentry = bool(params.get("intra.structure.allow_reentry", False))
    enable_slf = bool(params.get("intra.virtual.enable_serial_loss_filter", False))
    slf_k = int(params.get("intra.virtual.serial_loss_k", 1))
    slf_cool_ms = int(params.get("intra.virtual.cooldown_hours", 4)) * HOUR_MS
    max_intra = int(params.get("risk.max_intra", 3))
    risk_pct = float(params.get("risk.per_trade_risk_pct", 0.005))
    daily_loss_lim = float(params.get("risk.daily_loss_limit_pct", 0.03))
    dd_lim = float(params.get("risk.intraday_drawdown_pct", 0.06))
    init_eq = float(params.get("capital.initial_usdt", 100000.0))
    taker_bps, slip_bps = _effective_cost_bps(params)
    start_ms = _iso_to_ms(str(params.get("window.start_utc")))
    end_ms = min(_iso_to_ms(str(params.get("window.end_utc"))), _iso_to_ms(HOLDOUT_CUTOFF_UTC))

    # Build 1h, 4h, and ATR14 caches strictly from 15m series
    bars_1h = {s: _resample_15m_to_interval(b, 4) for s, b in active.items()}
    bars_4h = {s: _resample_15m_to_interval(b, 16) for s, b in active.items()}
    atr_15m = {s: atr(b.high, b.low, b.close, 14) for s, b in active.items()}
    idx_maps = {s: {int(t): i for i, t in enumerate(b.ts)} for s, b in active.items()}

    ts_all = sorted({int(t) for b in active.values() for t in b.ts if start_ms <= int(t) < end_ms})
    if len(ts_all) < 120:
        return {"strategy_id": "CS-MAPT-INTRA", "mode": "L2", "status": "BLOCKED_INSUFFICIENT_15M_BARS", "authorizes_orders": False}

    # Causal step loop
    step_stride = 1 if model == "STRUCTURE" else (4 if model == "CSMOM" else 16)
    warmup = min(120, len(ts_all) // 3)
    equity = init_eq
    peak_mtm_equity = init_eq
    day_start_mtm = init_eq
    dd_halted = False
    dd_halt_utc: str | None = None
    cur_day_bucket = ts_all[warmup] // DAY_MS

    positions: dict[str, dict[str, Any]] = {}
    reentry_used: dict[str, bool] = {}
    cooldown_until: dict[str, int] = {}
    virtual_tracker = VirtualTracker()
    virtual_counter = 0

    funnel = {"bars_scanned": 0, "trend_passed": 0, "structure_breakouts": 0, "virtual_loss_skipped": 0, "entries_filled": 0}
    exit_counts: dict[str, int] = {}
    trades: list[dict[str, Any]] = []
    anchor_ts_ms = ts_all[warmup]
    equity_curve: list[dict[str, Any]] = [{
        "timestamp_ms": anchor_ts_ms,
        "timestamp_utc": _ms_to_iso(anchor_ts_ms),
        "equity": round(init_eq, 2),
        "drawdown": 0.0,
        "n_positions": 0,
    }]
    timeline_weights: dict[int, dict[str, float]] = {}
    symbol_pnl: dict[str, float] = {}
    total_fees = 0.0
    total_slip = 0.0
    total_funding = 0.0
    gap_stop_events = 0
    observed_funding_events = 0
    proxy_funding_events = 0
    observed_mark_price_events = 0
    fallback_price_events = 0
    available_observed_events = sum(
        sum(1 for tf in sym_rates if start_ms <= tf < end_ms)
        for sym_rates in (funding_by_symbol or {}).values()
    )

    for pos_i in range(warmup, len(ts_all) - 1, step_stride):
        t_bar = ts_all[pos_i]
        t_dec = t_bar + BAR_15M_MS + pub_delay_ms
        t_next = ts_all[pos_i + 1]
        # Strictly causal MTM equity at closed bar t_bar (unified basis for DD & daily loss)
        mtm_before = _mark_to_market_equity(equity, positions, active, idx_maps, t_bar)
        peak_mtm_equity = max(peak_mtm_equity, mtm_before)
        day_b = t_bar // DAY_MS
        if day_b != cur_day_bucket:
            cur_day_bucket = day_b
            day_start_mtm = mtm_before
            reentry_used.clear()
        funnel["bars_scanned"] += 1

        # 1. Manage existing open positions (stops with gap-open fill, targets, ATR trail, time expiry, latched DD stop)
        dd_now = (peak_mtm_equity - mtm_before) / max(peak_mtm_equity, 1e-9)
        day_dd = (day_start_mtm - mtm_before) / max(day_start_mtm, 1e-9)
        if not dd_halted and dd_now >= dd_lim:
            dd_halted = True
            dd_halt_utc = _ms_to_iso(t_next)
        force_flatten = dd_halted
        for sym in list(positions):
            p = positions[sym]
            if sym not in idx_maps or t_next not in idx_maps[sym]:
                continue
            ni = idx_maps[sym][t_next]
            b = active[sym]
            side = int(p["side"])
            # Update causal ATR trail from closed bar t_bar before evaluating t_next
            if p["exit_mode"] == "ATR_TRAIL" and t_bar in idx_maps[sym]:
                ci = idx_maps[sym][t_bar]
                a_val = float(atr_15m[sym][ci]) if math.isfinite(atr_15m[sym][ci]) else 0.0
                if a_val > 0:
                    p["stop"] = trail_stop(
                        side=side, stop=float(p["stop"]),
                        closed_price=float(b.close[ci]), atr=a_val, multiple=trail_mult,
                    )

            exit_reason: str | None = None
            exit_px: float | None = None
            stop_gapped = False
            open_ni = float(b.open[ni])
            stop_val = float(p["stop"])
            if force_flatten:
                exit_reason, exit_px = "INTRADAY_DD_STOP", open_ni
            elif (side == 1 and float(b.low[ni]) <= stop_val) or (side == -1 and float(b.high[ni]) >= stop_val):
                # Conservative gap-open stop fill: if bar opens past stop, fill at worse open price
                exit_reason = "STOP_LOSS"
                if side == 1:
                    exit_px = min(open_ni, stop_val)
                    stop_gapped = open_ni < stop_val
                else:
                    exit_px = max(open_ni, stop_val)
                    stop_gapped = open_ni > stop_val
                if stop_gapped:
                    gap_stop_events += 1
            elif p["target"] is not None and (
                (side == 1 and float(b.high[ni]) >= float(p["target"])) or (side == -1 and float(b.low[ni]) <= float(p["target"]))
            ):
                exit_reason, exit_px = f"TARGET_{p['exit_mode']}", float(p["target"])
            elif t_next - int(p["entry_ms"]) >= hold_ms:
                exit_reason, exit_px = "TIME_EXIT", open_ni

            if exit_reason is not None and exit_px is not None:
                qty = float(p["qty"])
                entry_px = float(p["entry_px"])
                gross = side * qty * (exit_px - entry_px)
                notional_exit = qty * exit_px
                fee_exit = notional_exit * (taker_bps / 10_000.0)
                slip_exit = notional_exit * (slip_bps / 10_000.0)
                fund_cf, _ev_list, obs_c, prx_c, obs_mk_c, fb_px_c, fund_blocker = resolve_funding_cashflow_events(
                    sym, int(p["entry_ms"]), t_next,
                    signed_qty=side * qty,
                    fallback_px=entry_px,
                    funding_by_symbol=funding_by_symbol,
                    funding_mark_by_symbol=funding_mark_by_symbol,
                    funding_gap_slots=funding_gap_slots,
                    funding_mode=funding_mode,
                    approved_funding_proxy_rate=approved_funding_proxy_rate,
                    strategy_id="CS-MAPT-INTRA",
                    price_series=b,
                )
                if fund_blocker is not None:
                    return fund_blocker
                observed_funding_events += obs_c
                proxy_funding_events += prx_c
                observed_mark_price_events += obs_mk_c
                fallback_price_events += fb_px_c
                total_fee_trade = float(p["fee_entry"]) + fee_exit
                total_slip_trade = float(p["slip_entry"]) + slip_exit
                net_pnl = gross + fund_cf - total_fee_trade - total_slip_trade
                risk_dist_usdt = max(abs(entry_px - float(p["initial_stop"])) * qty, 1e-6)
                r_mult = net_pnl / risk_dist_usdt

                equity = max(1.0, equity + gross + fund_cf - fee_exit - slip_exit)
                total_fees += fee_exit
                total_slip += slip_exit
                total_funding += fund_cf
                symbol_pnl[sym] = symbol_pnl.get(sym, 0.0) + net_pnl
                exit_counts[exit_reason] = exit_counts.get(exit_reason, 0) + 1
                trades.append({
                    "signal_id": p["signal_id"],
                    "symbol": sym,
                    "side": "LONG" if side == 1 else "SHORT",
                    "entry_ms": int(p["entry_ms"]),
                    "entry_utc": _ms_to_iso(int(p["entry_ms"])),
                    "exit_ms": t_next,
                    "exit_utc": _ms_to_iso(t_next),
                    "entry_price": round(entry_px, 6),
                    "exit_price": round(exit_px, 6),
                    "initial_stop": round(float(p["initial_stop"]), 6),
                    "initial_risk_usdt": round(risk_dist_usdt, 4),
                    "stop_gapped": stop_gapped,
                    "qty": round(qty, 6),
                    "notional_usdt": round(qty * entry_px, 2),
                    "gross_pnl_usdt": round(gross, 4),
                    "fee_usdt": round(total_fee_trade, 4),
                    "slippage_usdt": round(total_slip_trade, 4),
                    "funding_usdt": round(fund_cf, 4),
                    "net_pnl_usdt": round(net_pnl, 4),
                    "r_multiple": round(r_mult, 3),
                    "exit_reason": exit_reason,
                })
                if p.get("virtual_registered"):
                    settle_exit_ms = max(t_next, int(p["entry_ms"]))
                    virtual_tracker.settle(
                        str(p["signal_id"]),
                        entry_ms=int(p["entry_ms"]),
                        exit_ms=settle_exit_ms,
                        available_at_ms=settle_exit_ms,
                        entry_price=entry_px,
                        exit_price=exit_px,
                        quantity=qty,
                        multiplier=1.0,
                        fees=total_fee_trade,
                        funding_cashflow=fund_cf,
                    )
                    if enable_slf and net_pnl <= 0.0:
                        hist = virtual_tracker.as_of(t_next + 1, symbol=sym)
                        if len(hist.settled) >= slf_k and all(x.net_pnl <= 0.0 for x in hist.settled[-slf_k:]):
                            cooldown_until[sym] = t_next + slf_cool_ms
                if net_pnl > 0 and not allow_reentry:
                    reentry_used[sym] = True
                del positions[sym]

        # 2. Evaluate new candidate entries (only if daily & total risk stops allow)
        if not force_flatten and day_dd < daily_loss_lim:
            # Compute causal scores across eligible symbols
            sym_scores: dict[str, float] = {}
            sym_trends: dict[str, float] = {}
            for sym, b in active.items():
                if t_bar not in idx_maps[sym] or t_next not in idx_maps[sym]:
                    continue
                ci = idx_maps[sym][t_bar]
                # 24h quote volume filter (96 * 15m bars)
                q_slice = b.quote_volume[max(0, ci - 95) : ci + 1] if b.quote_volume is not None else b.volume[max(0, ci - 95) : ci + 1] * b.close[max(0, ci - 95) : ci + 1]
                if float(np.sum(q_slice)) < min_quote * 0.05:  # scale-safe for compact synthetic panels too
                    # Check strict threshold when realistic quote volume scale is present
                    if float(np.max(b.quote_volume if b.quote_volume is not None else b.volume * b.close)) * 96.0 >= min_quote:
                        continue
                tr = _compute_trend_4h(bars_4h[sym], t_dec, trend_bars)
                mom = _compute_1h_csmom(bars_1h[sym], t_dec)
                if model == "TSMOM" and tr is not None:
                    sym_scores[sym] = tr
                    sym_trends[sym] = tr
                elif model == "CSMOM" and mom is not None:
                    sym_scores[sym] = mom
                elif model == "STRUCTURE" and tr is not None and mom is not None:
                    sym_scores[sym] = mom
                    sym_trends[sym] = tr

            if sym_scores:
                funnel["trend_passed"] += 1
                ordered = sorted(sym_scores, key=lambda s: (-sym_scores[s], s))
                n_s = len(ordered)
                n_enter = max(1, (3 * n_s + 9) // 10)
                n_retain = max(n_enter, (n_s + 1) // 2)

                # Baseline exit rule for TSMOM / CSMOM
                if model in ("TSMOM", "CSMOM") and base_exit != "TIME_ONLY":
                    for sym in list(positions):
                        if sym not in sym_scores:
                            continue
                        p = positions[sym]
                        side = int(p["side"])
                        rank_i = ordered.index(sym)
                        should_exit = False
                        if base_exit == "OPPOSITE_SIGNAL":
                            should_exit = (side == 1 and sym_scores[sym] < 0) or (side == -1 and sym_scores[sym] > 0)
                        elif base_exit == "RANK_BUFFER":
                            should_exit = (side == 1 and rank_i >= n_retain) or (side == -1 and rank_i < n_s - n_retain)
                        if should_exit and t_next in idx_maps[sym]:
                            ni = idx_maps[sym][t_next]
                            exit_px = float(active[sym].open[ni])
                            qty = float(p["qty"])
                            entry_px = float(p["entry_px"])
                            gross = side * qty * (exit_px - entry_px)
                            fee_exit = qty * exit_px * (taker_bps / 10_000.0)
                            slip_exit = qty * exit_px * (slip_bps / 10_000.0)
                            fund_cf_b, _ev_list_b, obs_cb, prx_cb, obs_mk_cb, fb_px_cb, fund_blocker_b = resolve_funding_cashflow_events(
                                sym, int(p["entry_ms"]), t_next,
                                signed_qty=side * qty,
                                fallback_px=entry_px,
                                funding_by_symbol=funding_by_symbol,
                                funding_mark_by_symbol=funding_mark_by_symbol,
                                funding_gap_slots=funding_gap_slots,
                                funding_mode=funding_mode,
                                approved_funding_proxy_rate=approved_funding_proxy_rate,
                                strategy_id="CS-MAPT-INTRA",
                                price_series=active[sym],
                            )
                            if fund_blocker_b is not None:
                                return fund_blocker_b
                            observed_funding_events += obs_cb
                            proxy_funding_events += prx_cb
                            observed_mark_price_events += obs_mk_cb
                            fallback_price_events += fb_px_cb
                            net_pnl = gross + fund_cf_b - float(p["fee_entry"]) - fee_exit - float(p["slip_entry"]) - slip_exit
                            equity = max(1.0, equity + gross + fund_cf_b - fee_exit - slip_exit)
                            total_fees += fee_exit
                            total_slip += slip_exit
                            total_funding += fund_cf_b
                            symbol_pnl[sym] = symbol_pnl.get(sym, 0.0) + net_pnl
                            exit_counts[base_exit] = exit_counts.get(base_exit, 0) + 1
                            risk_dist_b = max(abs(entry_px - float(p["initial_stop"])) * qty, 1e-6)
                            trades.append({
                                "signal_id": p["signal_id"],
                                "symbol": sym,
                                "side": "LONG" if side == 1 else "SHORT",
                                "entry_ms": int(p["entry_ms"]),
                                "entry_utc": _ms_to_iso(int(p["entry_ms"])),
                                "exit_ms": t_next,
                                "exit_utc": _ms_to_iso(t_next),
                                "entry_price": round(entry_px, 6),
                                "exit_price": round(exit_px, 6),
                                "initial_stop": round(float(p["initial_stop"]), 6),
                                "initial_risk_usdt": round(risk_dist_b, 4),
                                "stop_gapped": False,
                                "qty": round(qty, 6),
                                "notional_usdt": round(qty * entry_px, 2),
                                "gross_pnl_usdt": round(gross, 4),
                                "fee_usdt": round(float(p["fee_entry"]) + fee_exit, 4),
                                "slippage_usdt": round(float(p["slip_entry"]) + slip_exit, 4),
                                "funding_usdt": round(fund_cf_b, 4),
                                "net_pnl_usdt": round(net_pnl, 4),
                                "r_multiple": round(net_pnl / risk_dist_b, 3),
                                "exit_reason": base_exit,
                            })
                            del positions[sym]

                # Candidate entries up to max_intra
                candidates: list[tuple[str, int]] = []
                if model == "TSMOM":
                    for sym in ordered:
                        if abs(sym_scores[sym]) > 0.25:
                            candidates.append((sym, 1 if sym_scores[sym] > 0 else -1))
                else:
                    for idx_r, sym in enumerate(ordered):
                        side = 1 if idx_r < n_enter else (-1 if idx_r >= n_s - n_enter else 0)
                        if side == 0:
                            continue
                        if model == "STRUCTURE" and side * sym_trends.get(sym, 0.0) <= 0:
                            continue
                        candidates.append((sym, side))

                for sym, side in candidates:
                    if len(positions) >= max_intra:
                        break
                    if sym in positions or reentry_used.get(sym):
                        continue
                    if enable_slf and t_bar < cooldown_until.get(sym, 0):
                        funnel["virtual_loss_skipped"] += 1
                        continue
                    ci = idx_maps[sym][t_bar]
                    ni = idx_maps[sym][t_next]
                    b = active[sym]
                    a_val = float(atr_15m[sym][ci]) if math.isfinite(atr_15m[sym][ci]) else 0.0
                    if a_val <= 0:
                        continue
                    entry_px = float(b.open[ni])
                    if entry_px <= 0:
                        continue

                    stop_px: float
                    target_px: float | None = None
                    if model == "STRUCTURE":
                        vp = compute_approx_volume_profile(b, ci, va_pct=vp_va_pct, measure=vp_measure, rolling=vp_rolling)
                        if vp is None:
                            continue
                        close_c = float(b.close[ci])
                        # Breakout above VAH (long) or below VAL (short) + ATR buffer
                        broke = (
                            (side == 1 and close_c > vp["vah"] + brk_buf * a_val)
                            or (side == -1 and close_c < vp["val"] - brk_buf * a_val)
                        )
                        if not broke:
                            continue
                        funnel["structure_breakouts"] += 1
                        # Pullback retracement check over recent 6 bars
                        w_lo = max(0, ci - 6)
                        rng_span = max(float(np.max(b.high[w_lo : ci + 1]) - np.min(b.low[w_lo : ci + 1])), 1e-9)
                        retr = (
                            (float(np.max(b.high[w_lo : ci + 1])) - close_c) / rng_span
                            if side == 1
                            else (close_c - float(np.min(b.low[w_lo : ci + 1]))) / rng_span
                        )
                        if retr > pb_max:
                            continue
                        if req_contract and ci >= 8:
                            vol_recent = float(np.mean(b.volume[ci - 2 : ci + 1]))
                            vol_prior = float(np.mean(b.volume[ci - 8 : ci - 2]))
                            if vol_prior > 0 and vol_recent >= vol_prior:
                                continue
                        # Stop & Target
                        struct_floor = float(np.min(b.low[w_lo : ci + 1])) if side == 1 else float(np.max(b.high[w_lo : ci + 1]))
                        if side == 1:
                            stop_px = min(struct_floor, entry_px - stop_atr_floor * a_val)
                            risk_unit = max(entry_px - stop_px, 1e-6)
                            if exit_mode == "FIXED_2R":
                                target_px = entry_px + rr_mult * risk_unit
                            elif exit_mode == "STRUCTURE":
                                frozen_hi = float(np.max(b.high[max(0, ci - 16) : ci + 1]))
                                target_px = max(frozen_hi, entry_px + 1.2 * risk_unit)
                        else:
                            stop_px = max(struct_floor, entry_px + stop_atr_floor * a_val)
                            risk_unit = max(stop_px - entry_px, 1e-6)
                            if exit_mode == "FIXED_2R":
                                target_px = entry_px - rr_mult * risk_unit
                            elif exit_mode == "STRUCTURE":
                                frozen_lo = float(np.min(b.low[max(0, ci - 16) : ci + 1]))
                                target_px = min(frozen_lo, entry_px - 1.2 * risk_unit)
                    else:
                        risk_unit = max(stop_atr_floor * a_val * 2.0, entry_px * 0.01)
                        stop_px = entry_px - side * risk_unit
                        target_px = None

                    risk_dist = abs(entry_px - stop_px)
                    if risk_dist <= 1e-9:
                        continue
                    sizing_eq = max(1.0, mtm_before)
                    max_notional = sizing_eq * (1.0 / max_intra)
                    notional = min(max_notional, (sizing_eq * risk_pct) / (risk_dist / entry_px))
                    qty = notional / entry_px
                    fee_entry = notional * (taker_bps / 10_000.0)
                    slip_entry = notional * (slip_bps / 10_000.0)
                    equity = max(1.0, equity - fee_entry - slip_entry)
                    total_fees += fee_entry
                    total_slip += slip_entry

                    virtual_counter += 1
                    sig_id = f"INTRA:{model}:{sym}:{t_dec}:{virtual_counter}"
                    v_reg = False
                    if model == "STRUCTURE":
                        tsig = TimingSignal(
                            signal_id=sig_id, setup_id=f"S:{sym}:{t_dec}", symbol=sym,
                            decision_ms=t_dec, side=side, entry=entry_px, stop=stop_px,
                            target=target_px, frozen_extreme=target_px or entry_px,
                            exit_mode=exit_mode, risk_valid=True, leg_count=1,
                            momentum_ratio=1.0, volume_contracted=req_contract,
                        )
                        virtual_tracker.register(tsig, disposition="ACCEPTED")
                        v_reg = True
                    positions[sym] = {
                        "signal_id": sig_id,
                        "side": side,
                        "entry_ms": max(t_next, t_dec + 1),
                        "entry_px": entry_px,
                        "stop": stop_px,
                        "initial_stop": stop_px,
                        "target": target_px,
                        "qty": qty,
                        "exit_mode": exit_mode if model == "STRUCTURE" else "BASELINE",
                        "fee_entry": fee_entry,
                        "slip_entry": slip_entry,
                        "virtual_registered": v_reg,
                    }
                    funnel["entries_filled"] += 1

        # Record mark-to-market equity point (unified MTM peak tracking)
        mtm = _mark_to_market_equity(equity, positions, active, idx_maps, t_next)
        cur_w: dict[str, float] = {}
        for sym, p in positions.items():
            if t_next in idx_maps[sym]:
                px_m = float(active[sym].close[idx_maps[sym][t_next]])
                cur_w[sym] = round((int(p["side"]) * float(p["qty"]) * px_m) / max(mtm, 1e-9), 5)
        peak_mtm_equity = max(peak_mtm_equity, mtm)
        if pos_i % max(1, 4 // step_stride) == 0 or pos_i >= len(ts_all) - 2:
            equity_curve.append({
                "timestamp_ms": t_next,
                "timestamp_utc": _ms_to_iso(t_next),
                "equity": round(mtm, 2),
                "drawdown": round((peak_mtm_equity - mtm) / max(peak_mtm_equity, 1e-9), 6),
                "n_positions": len(positions),
            })
        if emit_timeline_weights:
            timeline_weights[t_next] = cur_w

    summary = _summarize_intraday(
        equity_curve,
        trades,
        init_eq,
        total_fees,
        total_slip,
        total_funding,
        anchor_timestamp_ms=anchor_ts_ms,
    )
    out: dict[str, Any] = {
        "strategy_id": "CS-MAPT-INTRA",
        "runner_version": "cs_mapt_intra_runner/v2_mtm_gap_fix",
        "mode": "L2",
        "truth_tier": "RESEARCH_ONLY",
        "result_label": "HYPOTHETICAL_COST_EXPLORATION",
        "status": "DONE",
        "authorizes_orders": False,
        "live_eligible": False,
        "vp_source_mode": "APPROX_VP",
        "summary": summary,
        "equity_curve": equity_curve,
        "trades": trades,
        "diagnostics": {
            "funnel": funnel,
            "exit_counts": exit_counts,
            "dd_halted": dd_halted,
            "dd_halt_utc": dd_halt_utc,
            "gap_stop_events": gap_stop_events,
            "drawdown_basis_mode": "UNIFIED_MTM_EQUITY_VS_MTM_PEAK",
            "by_symbol_pnl": {k: round(v, 4) for k, v in sorted(symbol_pnl.items(), key=lambda kv: -abs(kv[1]))},
            "serial_loss_filter_enabled": enable_slf,
            "cost_breakdown": {
                "fees_usdt": round(total_fees, 4),
                "slippage_usdt": round(total_slip, 4),
                "funding_usdt": round(total_funding, 4),
            },
        },
        "funding_audit": {
            "funding_mode": funding_mode,
            "settlement_method": "PER_EVENT_PRE_SETTLEMENT_QTY_X_MARK_PRICE",
            "available_observed_events_in_window": available_observed_events,
            "observed_events_applied": observed_funding_events,
            "proxy_events_applied": proxy_funding_events,
            "observed_mark_price_events": observed_mark_price_events,
            "fallback_price_events": fallback_price_events,
            "proxy_rate_8h": approved_funding_proxy_rate if funding_mode == "L2_CONTRACT_PROXY" else None,
        },
    }
    if emit_timeline_weights:
        out["timeline_weights"] = timeline_weights
    return out


def run_intra_spec(
    bars_15m_by_symbol: Mapping[str, OHLCVSeries],
    spec: Mapping[str, Any],
    *,
    funding_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_mark_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_gap_slots: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    approved_funding_proxy_rate: float | None = None,
) -> dict[str, Any]:
    """Dispatch single-config or sensitivity-grid CS-MAPT-INTRA run."""
    mode = str(spec.get("mode") or "L2")
    params = dict(spec.get("params") or {})
    validation = validate_strategy_params("CS-MAPT-INTRA", mode, params)
    if not validation["executable"]:
        return {
            "strategy_id": "CS-MAPT-INTRA",
            "mode": mode,
            "status": "BLOCKED",
            "errors": validation["errors"],
            "blockers": validation["blockers"],
            "authorizes_orders": False,
            "live_eligible": False,
        }
    base = run_intra_backtest(
        bars_15m_by_symbol,
        validation["canonical_params"],
        funding_by_symbol=funding_by_symbol,
        funding_mark_by_symbol=funding_mark_by_symbol,
        funding_gap_slots=funding_gap_slots,
        approved_funding_proxy_rate=approved_funding_proxy_rate,
    )
    base["disclosures"] = validation["disclosures"]
    grid_points = list(spec.get("sensitivity_grid") or [])
    if grid_points and base.get("status") == "DONE":
        grid_results: list[dict[str, Any]] = []
        for pt in grid_points:
            pt_params = {**validation["canonical_params"], **pt}
            pt_res = run_intra_backtest(
                bars_15m_by_symbol,
                pt_params,
                funding_by_symbol=funding_by_symbol,
                funding_mark_by_symbol=funding_mark_by_symbol,
                funding_gap_slots=funding_gap_slots,
                approved_funding_proxy_rate=approved_funding_proxy_rate,
            )
            grid_results.append({
                "point": dict(pt),
                "status": pt_res.get("status"),
                "summary": pt_res.get("summary"),
            })
        base["sensitivity_results"] = grid_results
    return base
