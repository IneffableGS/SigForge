"""Parameterized outer research runner for CS-MAPT-CS (L1 factor statistics & L2 exploration).

Zero modifications to the 23 SHA256-locked files in config/research/cs_mapt_first_pair.json.
Every EDITABLE parameter defined in ``cs_mapt_workbench_schema.py`` for CS-MAPT-CS is
genuinely consumed here and verifiable via parameter perturbation tests.

Research-only: never authorizes orders, never mutates live state, never fills missing
funding silently with zero when ``OBSERVED_OR_BLOCK`` is selected.
"""
from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from typing import Any

import numpy as np

from sigforge.indicators.series import DAY_MS, OHLCVSeries
from sigforge.layer2_factor.cs_mapt_l1 import (
    FoldSpec,
    build_causal_frames,
    build_forward_labels,
    evaluate_l1_study,
)
from sigforge.layer7_evolution.research.cs_mapt_metrics import compute_equity_metrics
from sigforge.layer7_evolution.research.cs_mapt_workbench_schema import (
    COST_SCENARIOS,
    FIXED_20_UNIVERSE,
    HOLDOUT_CUTOFF_UTC,
    normalize_factor_weights,
    validate_strategy_params,
)

HOUR_MS = 3_600_000


def _iso_to_ms(day_iso: str) -> int:
    return int(datetime.fromisoformat(day_iso[:10]).replace(tzinfo=timezone.utc).timestamp() * 1000)


def _ms_to_iso(ts_ms: int) -> str:
    return datetime.fromtimestamp(ts_ms / 1000.0, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _winsor_zscore(values: Mapping[str, float], z_cap: float) -> dict[str, float]:
    clean = {k: float(v) for k, v in values.items() if v is not None and math.isfinite(float(v))}
    if len(clean) < 2:
        return {}
    arr = np.asarray(list(clean.values()), dtype=np.float64)
    mu = float(np.mean(arr))
    sd = float(np.std(arr, ddof=1))
    if not math.isfinite(sd) or sd <= 1e-12:
        return {k: 0.0 for k in clean}
    return {k: float(np.clip((v - mu) / sd, -z_cap, z_cap)) for k, v in clean.items()}


def _rank_score(values: Mapping[str, float]) -> dict[str, float]:
    clean = sorted((float(v), k) for k, v in values.items() if v is not None and math.isfinite(float(v)))
    n = len(clean)
    if n < 2:
        return {}
    return {k: (2.0 * idx / (n - 1)) - 1.0 for idx, (_, k) in enumerate(clean)}


def compute_parameterized_factors(
    hourly: Mapping[str, OHLCVSeries],
    idx_by_symbol: Mapping[str, int],
    params: Mapping[str, Any],
    *,
    funding_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    benchmark: str = "BTCUSDT",
) -> dict[str, dict[str, float]]:
    """Compute causal parameterized factors F1, F2, F3, F5, F6, F7, F8 at closed index ``idx``.

    All windows, skip days, beta windows, RVOL windows, funding windows, and winsorization
    caps come strictly from ``params``. F4 is never computed (DATA_BLOCKED).
    """
    f1_h = int(params.get("cs.factors.f1_window_days", 60)) * 24
    f2_skip_h = int(params.get("cs.factors.f2_skip_days", 7)) * 24
    f3_h = int(params.get("cs.factors.f3_window_days", 14)) * 24
    f5_h = int(params.get("cs.factors.f5_beta_window_days", 30)) * 24
    f6_h = int(params.get("cs.factors.f6_rvol_window_days", 20)) * 24
    f8_h = int(params.get("cs.factors.f8_funding_window_hours", 72))
    z_cap = float(params.get("cs.factors.winsor_z", 3.0))

    raw: dict[str, dict[str, float]] = {f: {} for f in ("F1", "F2", "F3", "F5", "F6", "F7", "F8", "MS_5D", "MS_20D", "MS_60D")}
    vol_map: dict[str, float] = {}

    btc_ret_window: np.ndarray | None = None
    if benchmark in hourly and benchmark in idx_by_symbol:
        bi = idx_by_symbol[benchmark]
        bc = hourly[benchmark].close
        if bi >= f5_h and len(bc) > bi:
            btc_ret_window = np.diff(np.log(np.maximum(bc[bi - f5_h : bi + 1], 1e-12)))

    for sym in sorted(idx_by_symbol):
        series = hourly[sym]
        i = idx_by_symbol[sym]
        if i < 24 or i >= len(series.close):
            continue
        c = series.close
        v = series.volume
        tbv = series.taker_buy_volume

        # Realized hourly volatility for inv_vol and F1 normalization
        v_win = min(i, max(24 * 14, f3_h))
        lr_vol = np.diff(np.log(np.maximum(c[i - v_win : i + 1], 1e-12)))
        sigma = float(np.std(lr_vol, ddof=1)) if len(lr_vol) >= 12 else math.nan
        if math.isfinite(sigma) and sigma > 1e-9:
            vol_map[sym] = sigma

        # Fixed multi-scale horizons (5d, 20d, 60d)
        for key, h in (("MS_5D", 120), ("MS_20D", 480), ("MS_60D", 1440)):
            if i >= h and c[i - h] > 0:
                raw[key][sym] = float(math.log(c[i] / c[i - h]))

        # F1: Volatility-adjusted momentum over f1_window_days
        if i >= f1_h and c[i - f1_h] > 0 and sym in vol_map:
            raw["F1"][sym] = float(math.log(c[i] / c[i - f1_h]) / (vol_map[sym] * math.sqrt(f1_h)))

        # F2: Skip-period momentum (t - f1_h -> t - f2_skip_h)
        if i >= max(f1_h, f2_skip_h + 24) and c[i - f1_h] > 0 and c[i - f2_skip_h] > 0:
            raw["F2"][sym] = float(math.log(c[i - f2_skip_h] / c[i - f1_h]))

        # F3: Short-horizon momentum over f3_window_days
        if i >= f3_h and c[i - f3_h] > 0:
            raw["F3"][sym] = float(math.log(c[i] / c[i - f3_h]))

        # F5: Causal BTC residual momentum over f5_beta_window_days
        if i >= f5_h and btc_ret_window is not None and len(btc_ret_window) == f5_h:
            sym_ret = np.diff(np.log(np.maximum(c[i - f5_h : i + 1], 1e-12)))
            var_b = float(np.var(btc_ret_window))
            if var_b > 1e-14 and len(sym_ret) == f5_h:
                beta = float(np.cov(sym_ret, btc_ret_window, ddof=0)[0, 1] / var_b)
                resid = sym_ret - beta * btc_ret_window
                raw["F5"][sym] = float(np.sum(resid))

        # F6: RVOL-weighted momentum over f6_rvol_window_days
        if i >= f6_h and c[i - min(f3_h, i)] > 0:
            recent_vol = float(np.mean(v[max(0, i - 24) : i + 1]))
            base_vol = float(np.mean(v[i - f6_h : i + 1]))
            if base_vol > 1e-12:
                rvol = recent_vol / base_vol
                raw["F6"][sym] = float(math.log(c[i] / c[i - min(f3_h, i)]) * math.log1p(max(0.0, rvol)))

        # F7: Minute-level CVD taker proxy momentum (explicitly minute-aggregated, never tick CVD)
        cvd_source = str(params.get("cs.factors.f7_cvd_source") or "MINUTE_CVD_TAKER_PROXY")
        cvd_h = min(i, max(24, f3_h))
        if cvd_source == "MINUTE_CVD_TAKER_PROXY" and tbv is not None and len(tbv) > i and cvd_h >= 24:
            tot_v = float(np.sum(v[i - cvd_h : i + 1]))
            buy_v = float(np.sum(tbv[i - cvd_h : i + 1]))
            if tot_v > 1e-12:
                imbalance = (2.0 * buy_v - tot_v) / tot_v
                raw["F7"][sym] = float(imbalance * math.log(c[i] / c[i - cvd_h]))

        # F8: Volatility shift + observed funding window state
        if i >= max(f8_h, 24 * 14):
            short_lr = np.diff(np.log(np.maximum(c[i - f8_h : i + 1], 1e-12)))
            long_lr = np.diff(np.log(np.maximum(c[i - 24 * 14 : i + 1], 1e-12)))
            s_vol = float(np.std(short_lr, ddof=1)) if len(short_lr) >= 6 else 0.0
            l_vol = float(np.std(long_lr, ddof=1)) if len(long_lr) >= 12 else 0.0
            vol_ratio = (s_vol / l_vol) if l_vol > 1e-12 else 1.0
            f_sum = 0.0
            if funding_by_symbol and sym in funding_by_symbol:
                t_now = int(series.ts[i])
                f_sum = sum(
                    rate for ts_f, rate in funding_by_symbol[sym].items()
                    if t_now - f8_h * HOUR_MS <= ts_f <= t_now
                )
            raw["F8"][sym] = float(-vol_ratio - 10.0 * f_sum)

    z_factors = {f: _winsor_zscore(vals, z_cap) for f, vals in raw.items()}
    z_factors["_vol"] = vol_map
    return z_factors


def combine_custom_factors(
    z_factors: Mapping[str, Mapping[str, float]],
    params: Mapping[str, Any],
) -> tuple[dict[str, float], dict[str, dict[str, float]]]:
    """Combine factors into a single cross-sectional score + per-symbol factor attribution."""
    family = str(params.get("cs.model_family") or "CUSTOM_WEIGHTED")
    if family == "FIXED_MULTI_SCALE":
        r5 = _rank_score(z_factors.get("MS_5D", {}))
        r20 = _rank_score(z_factors.get("MS_20D", {}))
        r60 = _rank_score(z_factors.get("MS_60D", {}))
        syms = sorted(set(r5) & set(r20) & set(r60))
        scores = {s: (r5[s] + r20[s] + r60[s]) / 3.0 for s in syms}
        contrib = {s: {"MS_5D": r5[s] / 3.0, "MS_20D": r20[s] / 3.0, "MS_60D": r60[s] / 3.0} for s in syms}
        return scores, contrib

    enabled = [str(f) for f in (params.get("cs.factors.enabled") or ["F1"]) if str(f) != "F4"]
    raw_weights = params.get("cs.factors.weights") if isinstance(params.get("cs.factors.weights"), Mapping) else {}
    norm_w = normalize_factor_weights(enabled, raw_weights)
    all_syms: set[str] = set()
    for f in norm_w:
        all_syms.update(z_factors.get(f, {}).keys())
    scores: dict[str, float] = {}
    contrib: dict[str, dict[str, float]] = {}
    for sym in sorted(all_syms):
        total = 0.0
        w_used = 0.0
        parts: dict[str, float] = {}
        for f, w in norm_w.items():
            val = z_factors.get(f, {}).get(sym)
            if val is not None and math.isfinite(val):
                term = w * val
                total += term
                w_used += w
                parts[f] = round(term, 6)
        if w_used > 0.0:
            scores[sym] = total / w_used
            contrib[sym] = parts
    return scores, contrib


def build_variant_weights(
    scores: Mapping[str, float],
    vols: Mapping[str, float],
    prev_weights: Mapping[str, float],
    params: Mapping[str, Any],
    *,
    beta_by_symbol: Mapping[str, float] | None = None,
) -> dict[str, float]:
    """Select symbols with hysteresis, apply variant (LS/LO/BN), weighting, damping & caps."""
    min_syms = int(params.get("cs.selection.min_symbols", 10))
    if len(scores) < min_syms:
        return {}
    q_in = float(params.get("cs.selection.entry_quantile", 0.30))
    q_keep = float(params.get("cs.selection.retain_quantile", 0.50))
    variant = str(params.get("cs.portfolio_variant") or "LS")
    weighting = str(params.get("cs.weighting") or "inv_vol")
    abs_filter = bool(params.get("cs.absolute_filter", False))
    max_w = float(params.get("cs.max_single_weight", 0.20))
    max_gross = float(params.get("risk.max_gross_leverage", 1.0))
    to_pen = float(params.get("cs.turnover_penalty", 0.0))

    ordered = sorted(scores, key=lambda s: (-scores[s], s))
    n = len(ordered)
    n_enter = max(1, int(math.ceil(q_in * n)))
    n_retain = max(n_enter, int(math.ceil(q_keep * n)))

    longs: list[str] = []
    shorts: list[str] = []
    for idx, sym in enumerate(ordered):
        prev = prev_weights.get(sym, 0.0)
        in_long = idx < n_enter or (prev > 0 and idx < n_retain)
        in_short = idx >= n - n_enter or (prev < 0 and idx >= n - n_retain)
        if in_long and (not abs_filter or scores[sym] > 0.0):
            longs.append(sym)
        elif variant != "LO" and in_short and (not abs_filter or scores[sym] < 0.0):
            shorts.append(sym)

    def _leg_weights(syms: list[str], budget: float) -> dict[str, float]:
        if not syms or budget <= 0.0:
            return {}
        if weighting == "inv_vol":
            raw_w = {s: 1.0 / max(vols.get(s, 0.02), 1e-4) for s in syms}
        else:
            raw_w = {s: 1.0 for s in syms}
        tot = sum(raw_w.values())
        return {s: budget * (w / tot) for s, w in raw_w.items()} if tot > 0 else {}

    target: dict[str, float] = {}
    if variant == "LO":
        target.update(_leg_weights(longs, max_gross))
    else:
        half = 0.5 * max_gross
        for s, w in _leg_weights(longs, half).items():
            target[s] = w
        for s, w in _leg_weights(shorts, half).items():
            target[s] = -w
        if variant == "BN" and beta_by_symbol and longs and shorts:
            long_beta = sum(target[s] * beta_by_symbol.get(s, 1.0) for s in longs)
            short_beta = sum(abs(target[s]) * beta_by_symbol.get(s, 1.0) for s in shorts)
            if short_beta > 1e-6 and long_beta > 1e-6:
                scale = min(1.5, max(0.5, long_beta / short_beta))
                for s in shorts:
                    target[s] *= scale

    # Apply turnover damping relative to prev_weights (alpha_to in [0, 0.8])
    if to_pen > 0.0 and prev_weights:
        alpha_to = min(0.80, to_pen * 40.0)
        all_s = set(target) | set(prev_weights)
        damped: dict[str, float] = {}
        for s in all_s:
            val = (1.0 - alpha_to) * target.get(s, 0.0) + alpha_to * prev_weights.get(s, 0.0)
            if abs(val) >= 1e-4:
                damped[s] = val
        target = damped

    # Enforce single-symbol cap and gross leverage cap
    capped = {s: float(np.clip(w, -max_w, max_w)) for s, w in target.items() if abs(w) >= 1e-4}
    gross = sum(abs(w) for w in capped.values())
    if gross > max_gross and gross > 0.0:
        scale = max_gross / gross
        capped = {s: w * scale for s, w in capped.items()}
    return capped


def _effective_cost_bps(params: Mapping[str, Any]) -> tuple[float, float]:
    scenario = str(params.get("cost.scenario") or "BASE")
    if scenario in COST_SCENARIOS:
        return COST_SCENARIOS[scenario]["taker_bps"], COST_SCENARIOS[scenario]["slippage_bps"]
    return float(params.get("cost.taker_bps", 5.0)), float(params.get("cost.slippage_bps", 3.5))


def _causal_bar_close_at_or_before(
    series: OHLCVSeries | None,
    target_ms: int,
    fallback_px: float,
) -> float:
    """Return the latest closed bar price at or before ``target_ms`` (strictly causal)."""
    if series is None or len(series.ts) == 0:
        return fallback_px
    idx = int(np.searchsorted(series.ts, target_ms, side="right")) - 1
    if 0 <= idx < len(series.close):
        px = float(series.close[idx])
        if math.isfinite(px) and px > 0.0:
            return px
    return fallback_px


def resolve_funding_cashflow_events(
    sym: str,
    t_start: int,
    t_end: int,
    *,
    signed_qty: float,
    fallback_px: float,
    funding_by_symbol: Mapping[str, Mapping[int, float]] | None,
    funding_mark_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_gap_slots: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    funding_mode: str = "OBSERVED_OR_BLOCK",
    approved_funding_proxy_rate: float | None = None,
    strategy_id: str = "CS-MAPT-CS",
    price_series: OHLCVSeries | None = None,
) -> tuple[float, list[tuple[int, float]], int, int, int, int, dict[str, Any] | None]:
    """Compute exact per-event funding cashflows over ``(t_start, t_end]``.

    Cashflow at each settlement event ``t_f`` uses pre-settlement signed contract quantity
    ``signed_qty`` and the event's observed settlement ``mark_price`` (falling back to the
    latest causal bar close <= ``t_f`` ONLY for proxy gap slots or synthetic fixtures that
    lack mark prices): ``cf(t_f) = -signed_qty * mark_price(t_f) * funding_rate(t_f)``.

    Returns ``(total_cf, [(t_f, cf), ...], obs_applied, proxy_applied, obs_mark_cnt, fallback_px_cnt, blocker)``.
    """
    if funding_by_symbol is None or sym not in funding_by_symbol:
        if funding_mode == "OBSERVED_OR_BLOCK":
            return 0.0, [], 0, 0, 0, 0, {
                "strategy_id": strategy_id,
                "mode": "L2",
                "status": "BLOCKED_MISSING_FUNDING_OBSERVATIONS",
                "reason": f"{sym} 缺少已观测资金费记录，OBSERVED_OR_BLOCK 模式严禁静默补零",
                "authorizes_orders": False,
                "live_eligible": False,
            }
        if approved_funding_proxy_rate is None:
            return 0.0, [], 0, 0, 0, 0, {
                "strategy_id": strategy_id,
                "mode": "L2",
                "status": "BLOCKED_MISSING_FUNDING_PROXY_CONTRACT",
                "reason": "L2_CONTRACT_PROXY 模式需获准授权清单中的显式代理利率",
                "authorizes_orders": False,
                "live_eligible": False,
            }
        step_8h = 8 * HOUR_MS
        first_slot = ((t_start // step_8h) + 1) * step_8h
        events: list[tuple[int, float]] = []
        total_cf = 0.0
        t_slot = first_slot
        while t_slot <= t_end:
            px_ev = _causal_bar_close_at_or_before(price_series, t_slot, fallback_px)
            cf = -signed_qty * px_ev * float(approved_funding_proxy_rate)
            events.append((t_slot, cf))
            total_cf += cf
            t_slot += step_8h
        return total_cf, events, 0, len(events), 0, len(events), None

    sym_rates = funding_by_symbol[sym]
    sym_marks = (funding_mark_by_symbol or {}).get(sym) or {}
    events = []
    total_cf = 0.0
    obs_cnt = 0
    proxy_cnt = 0
    obs_mark_cnt = 0
    fallback_px_cnt = 0

    for tf in sorted(sym_rates):
        if not (t_start < tf <= t_end):
            continue
        rate = float(sym_rates[tf])
        raw_mark = sym_marks.get(tf)
        if raw_mark is not None and math.isfinite(float(raw_mark)) and float(raw_mark) > 0.0:
            mark_px = float(raw_mark)
            obs_mark_cnt += 1
        else:
            mark_px = _causal_bar_close_at_or_before(price_series, tf, fallback_px)
            fallback_px_cnt += 1
        cf = -signed_qty * mark_px * rate
        events.append((int(tf), cf))
        total_cf += cf
        obs_cnt += 1

    for gap in sorted((funding_gap_slots or {}).get(sym, ()), key=lambda g: int(g.get("missing_ts_ms", -1))):
        gap_ts = int(gap.get("missing_ts_ms", -1))
        if t_start < gap_ts <= t_end:
            if funding_mode == "OBSERVED_OR_BLOCK":
                return 0.0, [], obs_cnt, 0, obs_mark_cnt, fallback_px_cnt, {
                    "strategy_id": strategy_id,
                    "mode": "L2",
                    "status": "BLOCKED_MISSING_FUNDING_OBSERVATIONS",
                    "reason": f"{sym} 在 {_ms_to_iso(gap_ts)} 存在未解释资金费节律缺口，OBSERVED_OR_BLOCK 阻断执行",
                    "missing_slot": {"symbol": sym, "missing_ts_ms": gap_ts},
                    "authorizes_orders": False,
                    "live_eligible": False,
                }
            if approved_funding_proxy_rate is None:
                return 0.0, [], obs_cnt, 0, obs_mark_cnt, fallback_px_cnt, {
                    "strategy_id": strategy_id,
                    "mode": "L2",
                    "status": "BLOCKED_MISSING_FUNDING_PROXY_CONTRACT",
                    "reason": "L2_CONTRACT_PROXY 模式需获准授权清单中的显式代理利率以覆盖节律缺口",
                    "authorizes_orders": False,
                    "live_eligible": False,
                }
            interval_h = float(gap.get("interval_hours", 8.0))
            gap_rate = float(approved_funding_proxy_rate) * (interval_h / 8.0)
            gap_px = _causal_bar_close_at_or_before(price_series, gap_ts, fallback_px)
            cf = -signed_qty * gap_px * gap_rate
            events.append((gap_ts, cf))
            total_cf += cf
            proxy_cnt += 1
            fallback_px_cnt += 1

    events.sort(key=lambda item: item[0])
    return total_cf, events, obs_cnt, proxy_cnt, obs_mark_cnt, fallback_px_cnt, None


def resolve_funding_rate_sum(
    sym: str,
    t_start: int,
    t_end: int,
    *,
    funding_by_symbol: Mapping[str, Mapping[int, float]] | None,
    funding_gap_slots: Mapping[str, Sequence[Mapping[str, Any]]] | None,
    funding_mode: str,
    approved_funding_proxy_rate: float | None,
    strategy_id: str,
) -> tuple[float, int, int, dict[str, Any] | None]:
    """Accumulate funding rates over ``(t_start, t_end]`` with strict gap-contract semantics.

    Returns ``(rate_sum, observed_events, proxy_events, blocker_dict_or_none)``.
    - Uses all observed events from ``funding_by_symbol[sym]`` first.
    - Explicitly handles known ``unexplained_cadence`` gap slots (e.g., 2026-06-24 04:00Z):
      * ``OBSERVED_OR_BLOCK`` fails closed with ``BLOCKED_MISSING_FUNDING_OBSERVATIONS``;
      * ``L2_CONTRACT_PROXY`` requires an explicit approved contract rate and applies
        ``approved_funding_proxy_rate * (interval_hours / 8.0)`` ONLY to the missing slot(s).
    - Never silently fills missing funding with zero.
    """
    if funding_by_symbol is None or sym not in funding_by_symbol:
        if funding_mode == "OBSERVED_OR_BLOCK":
            return 0.0, 0, 0, {
                "strategy_id": strategy_id,
                "mode": "L2",
                "status": "BLOCKED_MISSING_FUNDING_OBSERVATIONS",
                "reason": f"{sym} 缺少已观测资金费记录，OBSERVED_OR_BLOCK 模式严禁静默补零",
                "authorizes_orders": False,
                "live_eligible": False,
            }
        if approved_funding_proxy_rate is None:
            return 0.0, 0, 0, {
                "strategy_id": strategy_id,
                "mode": "L2",
                "status": "BLOCKED_MISSING_FUNDING_PROXY_CONTRACT",
                "reason": "L2_CONTRACT_PROXY 模式需获准授权清单中的显式代理利率",
                "authorizes_orders": False,
                "live_eligible": False,
            }
        n_8h = max(0, (t_end - t_start) // (8 * HOUR_MS))
        return float(approved_funding_proxy_rate) * n_8h, 0, n_8h, None

    obs_rates = [float(r) for tf, r in funding_by_symbol[sym].items() if t_start < tf <= t_end]
    rate_sum = float(sum(obs_rates))
    obs_cnt = len(obs_rates)
    proxy_cnt = 0

    for gap in (funding_gap_slots or {}).get(sym, ()):
        gap_ts = int(gap.get("missing_ts_ms", -1))
        if t_start < gap_ts <= t_end:
            if funding_mode == "OBSERVED_OR_BLOCK":
                return 0.0, obs_cnt, 0, {
                    "strategy_id": strategy_id,
                    "mode": "L2",
                    "status": "BLOCKED_MISSING_FUNDING_OBSERVATIONS",
                    "reason": f"{sym} 在 {_ms_to_iso(gap_ts)} 存在未解释资金费节律缺口，OBSERVED_OR_BLOCK 阻断执行",
                    "missing_slot": {"symbol": sym, "missing_ts_ms": gap_ts},
                    "authorizes_orders": False,
                    "live_eligible": False,
                }
            if approved_funding_proxy_rate is None:
                return 0.0, obs_cnt, 0, {
                    "strategy_id": strategy_id,
                    "mode": "L2",
                    "status": "BLOCKED_MISSING_FUNDING_PROXY_CONTRACT",
                    "reason": "L2_CONTRACT_PROXY 模式需获准授权清单中的显式代理利率以覆盖节律缺口",
                    "authorizes_orders": False,
                    "live_eligible": False,
                }
            interval_h = float(gap.get("interval_hours", 8.0))
            rate_sum += float(approved_funding_proxy_rate) * (interval_h / 8.0)
            proxy_cnt += 1

    return rate_sum, obs_cnt, proxy_cnt, None


def _summarize_equity_curve(
    equity_points: Sequence[Mapping[str, Any]],
    initial_equity: float,
    period_hours: int,
    total_fees: float,
    total_slippage: float,
    total_funding: float,
    total_turnover: float,
    n_trades: int,
    *,
    anchor_timestamp_ms: int | None = None,
) -> dict[str, Any]:
    m = compute_equity_metrics(
        equity_points,
        initial_equity=initial_equity,
        anchor_timestamp_ms=anchor_timestamp_ms,
        nominal_step_hours=float(period_hours),
        drawdown_basis="WEEKLY_REBALANCE_SAMPLED" if period_hours >= 168 else "REBALANCE_SAMPLED",
        n_trades=n_trades,
    )
    return {
        **m,
        "total_fees_usdt": round(total_fees, 4),
        "total_slippage_usdt": round(total_slippage, 4),
        "total_funding_usdt": round(total_funding, 4),
        "total_turnover": round(total_turnover, 4),
        "n_trades": n_trades,
    }


def run_cs_l1_study(
    hourly: Mapping[str, OHLCVSeries],
    params: Mapping[str, Any],
    *,
    min_ts: Mapping[str, np.ndarray] | None = None,
    min_open: Mapping[str, np.ndarray] | None = None,
) -> dict[str, Any]:
    """Run L1 factor statistics using canonical cs_mapt_l1 (returns FACTOR_STATISTICS_ONLY)."""
    enabled = [str(f) for f in (params.get("cs.factors.enabled") or ["F1", "F2", "F3", "F5", "F6", "F7", "F8"]) if str(f) != "F4"]
    horizons = tuple(int(h) for h in (params.get("cs.l1_horizons_h") or [24, 72, 168]))
    start_ms = _iso_to_ms(str(params.get("window.start_utc")))
    end_ms = min(_iso_to_ms(str(params.get("window.end_utc"))), _iso_to_ms(HOLDOUT_CUTOFF_UTC))
    # Build decision days from common hourly timestamp grid
    all_ts = sorted({int(t) for s in hourly.values() for t in s.ts if start_ms <= int(t) < end_ms})
    if len(all_ts) < 24 * 20:
        return {"status": "BLOCKED_INSUFFICIENT_HISTORY", "mode": "L1", "authorizes_orders": False}
    first_ts = all_ts[0] + 6 * DAY_MS
    last_ts = all_ts[-1] - max(horizons) * HOUR_MS
    decision_days = list(range(first_ts, max(first_ts, last_ts), DAY_MS))
    if len(decision_days) < 8:
        return {"status": "BLOCKED_INSUFFICIENT_DECISION_DAYS", "mode": "L1", "authorizes_orders": False}
    frames = build_causal_frames(hourly, decision_days)
    if min_ts is None or min_open is None:
        min_ts = {sym: s.ts + 120_000 for sym, s in hourly.items()}
        min_open = {sym: s.open for sym, s in hourly.items()}
    labels = build_forward_labels(frames, min_ts, min_open, horizons_h=horizons, evaluated_at_ms=all_ts[-1] + HOUR_MS)
    mid = decision_days[len(decision_days) // 2]
    folds = [
        FoldSpec("train", decision_days[0], mid),
        FoldSpec("eval", mid, decision_days[-1] + DAY_MS),
    ]
    report = evaluate_l1_study(
        frames,
        labels,
        factors=tuple(enabled),
        horizons_h=horizons,
        primary_horizon_h=168 if 168 in horizons else horizons[-1],
        folds=folds,
        evaluated_at_ms=all_ts[-1] + HOUR_MS,
        block_days=4,
        draws=2000,
    )
    return {
        "strategy_id": "CS-MAPT-CS",
        "mode": "L1",
        "truth_tier": "RESEARCH_ONLY",
        "result_label": "FACTOR_STATISTICS_ONLY",
        "status": "DONE",
        "authorizes_orders": False,
        "live_eligible": False,
        "l1_report": report,
        "summary": {
            "mode": "L1",
            "factors_evaluated": len(enabled),
            "decision_days": len(decision_days),
            "horizons_h": list(horizons),
            "economic_claims_permitted": False,
        },
    }


def _classify_exogenous_regime(
    btc_series: OHLCVSeries | None,
    btc_idx: int | None,
) -> tuple[str, str]:
    """Strictly causal exogenous BTC market regime classification (zero strategy-return peeking)."""
    if btc_series is None or btc_idx is None or btc_idx < 24 * 30 or btc_idx >= len(btc_series.close):
        return "UNKNOWN", "UNKNOWN"
    c = btc_series.close
    # 30d realized hourly volatility (annualized)
    lr30 = np.diff(np.log(np.maximum(c[btc_idx - 24 * 30 : btc_idx + 1], 1e-12)))
    ann_vol = float(np.std(lr30, ddof=1) * math.sqrt(8760.0)) if len(lr30) >= 24 else 0.0
    vol_regime = "HIGH_VOL" if ann_vol >= 0.60 else "LOW_VOL"
    # 90d trend & SMA (fallback to available >= 30d when near start of history)
    win = min(btc_idx, 24 * 90)
    ret90 = float(c[btc_idx] / max(c[btc_idx - win], 1e-12) - 1.0)
    sma90 = float(np.mean(c[btc_idx - win : btc_idx + 1]))
    if ret90 > 0.20 and float(c[btc_idx]) > sma90:
        trend_regime = "TREND_BULL"
    elif ret90 < -0.20 and float(c[btc_idx]) < sma90:
        trend_regime = "TREND_BEAR"
    else:
        trend_regime = "RANGE_CHOP"
    return trend_regime, vol_regime


def _summarize_regime_buckets(step_rows: Sequence[Mapping[str, Any]], key: str, period_hours: int) -> dict[str, Any]:
    buckets: dict[str, list[float]] = {}
    for row in step_rows:
        lbl = str(row.get(key) or "UNKNOWN")
        buckets.setdefault(lbl, []).append(float(row["step_ret"]))
    ppy = 8760.0 / max(1.0, float(period_hours))
    out: dict[str, Any] = {}
    for lbl in sorted(buckets):
        arr = np.asarray(buckets[lbl], dtype=np.float64)
        comp = float(np.prod(1.0 + arr) - 1.0)
        mu = float(np.mean(arr))
        sd = float(np.std(arr, ddof=1)) if len(arr) >= 2 else 0.0
        sr = round((mu / sd) * math.sqrt(ppy), 4) if sd > 1e-12 else None
        out[lbl] = {
            "n_periods": int(len(arr)),
            "win_periods": int(np.sum(arr > 0.0)),
            "compound_return": round(comp, 6),
            "sharpe": sr,
        }
    return out


def run_cs_l2_backtest(
    hourly: Mapping[str, OHLCVSeries],
    params: Mapping[str, Any],
    *,
    funding_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_mark_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_mark_source_by_symbol: Mapping[str, Mapping[int, str]] | None = None,
    funding_gap_slots: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    approved_funding_proxy_rate: float | None = None,
    pit_membership_by_ts: Mapping[int, Sequence[str]] | None = None,
    delist_exit_penalty_bps: float = 0.0,
    disable_hwm_drawdown_controls: bool = False,
    exogenous_bear_leverage_mult: float = 1.0,
) -> dict[str, Any]:
    """Run causal parameterized CS-MAPT-CS L2 hypothetical-cost backtest.

    No silent zero-filling of funding: if ``funding_mode == 'OBSERVED_OR_BLOCK'`` and
    ``funding_by_symbol`` is absent, returns ``BLOCKED_MISSING_FUNDING_OBSERVATIONS``.

    Optional PIT & risk-hypothesis extensions (default off; 100% backward compatible):
      - ``pit_membership_by_ts``: maps rebalance ``t_dec`` (ms) -> causal PIT eligible symbols.
        Independently separated from *tradability* (closed bar at ``t_dec`` + warmup + finite factor).
      - ``delist_exit_penalty_bps``: candidate stress assumption applied ONLY when a held symbol
        halts/delists mid-period (strictly labeled ``CANDIDATE_STRESS_ASSUMPTION_NOT_OBSERVED_EXECUTION``;
        never peeks at future delisting timestamps to pre-close early).
      - ``disable_hwm_drawdown_controls``: disables global HWM soft/hard stops to evaluate constant
        low-leverage hypotheses without HWM path dependence.
      - ``exogenous_bear_leverage_mult``: scales target gross leverage during causal exogenous BTC
        ``TREND_BEAR`` weeks (e.g., ``0.5`` for single-factor bear-regime de-risking hypothesis).
    """
    funding_mode = str(params.get("cost.funding_mode") or "OBSERVED_OR_BLOCK")
    if funding_by_symbol is None:
        if funding_mode == "OBSERVED_OR_BLOCK":
            return {
                "strategy_id": "CS-MAPT-CS",
                "mode": "L2",
                "status": "BLOCKED_MISSING_FUNDING_OBSERVATIONS",
                "reason": "缺少已观测资金费记录，OBSERVED_OR_BLOCK 模式严禁静默补零",
                "authorizes_orders": False,
                "live_eligible": False,
            }
        if approved_funding_proxy_rate is None:
            return {
                "strategy_id": "CS-MAPT-CS",
                "mode": "L2",
                "status": "BLOCKED_MISSING_FUNDING_PROXY_CONTRACT",
                "reason": "L2_CONTRACT_PROXY 模式需获准授权清单中的显式代理利率",
                "authorizes_orders": False,
                "live_eligible": False,
            }

    pool = str(params.get("universe.pool") or "fixed_20")
    pit_mode = pit_membership_by_ts is not None
    if pit_mode:
        # In PIT mode, keep all loaded symbols available; per-step causal membership is enforced at t_dec
        active_hourly = {s: hourly[s] for s in sorted(hourly)}
    else:
        allowed_syms = list(FIXED_20_UNIVERSE[:12] if pool == "top12_liquid" else FIXED_20_UNIVERSE)
        active_hourly = {s: hourly[s] for s in sorted(hourly) if (s in allowed_syms or len(hourly) <= 20)}
    if not active_hourly:
        return {"strategy_id": "CS-MAPT-CS", "mode": "L2", "status": "BLOCKED_EMPTY_UNIVERSE", "authorizes_orders": False}

    start_ms = _iso_to_ms(str(params.get("window.start_utc")))
    end_ms = min(_iso_to_ms(str(params.get("window.end_utc"))), _iso_to_ms(HOLDOUT_CUTOFF_UTC))
    reb_h = int(params.get("cs.rebalance_hours", 168))
    init_eq = float(params.get("capital.initial_usdt", 100000.0))
    taker_bps, slip_bps = _effective_cost_bps(params)
    dd_soft = float(params.get("risk.drawdown_soft_pct", 0.08))
    dd_hard = float(params.get("risk.drawdown_hard_pct", 0.15))

    # Build aligned sorted hourly timeline
    ts_union = sorted({int(t) for s in active_hourly.values() for t in s.ts if start_ms <= int(t) < end_ms})
    if len(ts_union) < 48:
        return {"strategy_id": "CS-MAPT-CS", "mode": "L2", "status": "BLOCKED_INSUFFICIENT_BARS", "authorizes_orders": False}

    index_maps = {sym: {int(t): idx for idx, t in enumerate(s.ts)} for sym, s in active_hourly.items()}
    warmup_h = max(
        int(params.get("cs.factors.f1_window_days", 60)) * 24,
        int(params.get("cs.factors.f5_beta_window_days", 30)) * 24,
        int(params.get("cs.factors.f6_rvol_window_days", 20)) * 24,
        48,
    )
    # Use available warmup bounded by half of synthetic series when running compact fixtures
    eff_start_idx = min(warmup_h, max(24, len(ts_union) // 4))
    rebalance_indices = list(range(eff_start_idx, len(ts_union) - 1, reb_h))
    if len(rebalance_indices) < 2:
        rebalance_indices = list(range(eff_start_idx, len(ts_union) - 1, max(1, (len(ts_union) - eff_start_idx - 1) // 4)))

    equity = init_eq
    peak_equity = init_eq
    weights: dict[str, float] = {}
    anchor_ts_ms = ts_union[rebalance_indices[0]]
    equity_curve: list[dict[str, Any]] = [{
        "timestamp_ms": anchor_ts_ms,
        "timestamp_utc": _ms_to_iso(anchor_ts_ms),
        "equity": round(init_eq, 2),
        "drawdown": 0.0,
        "gross_exposure": 0.0,
        "n_positions": 0,
        "dd_state": "ANCHOR",
    }]
    trades: list[dict[str, Any]] = []
    symbol_pnl: dict[str, float] = {}
    factor_pnl_usdt: dict[str, float] = {}
    factor_alignment_acc: dict[str, float] = {}
    total_fees = 0.0
    total_slip = 0.0
    total_funding = 0.0
    total_turnover = 0.0
    halted_periods = 0
    observed_funding_events = 0
    proxy_funding_events = 0
    observed_mark_price_events = 0
    observed_settlement_mark_events = 0
    mark_kline_1h_proxy_events = 0
    fallback_price_events = 0
    regime_step_rows: list[dict[str, Any]] = []
    delisting_events: list[dict[str, Any]] = []
    archive_gap_mtm_events: list[dict[str, Any]] = []
    carried_gap_state: dict[str, dict[str, Any]] = {}
    unrecoverable_halt_count = 0
    pit_membership_sizes: list[int] = []
    pit_tradable_sizes: list[int] = []
    delist_penalty_bps_eff = max(0.0, float(delist_exit_penalty_bps))
    bear_mult_eff = max(0.0, min(1.0, float(exogenous_bear_leverage_mult)))
    pit_sorted_keys = sorted(pit_membership_by_ts) if pit_membership_by_ts is not None else []
    available_observed_events = sum(
        sum(1 for tf in sym_rates if start_ms <= tf < end_ms)
        for sym_rates in (funding_by_symbol or {}).values()
    )

    def _resolve_pit_members_at(ts_ms: int) -> set[str] | None:
        if pit_membership_by_ts is None:
            return None
        if ts_ms in pit_membership_by_ts:
            return set(pit_membership_by_ts[ts_ms])
        # Strictly causal: latest PIT snapshot timestamp <= ts_ms
        chosen: int | None = None
        for k in pit_sorted_keys:
            if k <= ts_ms:
                chosen = k
            else:
                break
        return set(pit_membership_by_ts[chosen]) if chosen is not None else set()

    for step_i, bar_pos in enumerate(rebalance_indices):
        t_dec = ts_union[bar_pos]
        t_next = ts_union[rebalance_indices[step_i + 1]] if step_i + 1 < len(rebalance_indices) else ts_union[-1]
        idx_at_all = {sym: index_maps[sym][t_dec] for sym in active_hourly if t_dec in index_maps[sym]}

        # Independent separation of PIT pool membership vs tradability (bar closed + warmup)
        pit_members = _resolve_pit_members_at(t_dec)
        if pit_members is not None:
            pit_membership_sizes.append(len(pit_members))
            idx_at = {sym: idx_at_all[sym] for sym in sorted(pit_members) if sym in idx_at_all}
            pit_tradable_sizes.append(len(idx_at))
            # Always keep BTCUSDT available for causal exogenous benchmark/F5 calculation (never forces BTC into pool)
            factor_idx_map = dict(idx_at)
            if "BTCUSDT" in idx_at_all and "BTCUSDT" not in factor_idx_map:
                factor_idx_map["BTCUSDT"] = idx_at_all["BTCUSDT"]
        else:
            idx_at = idx_at_all
            factor_idx_map = idx_at

        # Compute causal factors and target weights (restrict scores strictly to eligible pool members!)
        z_fac = compute_parameterized_factors(
            active_hourly, factor_idx_map, params, funding_by_symbol=funding_by_symbol,
        )
        if pit_members is not None:
            z_fac_pool: dict[str, dict[str, float]] = {
                fk: {s: v for s, v in fmap.items() if s in pit_members}
                for fk, fmap in z_fac.items()
            }
        else:
            z_fac_pool = z_fac
        scores, contribs = combine_custom_factors(z_fac_pool, params)
        # Filter prior weights for retention band so symbols that left PIT pool cannot be retained
        prior_eligible_w = (
            {s: w for s, w in weights.items() if s in pit_members and s in idx_at}
            if pit_members is not None
            else weights
        )
        target_w = build_variant_weights(scores, z_fac_pool.get("_vol", {}), prior_eligible_w, params)

        # Causal exogenous BTC regime (computed at t_dec before trading)
        trend_reg_dec, vol_reg_dec = _classify_exogenous_regime(active_hourly.get("BTCUSDT"), idx_at_all.get("BTCUSDT"))
        if bear_mult_eff < 1.0 and trend_reg_dec == "TREND_BEAR":
            target_w = {s: w * bear_mult_eff for s, w in target_w.items()}

        # Drawdown controls (optional bypass for constant-low-leverage hypothesis testing)
        dd_now = (peak_equity - equity) / max(peak_equity, 1e-9)
        dd_state = "NORMAL"
        if not disable_hwm_drawdown_controls:
            if dd_now >= dd_hard:
                target_w = {}
                dd_state = "HARD_STOP"
                halted_periods += 1
            elif dd_now >= dd_soft:
                target_w = {s: w * 0.5 for s, w in target_w.items()}
                dd_state = "SOFT_DERISK"
        elif bear_mult_eff < 1.0 and trend_reg_dec == "TREND_BEAR":
            dd_state = "BEAR_SCALED"

        # Strictly causal carry for symbols frozen by a short archive bar gap at t_dec:
        # if still missing a bar at t_dec, position cannot be traded (no phantom px=0.0 fill);
        # once a bar resumes at t_dec, release carried state for normal rebalancing.
        for cg_sym in list(carried_gap_state):
            if cg_sym not in idx_at_all:
                target_w[cg_sym] = weights.get(cg_sym, float(carried_gap_state[cg_sym]["weight"]))
            else:
                carried_gap_state.pop(cg_sym, None)

        # Turnover and execution costs at t_dec -> next open proxy
        all_syms = sorted(set(weights) | set(target_w))
        step_turnover = 0.0
        step_fee = 0.0
        step_slip = 0.0
        for sym in all_syms:
            dw = target_w.get(sym, 0.0) - weights.get(sym, 0.0)
            if abs(dw) < 1e-5:
                continue
            notional = abs(dw) * equity
            fee = notional * (taker_bps / 10_000.0)
            slip = notional * (slip_bps / 10_000.0)
            step_turnover += abs(dw)
            step_fee += fee
            step_slip += slip
            px = float(active_hourly[sym].close[idx_at_all[sym]]) if sym in idx_at_all else 0.0
            reason = dd_state if dd_state != "NORMAL" else (
                "PIT_POOL_EXIT" if (pit_members is not None and sym not in pit_members and target_w.get(sym, 0.0) == 0.0) else "REBALANCE"
            )
            trades.append({
                "timestamp_ms": t_dec,
                "timestamp_utc": _ms_to_iso(t_dec),
                "symbol": sym,
                "side": "BUY" if dw > 0 else "SELL",
                "delta_weight": round(dw, 5),
                "target_weight": round(target_w.get(sym, 0.0), 5),
                "notional_usdt": round(notional, 2),
                "price": round(px, 6),
                "fee_usdt": round(fee, 4),
                "slippage_usdt": round(slip, 4),
                "reason": reason,
            })

        # Period PnL from t_dec to t_next (strictly causal separation of short archive gaps vs genuine delist/halt)
        period_gross = 0.0
        period_fund = 0.0
        post_period_weights: dict[str, float] = dict(target_w)
        next_pit_members = _resolve_pit_members_at(t_next) if pit_members is not None else None
        for sym, w in target_w.items():
            if sym in carried_gap_state:
                cg = carried_gap_state[sym]
                p0 = float(cg["last_px"])
                t_prev_obs = int(cg["last_ts_ms"])
                signed_qty = float(cg["signed_qty"])
            else:
                if sym not in idx_at_all:
                    continue
                p0 = float(active_hourly[sym].close[idx_at_all[sym]])
                if p0 <= 0:
                    continue
                t_prev_obs = t_dec
                signed_qty = (w * equity) / p0
            if t_next in index_maps[sym]:
                p1 = float(active_hourly[sym].close[index_maps[sym][t_next]])
                t_settle_end = t_next
                carried_gap_state.pop(sym, None)
            else:
                # Causal check strictly using bars in (t_prev_obs, t_next) and causal PIT membership at t_next
                s_ts = active_hourly[sym].ts
                s_cl = active_hourly[sym].close
                in_win = np.where((s_ts > t_prev_obs) & (s_ts < t_next))[0]
                if len(in_win) > 0:
                    last_i = int(in_win[-1])
                    p1 = float(s_cl[last_i])
                    t_settle_end = int(s_ts[last_i])
                    gap_hours = (t_next - t_settle_end) / float(HOUR_MS)
                else:
                    p1 = p0
                    t_settle_end = t_prev_obs
                    gap_hours = (t_next - t_prev_obs) / float(HOUR_MS)

                # Short archive bar gap (e.g., 2022-04-01/02 48h Binance Vision altcoin archive gap) while
                # contract remains causally alive in PIT pool at t_next -> MTM carry without false delist penalty!
                # If no bars appear in the following window either, gap_hours exceeds 72h and causally settles as delisted.
                is_short_archive_gap = (
                    len(in_win) > 0
                    and gap_hours <= 72.0
                    and (next_pit_members is not None and sym in next_pit_members)
                )
                if is_short_archive_gap:
                    prev_cg = carried_gap_state.get(sym)
                    carried_gap_state[sym] = {
                        "last_px": p1,
                        "last_ts_ms": t_settle_end,
                        "signed_qty": signed_qty,
                        "weight": w,
                        "entry_ts_ms": int(prev_cg["entry_ts_ms"]) if prev_cg is not None else t_dec,
                        "entry_price": float(prev_cg["entry_price"]) if prev_cg is not None else p0,
                        "cumulative_pnl": (float(prev_cg["cumulative_pnl"]) if prev_cg is not None else 0.0)
                        + signed_qty * (p1 - p0),
                    }
                    archive_gap_mtm_events.append({
                        "symbol": sym,
                        "entry_ts_ms": t_dec,
                        "last_observed_ts_ms": t_settle_end,
                        "rebalance_ts_ms": t_next,
                        "gap_hours": round(gap_hours, 2),
                        "mtm_price": round(p1, 6),
                        "weight": round(w, 5),
                        "handling": "ARCHIVE_GAP_MTM_LAST_OBSERVED_BAR_NO_DELIST_PENALTY",
                    })
                else:
                    # Genuine delisting or multi-day halt (>72h or dropped from causal PIT membership at t_next).
                    # Explicitly marked as ex-post last-observed-bar L2 proxy (NOT claimed as executable fill).
                    cg_old = carried_gap_state.pop(sym, None)
                    if len(in_win) > 0 or cg_old is not None:
                        exit_reason = "DELIST_OR_HALT_LAST_OBSERVED_BAR"
                        exec_semantics = "EX_POST_LAST_OBSERVED_BAR_PROXY_NOT_EXECUTABLE_FILL"
                        unrec_note = None
                    else:
                        exit_reason = "UNRECOVERABLE_HALT_ZERO_BARS"
                        exec_semantics = "UNRECOVERABLE_ZERO_BARS_CARRY_ENTRY_PRICE_ASSUMPTION"
                        unrec_note = "ZERO_FOLLOWUP_BARS_IN_HOLDING_WINDOW_ENTRY_PRICE_CARRIED"
                        unrecoverable_halt_count += 1
                    orig_entry_ts = int(cg_old["entry_ts_ms"]) if cg_old is not None else t_dec
                    orig_entry_px = float(cg_old["entry_price"]) if cg_old is not None else p0
                    total_realized_pnl = (
                        float(cg_old["cumulative_pnl"]) if cg_old is not None else 0.0
                    ) + signed_qty * (p1 - p0)
                    close_notional = abs(signed_qty * p1)
                    close_fee = close_notional * (taker_bps / 10_000.0)
                    close_slip = close_notional * ((slip_bps + delist_penalty_bps_eff) / 10_000.0)
                    step_fee += close_fee
                    step_slip += close_slip
                    step_turnover += abs(w)
                    post_period_weights.pop(sym, None)
                    delisting_events.append({
                        "symbol": sym,
                        "entry_ts_ms": orig_entry_ts,
                        "last_observed_ts_ms": t_settle_end,
                        "rebalance_ts_ms": t_next,
                        "gap_hours_before_rebalance": round(gap_hours, 2),
                        "entry_price": round(orig_entry_px, 6),
                        "settlement_price": round(p1, 6),
                        "weight": round(w, 5),
                        "realized_price_pnl_usdt": round(total_realized_pnl, 4),
                        "exit_fee_usdt": round(close_fee, 4),
                        "exit_slippage_and_penalty_usdt": round(close_slip, 4),
                        "delist_exit_penalty_bps": delist_penalty_bps_eff,
                        "penalty_label": "CANDIDATE_STRESS_ASSUMPTION_NOT_OBSERVED_EXECUTION",
                        "execution_semantics": exec_semantics,
                        "settlement_evidence_tier": "L2_ARCHIVE_PROXY",
                        "unrecoverable_price_assumption": unrec_note,
                        "exit_reason": exit_reason,
                    })
                    trades.append({
                        "timestamp_ms": t_settle_end,
                        "timestamp_utc": _ms_to_iso(t_settle_end),
                        "symbol": sym,
                        "side": "SELL" if w > 0 else "BUY",
                        "delta_weight": round(-w, 5),
                        "target_weight": 0.0,
                        "notional_usdt": round(close_notional, 2),
                        "price": round(p1, 6),
                        "fee_usdt": round(close_fee, 4),
                        "slippage_usdt": round(close_slip, 4),
                        "reason": exit_reason,
                    })

            pnl = signed_qty * (p1 - p0)
            period_gross += pnl
            symbol_pnl[sym] = symbol_pnl.get(sym, 0.0) + pnl
            sym_contribs = contribs.get(sym, {})
            abs_score_sum = sum(abs(v) for v in sym_contribs.values())
            for fname, fval in sym_contribs.items():
                if abs_score_sum > 1e-12:
                    factor_pnl_usdt[fname] = factor_pnl_usdt.get(fname, 0.0) + pnl * (abs(fval) / abs_score_sum)
                factor_alignment_acc[fname] = factor_alignment_acc.get(fname, 0.0) + math.copysign(1.0, fval * w) if (fval != 0.0 and w != 0.0) else factor_alignment_acc.get(fname, 0.0)
            # Per-event funding cashflow over (t_prev_obs, t_settle_end] using pre-settlement qty * settlement mark price
            if t_settle_end > t_prev_obs:
                fund_cf, _ev_list, obs_c, prx_c, obs_mk_c, fb_px_c, fund_blocker = resolve_funding_cashflow_events(
                    sym, t_prev_obs, t_settle_end,
                    signed_qty=signed_qty,
                    fallback_px=p0,
                    funding_by_symbol=funding_by_symbol,
                    funding_mark_by_symbol=funding_mark_by_symbol,
                    funding_gap_slots=funding_gap_slots,
                    funding_mode=funding_mode,
                    approved_funding_proxy_rate=approved_funding_proxy_rate,
                    strategy_id="CS-MAPT-CS",
                    price_series=active_hourly[sym],
                )
                if fund_blocker is not None:
                    return fund_blocker
                observed_funding_events += obs_c
                proxy_funding_events += prx_c
                observed_mark_price_events += obs_mk_c
                fallback_price_events += fb_px_c
                if funding_mark_source_by_symbol is not None:
                    sym_msrc = funding_mark_source_by_symbol.get(sym) or {}
                    for ev_ts, _ in _ev_list:
                        src_tag = sym_msrc.get(ev_ts)
                        if src_tag == "OBSERVED_SETTLEMENT_MARK":
                            observed_settlement_mark_events += 1
                        elif src_tag == "MARK_KLINE_1H_CAUSAL_PROXY":
                            mark_kline_1h_proxy_events += 1
                else:
                    observed_settlement_mark_events += obs_mk_c
                period_fund += fund_cf

        eq_before_step = equity
        equity = max(1.0, equity + period_gross + period_fund - step_fee - step_slip)
        peak_equity = max(peak_equity, equity)
        total_fees += step_fee
        total_slip += step_slip
        total_funding += period_fund
        total_turnover += step_turnover
        weights = post_period_weights
        trend_reg, vol_reg = trend_reg_dec, vol_reg_dec
        step_yr = datetime.fromtimestamp(t_next / 1000.0, tz=timezone.utc).strftime("%Y")
        regime_step_rows.append({
            "timestamp_ms": t_next,
            "year": step_yr,
            "trend_regime": trend_reg,
            "vol_regime": vol_reg,
            "step_ret": (equity - eq_before_step) / max(eq_before_step, 1e-9),
        })
        equity_curve.append({
            "timestamp_ms": t_next,
            "timestamp_utc": _ms_to_iso(t_next),
            "equity": round(equity, 2),
            "drawdown": round((peak_equity - equity) / max(peak_equity, 1e-9), 6),
            "gross_exposure": round(sum(abs(v) for v in weights.values()), 4),
            "n_positions": len(weights),
            "dd_state": dd_state,
            "trend_regime": trend_reg,
            "vol_regime": vol_reg,
        })

    summary = _summarize_equity_curve(
        equity_curve,
        init_eq,
        reb_h,
        total_fees,
        total_slip,
        total_funding,
        total_turnover,
        len(trades),
        anchor_timestamp_ms=anchor_ts_ms,
    )
    summary["halted_periods"] = halted_periods
    return {
        "strategy_id": "CS-MAPT-CS",
        "runner_version": (
            "cs_mapt_cs_runner/v1.3_pit_ready"
            if (pit_mode or disable_hwm_drawdown_controls or bear_mult_eff < 1.0 or delist_penalty_bps_eff > 0.0)
            else "cs_mapt_cs_runner/v1.2_multiyear"
        ),
        "mode": "L2",
        "truth_tier": "RESEARCH_ONLY",
        "result_label": "HYPOTHETICAL_COST_EXPLORATION",
        "status": "DONE",
        "authorizes_orders": False,
        "live_eligible": False,
        "summary": summary,
        "equity_curve": equity_curve,
        "trades": trades,
        "pit_audit": {
            "pit_mode_enabled": pit_mode,
            "mean_pit_members": round(sum(pit_membership_sizes) / len(pit_membership_sizes), 2) if pit_membership_sizes else None,
            "mean_tradable_members": round(sum(pit_tradable_sizes) / len(pit_tradable_sizes), 2) if pit_tradable_sizes else None,
            "delisting_events_count": len(delisting_events),
            "archive_gap_mtm_events_count": len(archive_gap_mtm_events),
            "unrecoverable_halt_count": unrecoverable_halt_count,
            "has_unrecoverable_halt": unrecoverable_halt_count > 0,
            "delisting_events": delisting_events,
            "archive_gap_mtm_events": archive_gap_mtm_events,
            "delist_exit_penalty_bps": delist_penalty_bps_eff,
            "delist_penalty_label": "CANDIDATE_STRESS_ASSUMPTION_NOT_OBSERVED_EXECUTION",
            "delist_execution_semantics": "EX_POST_LAST_OBSERVED_BAR_PROXY_NOT_EXECUTABLE_FILL",
            "hwm_drawdown_controls_enabled": not disable_hwm_drawdown_controls,
            "exogenous_bear_leverage_mult": bear_mult_eff,
        },
        "attribution": {
            "by_symbol": {k: round(v, 4) for k, v in sorted(symbol_pnl.items(), key=lambda kv: -abs(kv[1]))},
            "by_factor": {k: round(v, 4) for k, v in sorted(factor_pnl_usdt.items())},
            "by_factor_unit": "USD_PROPORTIONAL_GROSS_PNL",
            "by_factor_semantic_note": "Accounting allocation of gross price PnL proportional to |w_f*z_f|; NOT independent factor alpha contribution.",
            "by_factor_alignment_score": {k: round(v, 2) for k, v in sorted(factor_alignment_acc.items())},
            "cost_breakdown": {
                "fees_usdt": round(total_fees, 4),
                "slippage_usdt": round(total_slip, 4),
                "funding_usdt": round(total_funding, 4),
            },
            "by_exogenous_trend_regime": _summarize_regime_buckets(regime_step_rows, "trend_regime", reb_h),
            "by_exogenous_vol_regime": _summarize_regime_buckets(regime_step_rows, "vol_regime", reb_h),
            "by_calendar_year": _summarize_regime_buckets(regime_step_rows, "year", reb_h),
        },
        "final_weights": {k: round(v, 5) for k, v in sorted(weights.items())},
        "funding_audit": {
            "funding_mode": funding_mode,
            "settlement_method": "PER_EVENT_PRE_SETTLEMENT_QTY_X_MARK_PRICE",
            "available_observed_events_in_window": available_observed_events,
            "observed_events_applied": observed_funding_events,
            "proxy_events_applied": proxy_funding_events,
            "observed_mark_price_events": observed_mark_price_events,
            "observed_settlement_mark_events": observed_settlement_mark_events,
            "mark_kline_1h_causal_proxy_events": mark_kline_1h_proxy_events,
            "fallback_price_events": fallback_price_events,
            "proxy_rate_8h": approved_funding_proxy_rate if funding_mode == "L2_CONTRACT_PROXY" else None,
        },
    }


def run_cs_spec(
    hourly: Mapping[str, OHLCVSeries],
    spec: Mapping[str, Any],
    *,
    funding_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_mark_by_symbol: Mapping[str, Mapping[int, float]] | None = None,
    funding_mark_source_by_symbol: Mapping[str, Mapping[int, str]] | None = None,
    funding_gap_slots: Mapping[str, Sequence[Mapping[str, Any]]] | None = None,
    approved_funding_proxy_rate: float | None = None,
) -> dict[str, Any]:
    """Dispatch single-config or sensitivity-grid CS-MAPT-CS run."""
    mode = str(spec.get("mode") or "L2")
    params = dict(spec.get("params") or {})
    validation = validate_strategy_params("CS-MAPT-CS", mode, params)
    if not validation["executable"]:
        return {
            "strategy_id": "CS-MAPT-CS",
            "mode": mode,
            "status": "BLOCKED",
            "errors": validation["errors"],
            "blockers": validation["blockers"],
            "authorizes_orders": False,
            "live_eligible": False,
        }
    grid_points = list(spec.get("sensitivity_grid") or [])
    if mode == "L1":
        res = run_cs_l1_study(hourly, validation["canonical_params"])
        res["disclosures"] = validation["disclosures"]
        return res
    base = run_cs_l2_backtest(
        hourly,
        validation["canonical_params"],
        funding_by_symbol=funding_by_symbol,
        funding_mark_by_symbol=funding_mark_by_symbol,
        funding_mark_source_by_symbol=funding_mark_source_by_symbol,
        funding_gap_slots=funding_gap_slots,
        approved_funding_proxy_rate=approved_funding_proxy_rate,
    )
    base["disclosures"] = validation["disclosures"]
    if grid_points and base.get("status") == "DONE":
        grid_results: list[dict[str, Any]] = []
        for pt in grid_points:
            pt_params = {**validation["canonical_params"], **pt}
            pt_res = run_cs_l2_backtest(
                hourly,
                pt_params,
                funding_by_symbol=funding_by_symbol,
                funding_mark_by_symbol=funding_mark_by_symbol,
                funding_mark_source_by_symbol=funding_mark_source_by_symbol,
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
