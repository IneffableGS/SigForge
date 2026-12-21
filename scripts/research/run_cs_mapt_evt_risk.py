"""One-shot governed runner for CS-MAPT-NEXT-EVT-RISK-01 (L1_RISK_CALIBRATION_ONLY).

Evaluates R00 (fixed stress budget), R02 (rolling empirical historical ES), and
R03 (directional EWMA-EVT-GPD + multi-horizon FHS joint scenarios) on strictly
causal linear-contract simple returns. Research-only: never authorizes orders,
certification, or L2/L3 promotion.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from collections.abc import Mapping, Sequence
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
from scipy.stats import chi2

from sigforge.application.research_records import claim, spec_sha256
from sigforge.indicators.series import DAY_MS
from sigforge.layer2_factor.cs_mapt_l1 import resample_minutes_to_hourly
from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord, append_exploration
from sigforge.layer7_evolution.research.tail_risk import (
    HOUR_MS,
    RiskEstimate,
    TailRiskConfig,
    TailRiskEngine,
    TailStatus,
    _fit_tail,
    gpd_var_es,
    valid_hourly_estimate,
)
from sigforge.layer7_evolution.research.tail_scenarios import (
    TailObservation,
    calibrate_tail,
    empirical_var_es,
    historical_scenarios,
)
from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

EXPERIMENT_ID = "CS-MAPT-NEXT-EVT-RISK-01"
SPEC_SHA = "39512f1dda4c8e4f68c73f895cbf7cf7e1d61fa7059ce163acbe6df013e62d72"
MINUTES_SHA = "675bbc99d02ec38e27f0d3b1f18af74f93767f84c6fb66bac5ef7777a35c657c"
NEXT_SPECS_REL = Path("config/research/cs_mapt_next_round_specs.json")
GRANT_REL = Path("docs/governance/cs_mapt_evt_risk_owner.json")
CLAIM_REL = Path("research/cs_mapt_evt_risk/attempt")
ALPHAS = (0.975, 0.99)
SIDES = (1, -1)
JOINT_HORIZONS_H = (4, 12, 24, 72, 168)
R00_STRESS_LOSS = 0.10


def _sha256_file(path: Path) -> str:
    with path.open("rb") as fh:
        return hashlib.file_digest(fh, "sha256").hexdigest()


def _kupiec_pof(hits: np.ndarray, alpha: float) -> dict[str, float | int | None]:
    """Unconditional coverage Kupiec likelihood-ratio test (1 df)."""
    n = int(len(hits))
    x = int(np.sum(hits))
    p0 = 1.0 - alpha
    if n == 0:
        return {"n": 0, "hits": 0, "rate": None, "lr_pof": None, "p_value": None}
    phat = x / n
    ll0 = (x * math.log(p0) if x > 0 else 0.0) + ((n - x) * math.log(1.0 - p0) if x < n else 0.0)
    ll1 = (x * math.log(phat) if x > 0 else 0.0) + ((n - x) * math.log(1.0 - phat) if x < n else 0.0)
    lr = max(0.0, 2.0 * (ll1 - ll0))
    return {"n": n, "hits": x, "rate": phat, "lr_pof": lr, "p_value": float(chi2.sf(lr, df=1))}


def _christoffersen_ind(hits: np.ndarray) -> dict[str, float | int | None]:
    """First-order Markov exceedance independence test (Christoffersen 1998, 1 df)."""
    h = np.asarray(hits, dtype=np.int64)
    if len(h) < 2:
        return {"n00": 0, "n01": 0, "n10": 0, "n11": 0, "lr_ind": None, "p_value": None}
    n00 = int(np.sum((h[:-1] == 0) & (h[1:] == 0)))
    n01 = int(np.sum((h[:-1] == 0) & (h[1:] == 1)))
    n10 = int(np.sum((h[:-1] == 1) & (h[1:] == 0)))
    n11 = int(np.sum((h[:-1] == 1) & (h[1:] == 1)))
    if (n00 + n01) == 0 or (n10 + n11) == 0 or (n01 + n11) == 0 or (n00 + n10) == 0:
        return {"n00": n00, "n01": n01, "n10": n10, "n11": n11, "lr_ind": 0.0, "p_value": 1.0}
    pi0 = n01 / (n00 + n01)
    pi1 = n11 / (n10 + n11)
    pi = (n01 + n11) / (n00 + n01 + n10 + n11)

    def _term(cnt: int, prob: float) -> float:
        return cnt * math.log(prob) if cnt > 0 else 0.0

    ll0 = _term(n00 + n10, 1.0 - pi) + _term(n01 + n11, pi)
    ll1 = _term(n00, 1.0 - pi0) + _term(n01, pi0) + _term(n10, 1.0 - pi1) + _term(n11, pi1)
    lr = max(0.0, 2.0 * (ll1 - ll0))
    return {"n00": n00, "n01": n01, "n10": n10, "n11": n11, "lr_ind": lr, "p_value": float(chi2.sf(lr, df=1))}


def _fz0_score(losses: np.ndarray, var: np.ndarray, es: np.ndarray, alpha: float) -> dict[str, float | None]:
    """Patton-Ziegel-Chen (2019) FZ0 joint VaR-ES score (lower is better) + ES residual."""
    if len(losses) == 0:
        return {"n": 0, "mean_var": None, "mean_es": None, "mean_fz0": None, "mean_es_residual": None}
    q = 1.0 - alpha
    excess = np.maximum(losses - var, 0.0) / q
    es_res = es - var - excess
    fz0 = (excess + var) / es + np.log(es) - 1.0
    return {
        "n": int(len(losses)),
        "mean_var": float(np.mean(var)),
        "mean_es": float(np.mean(es)),
        "mean_fz0": float(np.mean(fz0)),
        "mean_es_residual": float(np.mean(es_res)),
    }


def _precompute_ewma(simple_rets: np.ndarray, cfg: TailRiskConfig) -> tuple[np.ndarray, np.ndarray]:
    """Exact bit-for-bit prefix-equivalent EWMA residuals z[init_window:] and sigma_next[i]."""
    n = len(simple_rets)
    variance = float(np.var(simple_rets[: cfg.init_window], ddof=1))
    z = np.empty(n - cfg.init_window, dtype=np.float64)
    sig_next = np.full(n, np.nan, dtype=np.float64)
    for j in range(n - cfg.init_window):
        val = float(simple_rets[cfg.init_window + j])
        if variance <= cfg.min_scale**2 or not math.isfinite(variance):
            raise ValueError("INVALID_SCALE")
        z[j] = val / math.sqrt(variance)
        variance = cfg.decay * variance + (1.0 - cfg.decay) * (val**2)
        if variance <= cfg.min_scale**2 or not math.isfinite(variance):
            raise ValueError("INVALID_SCALE")
        sig_next[cfg.init_window + j] = math.sqrt(variance)
    return z, sig_next


def _fast_estimate_at_bar(
    *,
    symbol: str,
    side: int,
    cfg: TailRiskConfig,
    data_version: str,
    close_ts_ms: np.ndarray,
    z_full: np.ndarray,
    sig_next_full: np.ndarray,
    i: int,
    fit_cache: dict[int, Any],
) -> RiskEstimate:
    """Exact equivalent of TailRiskEngine.estimate() at bar index i using precomputed EWMA."""
    n_cur = i + 1
    len_z = n_cur - cfg.init_window
    as_of = int(close_ts_ms[i])
    age = (len_z - cfg.window) % cfg.refit_interval
    anchor = n_cur - age
    fit_key = hashlib.sha256(f"{symbol}:{side}:{cfg.alpha}:{data_version}:{anchor}".encode()).hexdigest()
    fit = fit_cache.get(anchor)
    if fit is None:
        end = anchor - cfg.init_window
        fit = _fit_tail(z_full[end - cfg.window : end], side, cfg, fit_key)
        fit_cache[anchor] = fit
    data_sha = fit_key if age == 0 else hashlib.sha256(f"{fit_key}:age={age}".encode()).hexdigest()
    sigma = float(sig_next_full[i])
    out = RiskEstimate(
        status=TailStatus.STALE,
        reason="PENDING",
        symbol=symbol,
        side=side,
        as_of_ms=as_of,
        data_version=data_version,
        config=cfg,
        data_sha256=data_sha,
        data_end_ms=as_of,
        fit_end_ms=int(close_ts_ms[anchor - 1]),
        fit_asof_ms=int(close_ts_ms[anchor - 1]),
        age_bars=age,
        sigma_next=sigma,
        fit=fit,
    )
    if np.any(np.abs(z_full[len_z - age - 1 : len_z]) >= cfg.shock_z):
        return RiskEstimate(**{**out.__dict__, "status": TailStatus.HIGH_RISK_REJECT, "reason": "VOLATILITY_SHOCK"})
    if fit.status is not TailStatus.OK:
        return RiskEstimate(**{**out.__dict__, "status": fit.status, "reason": fit.reason})
    bound = 1.0 / sigma if side == 1 else None
    bounded = bound is not None and (fit.endpoint is None or fit.endpoint > bound)
    try:
        var, es = gpd_var_es(
            threshold=fit.threshold,
            beta=fit.beta,
            xi=fit.xi,
            p_u=fit.p_u,
            alpha=cfg.alpha,
            upper_bound=bound,
        )
        var, es = var * sigma, es * sigma
        if not (0.0 <= var <= es < math.inf and es > 0.0 and (side == -1 or es < 1.0)):
            raise ValueError("INFEASIBLE_LOSS")
    except (ValueError, ArithmeticError):
        return RiskEstimate(**{**out.__dict__, "status": TailStatus.HIGH_RISK_REJECT, "reason": "INFEASIBLE_LOSS"})
    return RiskEstimate(
        **{**out.__dict__, "status": TailStatus.OK, "reason": "CONDITIONAL_ESTIMATE", "bounded": bounded, "var": var, "es": es}
    )


def _evaluate_1h_symbol(
    symbol: str,
    close_ts_ms: np.ndarray,
    simple_rets: np.ndarray,
    *,
    window: int = 3000,
    init_window: int = 20,
    refit_interval: int = 24,
    alphas: Sequence[float] = ALPHAS,
    sides: Sequence[int] = SIDES,
    data_version: str = "minutes_v1",
) -> dict[str, Any]:
    """Strictly causal 1h OOS comparison of R00, R02, and R03 for one symbol."""
    n = len(simple_rets)
    start_idx = init_window + window - 1  # first bar where n_cur == init_window + window (age == 0)
    if n <= start_idx + 2:
        raise ValueError(f"INSUFFICIENT_HOURLY_SERIES:{symbol}:{n}")
    eval_indices = range(start_idx, n - 1)  # forecast at i (using 0..i inclusive), realize loss at i+1
    n_oos = len(eval_indices)
    out: dict[str, Any] = {"symbol": symbol, "n_returns": n, "n_oos_1h": n_oos, "cells": {}}
    base_cfg = TailRiskConfig(init_window=init_window, window=window, decay=0.94, refit_interval=refit_interval)
    z_full, sig_next_full = _precompute_ewma(simple_rets, base_cfg)

    for alpha in alphas:
        cfg = TailRiskConfig(
            alpha=alpha, q_u=0.92, decay=0.94, init_window=init_window,
            window=window, min_exceedances=80, refit_interval=refit_interval, screen_xi=False,
        )
        for side in sides:
            fit_cache: dict[int, Any] = {}
            r00_var, r00_es = np.full(n_oos, R00_STRESS_LOSS), np.full(n_oos, R00_STRESS_LOSS)
            r02_var, r02_es = np.empty(n_oos), np.empty(n_oos)
            r03_var, r03_es = np.full(n_oos, np.nan), np.full(n_oos, np.nan)
            r03_ok = np.zeros(n_oos, dtype=bool)
            realized = np.empty(n_oos)
            status_counts: dict[str, int] = {}
            non_ok_reasons: dict[str, int] = {}
            fit_xis: list[float] = []
            fit_betas: list[float] = []
            fit_us: list[float] = []
            fit_nu: list[int] = []
            seen_fits: set[str] = set()
            r03_obs: list[TailObservation] = []

            cached_r02: tuple[float, float] | None = None
            for step, i in enumerate(eval_indices):
                as_of = int(close_ts_ms[i])
                loss_next = float(-side * simple_rets[i + 1])
                realized[step] = loss_next

                # R02: rolling empirical historical VaR/ES on last `window` directional simple losses, refit every 24h
                if cached_r02 is None or step % refit_interval == 0:
                    hist_losses = -side * simple_rets[i - window + 1 : i + 1]
                    v_emp, e_emp = empirical_var_es(hist_losses, alpha)
                    cached_r02 = (max(v_emp, 1e-8), max(e_emp, 1e-8))
                r02_var[step], r02_es[step] = cached_r02

                # R03: exact causal EWMA-EVT-GPD (equivalent to TailRiskEngine.estimate)
                est = _fast_estimate_at_bar(
                    symbol=symbol,
                    side=side,
                    cfg=cfg,
                    data_version=data_version,
                    close_ts_ms=close_ts_ms,
                    z_full=z_full,
                    sig_next_full=sig_next_full,
                    i=i,
                    fit_cache=fit_cache,
                )
                st_name = est.status.value
                status_counts[st_name] = status_counts.get(st_name, 0) + 1
                if est.status is not TailStatus.OK:
                    rk = f"{st_name}:{est.reason}"
                    non_ok_reasons[rk] = non_ok_reasons.get(rk, 0) + 1
                if est.fit is not None and est.fit.data_sha256 not in seen_fits:
                    seen_fits.add(est.fit.data_sha256)
                    if est.fit.status is TailStatus.OK:
                        fit_xis.append(float(est.fit.xi))
                        fit_betas.append(float(est.fit.beta))
                        fit_us.append(float(est.fit.threshold))
                        fit_nu.append(int(est.fit.n_exceedances))
                if est.status is TailStatus.OK and est.var is not None and est.es is not None:
                    r03_var[step] = float(est.var)
                    r03_es[step] = float(est.es)
                    r03_ok[step] = True
                r03_obs.append(
                    TailObservation(
                        forecast=est,
                        state="ALL",
                        state_available_at_ms=as_of,
                        loss=loss_next,
                        loss_end_ms=as_of + HOUR_MS,
                        loss_available_at_ms=as_of + HOUR_MS,
                    )
                )

            # Canonical calibrate_tail on R03 (24h circular block, seed 20261218)
            cal = calibrate_tail(
                r03_obs, as_of_ms=int(close_ts_ms[-1]), step_ms=HOUR_MS,
                block_size=24, min_nonoverlap_tail=20, n_boot=2000, seed=20261218,
            )
            r03_mask = r03_ok
            non_ok_mask = ~r03_mask
            r03_refused_r02_exc_rate = (
                float(np.mean(realized[non_ok_mask] > r02_var[non_ok_mask])) if np.any(non_ok_mask) else None
            )
            # Matched-step comparison (only steps where R03 was OK so FZ0 is apples-to-apples)
            r00_matched = _fz0_score(realized[r03_mask], r00_var[r03_mask], r00_es[r03_mask], alpha)
            r02_matched = _fz0_score(realized[r03_mask], r02_var[r03_mask], r02_es[r03_mask], alpha)
            r03_matched = _fz0_score(realized[r03_mask], r03_var[r03_mask], r03_es[r03_mask], alpha)

            key = f"a{alpha}_s{side}"
            out["cells"][key] = {
                "alpha": alpha,
                "side": side,
                "r00": {
                    "kupiec": _kupiec_pof(realized > r00_var, alpha),
                    "christoffersen": _christoffersen_ind(realized > r00_var),
                    "score_all": _fz0_score(realized, r00_var, r00_es, alpha),
                    "score_matched_r03_ok": r00_matched,
                },
                "r02": {
                    "kupiec": _kupiec_pof(realized > r02_var, alpha),
                    "christoffersen": _christoffersen_ind(realized > r02_var),
                    "score_all": _fz0_score(realized, r02_var, r02_es, alpha),
                    "score_matched_r03_ok": r02_matched,
                },
                "r03": {
                    "status_counts": status_counts,
                    "non_ok_reasons": non_ok_reasons,
                    "ok_rate": float(r03_mask.mean()),
                    "non_ok_rate": float(non_ok_mask.mean()),
                    "non_ok_r02_exceedance_rate": r03_refused_r02_exc_rate,
                    "n_distinct_fits": cal.n_distinct_fits,
                    "n_successful_fits": cal.n_successful_fits,
                    "fit_success_rate": cal.fit_success_rate,
                    "xi_stats": {
                        "mean": float(np.mean(fit_xis)) if fit_xis else None,
                        "std": float(np.std(fit_xis, ddof=1)) if len(fit_xis) >= 2 else None,
                        "min": float(np.min(fit_xis)) if fit_xis else None,
                        "max": float(np.max(fit_xis)) if fit_xis else None,
                    },
                    "threshold_range": list(cal.threshold_range) if cal.threshold_range else None,
                    "mean_exceedances": float(np.mean(fit_nu)) if fit_nu else None,
                    "kupiec": _kupiec_pof(realized[r03_mask] > r03_var[r03_mask], alpha),
                    "christoffersen": _christoffersen_ind(realized[r03_mask] > r03_var[r03_mask]),
                    "score_matched_r03_ok": r03_matched,
                    "calibrate_tail": {
                        "status": cal.status,
                        "reason": cal.reason,
                        "exception_rate_ci95": list(cal.overlapping.exception_rate.ci95) if cal.overlapping.exception_rate.ci95 else None,
                        "lagged_hit_ci95": list(cal.overlapping.lagged_hit_product.ci95) if cal.overlapping.lagged_hit_product.ci95 else None,
                        "es_residual_ci95": list(cal.overlapping.es_residual.ci95) if cal.overlapping.es_residual.ci95 else None,
                        "fz0_ci95": list(cal.overlapping.fz0.ci95) if cal.overlapping.fz0.ci95 else None,
                    },
                },
                "fz0_delta_r03_minus_r02": (
                    (r03_matched["mean_fz0"] - r02_matched["mean_fz0"])
                    if (r03_matched["mean_fz0"] is not None and r02_matched["mean_fz0"] is not None)
                    else None
                ),
                "fz0_delta_r03_minus_r00": (
                    (r03_matched["mean_fz0"] - r00_matched["mean_fz0"])
                    if (r03_matched["mean_fz0"] is not None and r00_matched["mean_fz0"] is not None)
                    else None
                ),
            }
    return out


def _evaluate_joint_horizons(
    close_ts_ms: np.ndarray,
    returns_by_symbol: Mapping[str, np.ndarray],
    *,
    window: int = 3000,
    init_window: int = 20,
    alphas: Sequence[float] = ALPHAS,
    horizons_h: Sequence[int] = JOINT_HORIZONS_H,
    data_version: str = "minutes_v1",
) -> dict[str, Any]:
    """Multi-horizon equal-weight 20-asset portfolio calibration: R00 vs R02_JOINT vs R03_FHS_JOINT."""
    syms = sorted(returns_by_symbol)
    n = len(close_ts_ms)
    start_idx = init_window + window - 1
    weights_long = {s: 1.0 / len(syms) for s in syms}
    mat = np.column_stack([returns_by_symbol[s] for s in syms])  # (n, M)
    cfg = TailRiskConfig(init_window=init_window, window=window, decay=0.94)
    z_mat = np.zeros((n - init_window, len(syms)), dtype=np.float64)
    sig_next_mat = np.zeros((n, len(syms)), dtype=np.float64)
    for j, s in enumerate(syms):
        z_all, sig_all = _precompute_ewma(returns_by_symbol[s], cfg)
        z_mat[:, j] = z_all
        sig_next_mat[:, j] = sig_all

    results: dict[str, Any] = {}
    zeros = np.zeros(n, dtype=np.float64)
    log1p_mat = np.log1p(mat)
    prefix = np.vstack([np.zeros((1, len(syms))), np.cumsum(log1p_mat, axis=0)])
    w_long = np.full(len(syms), 1.0 / len(syms), dtype=np.float64)

    for h in horizons_h:
        h_ms = h * HOUR_MS
        eval_points = list(range(start_idx, n - h, h))  # strictly non-overlapping OOS windows!
        if len(eval_points) < 10:
            results[f"{h}h"] = {"status": "INSUFFICIENT_NONOVERLAP_WINDOWS", "n_nonoverlap": len(eval_points)}
            continue
        n_ep = len(eval_points)
        realized_long = np.empty(n_ep, dtype=np.float64)
        r02_v = {(sl, a): np.empty(n_ep, dtype=np.float64) for sl in ("long", "short") for a in alphas}
        r02_e = {(sl, a): np.empty(n_ep, dtype=np.float64) for sl in ("long", "short") for a in alphas}
        fhs_v = {(sl, a): np.empty(n_ep, dtype=np.float64) for sl in ("long", "short") for a in alphas}
        fhs_e = {(sl, a): np.empty(n_ep, dtype=np.float64) for sl in ("long", "short") for a in alphas}

        for k_idx, t in enumerate(eval_points):
            real_hold = np.expm1(prefix[t + h + 1] - prefix[t + 1])
            realized_long[k_idx] = float(-np.dot(w_long, real_hold))

            # R02_JOINT: canonical historical_scenarios for long losses (short losses == -long losses)
            lo = t - window + 1
            scen = historical_scenarios(
                {s: returns_by_symbol[s][lo : t + 1] for s in syms},
                weights=weights_long,
                costs=zeros[lo : t + 1],
                event_time_ms=close_ts_ms[lo : t + 1],
                available_at_ms=close_ts_ms[lo : t + 1],
                as_of_ms=int(close_ts_ms[t]),
                horizon_ms=h_ms,
                alpha=alphas[0],
                data_version=data_version,
                cost_version="L1_ZERO_COST_RISK_CALIBRATION",
                step_ms=HOUR_MS,
                retain_losses=True,
            )
            hist_long_losses = np.asarray(scen.losses, dtype=np.float64)
            hist_short_losses = -hist_long_losses
            for a in alphas:
                vl, el = empirical_var_es(hist_long_losses, a)
                vs, es = empirical_var_es(hist_short_losses, a)
                r02_v[("long", a)][k_idx], r02_e[("long", a)][k_idx] = max(vl, 1e-8), max(el, 1e-8)
                r02_v[("short", a)][k_idx], r02_e[("short", a)][k_idx] = max(vs, 1e-8), max(es, 1e-8)

            # R03_FHS_JOINT: filtered historical simulation using synchronous h-hour standardized blocks
            n_blocks = window - h + 1
            cur_sig = sig_next_mat[t]  # (M,)
            sig_sq = np.broadcast_to(cur_sig * cur_sig, (n_blocks, len(syms))).copy()
            cum_log = np.zeros((n_blocks, len(syms)), dtype=np.float64)
            z_base = t - init_window - window + 1
            for step_j in range(h):
                z_step = z_mat[z_base + step_j : z_base + step_j + n_blocks]
                r_step = np.clip(np.sqrt(sig_sq) * z_step, -0.999, 10.0)
                cum_log += np.log1p(r_step)
                sig_sq = cfg.decay * sig_sq + (1.0 - cfg.decay) * (r_step * r_step)
            sim_hold = np.expm1(cum_log)
            sim_long_losses = -(sim_hold @ w_long)
            sim_short_losses = -sim_long_losses
            for a in alphas:
                fvl, fel = empirical_var_es(sim_long_losses, a)
                fvs, fes = empirical_var_es(sim_short_losses, a)
                fhs_v[("long", a)][k_idx], fhs_e[("long", a)][k_idx] = max(fvl, 1e-8), max(fel, 1e-8)
                fhs_v[("short", a)][k_idx], fhs_e[("short", a)][k_idx] = max(fvs, 1e-8), max(fes, 1e-8)

        h_report: dict[str, Any] = {"horizon_h": h, "n_nonoverlap_windows": n_ep, "cells": {}}
        r00_v = np.full(n_ep, R00_STRESS_LOSS, dtype=np.float64)
        for side_label, sign in (("long", 1.0), ("short", -1.0)):
            realized = realized_long if sign > 0 else -realized_long
            for a in alphas:
                cell_key = f"{side_label}_a{a}"
                s_r00 = _fz0_score(realized, r00_v, r00_v, a)
                s_r02 = _fz0_score(realized, r02_v[(side_label, a)], r02_e[(side_label, a)], a)
                s_fhs = _fz0_score(realized, fhs_v[(side_label, a)], fhs_e[(side_label, a)], a)
                h_report["cells"][cell_key] = {
                    "r00": {"kupiec": _kupiec_pof(realized > r00_v, a), "score": s_r00},
                    "r02_joint": {"kupiec": _kupiec_pof(realized > r02_v[(side_label, a)], a), "score": s_r02},
                    "r03_fhs_joint": {"kupiec": _kupiec_pof(realized > fhs_v[(side_label, a)], a), "score": s_fhs},
                    "fz0_delta_fhs_minus_r02": s_fhs["mean_fz0"] - s_r02["mean_fz0"],
                }
        results[f"{h}h"] = h_report
    return results


def run_study_on_hourly_panels(
    hourly_close_ts: np.ndarray,
    returns_by_symbol: Mapping[str, np.ndarray],
    *,
    window: int = 3000,
    init_window: int = 20,
    refit_interval: int = 24,
    data_version: str = "minutes_v1",
) -> dict[str, Any]:
    per_symbol = {}
    for sym in sorted(returns_by_symbol):
        per_symbol[sym] = _evaluate_1h_symbol(
            sym,
            hourly_close_ts,
            returns_by_symbol[sym],
            window=window,
            init_window=init_window,
            refit_interval=refit_interval,
            data_version=data_version,
        )
    joint = _evaluate_joint_horizons(
        hourly_close_ts,
        returns_by_symbol,
        window=window,
        init_window=init_window,
        data_version=data_version,
    )
    # Cross-20-symbol aggregate summary per (alpha, side)
    aggregate_1h: dict[str, Any] = {}
    for alpha in ALPHAS:
        for side in SIDES:
            key = f"a{alpha}_s{side}"
            cells = [per_symbol[s]["cells"][key] for s in sorted(per_symbol)]
            r00_rates = [c["r00"]["kupiec"]["rate"] for c in cells]
            r02_rates = [c["r02"]["kupiec"]["rate"] for c in cells]
            r03_rates = [c["r03"]["kupiec"]["rate"] for c in cells if c["r03"]["kupiec"]["rate"] is not None]
            r00_fz0 = [c["r00"]["score_matched_r03_ok"]["mean_fz0"] for c in cells if c["r00"]["score_matched_r03_ok"]["mean_fz0"] is not None]
            r02_fz0 = [c["r02"]["score_matched_r03_ok"]["mean_fz0"] for c in cells if c["r02"]["score_matched_r03_ok"]["mean_fz0"] is not None]
            r03_fz0 = [c["r03"]["score_matched_r03_ok"]["mean_fz0"] for c in cells if c["r03"]["score_matched_r03_ok"]["mean_fz0"] is not None]
            deltas = [c["fz0_delta_r03_minus_r02"] for c in cells if c["fz0_delta_r03_minus_r02"] is not None]
            xis = [c["r03"]["xi_stats"]["mean"] for c in cells if c["r03"]["xi_stats"]["mean"] is not None]
            ok_rates = [c["r03"]["ok_rate"] for c in cells]
            fit_succ = [c["r03"]["fit_success_rate"] for c in cells if c["r03"]["fit_success_rate"] is not None]
            r00_kp = sum(1 for c in cells if (c["r00"]["kupiec"]["p_value"] or 0) >= 0.05)
            r02_kp = sum(1 for c in cells if (c["r02"]["kupiec"]["p_value"] or 0) >= 0.05)
            r03_kp = sum(1 for c in cells if (c["r03"]["kupiec"]["p_value"] or 0) >= 0.05)
            r02_ch = sum(1 for c in cells if (c["r02"]["christoffersen"]["p_value"] or 0) >= 0.05)
            r03_ch = sum(1 for c in cells if (c["r03"]["christoffersen"]["p_value"] or 0) >= 0.05)
            non_ok_totals: dict[str, int] = {}
            cal_statuses: dict[str, int] = {}
            r02_es_res = [c["r02"]["score_matched_r03_ok"]["mean_es_residual"] for c in cells if c["r02"]["score_matched_r03_ok"]["mean_es_residual"] is not None]
            r03_es_res = [c["r03"]["score_matched_r03_ok"]["mean_es_residual"] for c in cells if c["r03"]["score_matched_r03_ok"]["mean_es_residual"] is not None]
            refused_exc = [c["r03"]["non_ok_r02_exceedance_rate"] for c in cells if c["r03"]["non_ok_r02_exceedance_rate"] is not None]
            xi_stds = [c["r03"]["xi_stats"]["std"] for c in cells if c["r03"]["xi_stats"]["std"] is not None]
            for c in cells:
                for rk, cnt in c["r03"]["non_ok_reasons"].items():
                    non_ok_totals[rk] = non_ok_totals.get(rk, 0) + cnt
                cs = f"{c['r03']['calibrate_tail']['status']}:{c['r03']['calibrate_tail']['reason']}"
                cal_statuses[cs] = cal_statuses.get(cs, 0) + 1
            aggregate_1h[key] = {
                "alpha": alpha,
                "side": side,
                "target_exceedance_rate": round(1.0 - alpha, 4),
                "n_symbols": len(cells),
                "r00_mean_exc_rate": float(np.mean(r00_rates)),
                "r02_mean_exc_rate": float(np.mean(r02_rates)),
                "r03_mean_exc_rate": float(np.mean(r03_rates)) if r03_rates else None,
                "r00_kupiec_pass_ge05": r00_kp,
                "r02_kupiec_pass_ge05": r02_kp,
                "r03_kupiec_pass_ge05": r03_kp,
                "r02_christoffersen_pass_ge05": r02_ch,
                "r03_christoffersen_pass_ge05": r03_ch,
                "r00_mean_fz0": float(np.mean(r00_fz0)) if r00_fz0 else None,
                "r02_mean_fz0": float(np.mean(r02_fz0)) if r02_fz0 else None,
                "r03_mean_fz0": float(np.mean(r03_fz0)) if r03_fz0 else None,
                "r02_mean_es_residual": float(np.mean(r02_es_res)) if r02_es_res else None,
                "r03_mean_es_residual": float(np.mean(r03_es_res)) if r03_es_res else None,
                "r03_beats_r02_fz0_count": sum(1 for d in deltas if d < 0),
                "mean_fz0_delta_r03_minus_r02": float(np.mean(deltas)) if deltas else None,
                "median_fz0_delta_r03_minus_r02": float(np.median(deltas)) if deltas else None,
                "r03_mean_ok_rate": float(np.mean(ok_rates)),
                "r03_non_ok_reasons_total": non_ok_totals,
                "r03_refused_r02_exc_rate_mean": float(np.mean(refused_exc)) if refused_exc else None,
                "r03_mean_fit_success_rate": float(np.mean(fit_succ)) if fit_succ else None,
                "r03_mean_xi": float(np.mean(xis)) if xis else None,
                "r03_xi_min_max_across_symbols": [float(np.min(xis)), float(np.max(xis))] if xis else None,
                "r03_mean_within_symbol_xi_std": float(np.mean(xi_stds)) if xi_stds else None,
                "r03_calibrate_tail_statuses": cal_statuses,
            }
    return {
        "schema": "cs_mapt_evt_risk_calibration/1",
        "experiment_id": EXPERIMENT_ID,
        "spec_sha256": SPEC_SHA,
        "mode": "L1_RISK_CALIBRATION_ONLY",
        "daily_evt_status": "BLOCKED_INSUFFICIENT_TAIL_SAMPLES",
        "authorizes_orders": False,
        "qualification": "NOT_CERTIFIED",
        "aggregate_1h": aggregate_1h,
        "joint_horizons": joint,
        "per_symbol_1h": per_symbol,
    }


def _load_real_1h_returns(minutes_manifest: Path, start_ms: int, end_ms: int) -> tuple[np.ndarray, dict[str, np.ndarray]]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    if _sha256_file(minutes_manifest) != MINUTES_SHA:
        raise ValueError("EVT_MINUTES_MANIFEST_SHA_MISMATCH")
    man = json.loads(minutes_manifest.read_bytes())
    base = minutes_manifest.parent
    by_sym: dict[str, list[tuple[Path, str]]] = {}
    for p in man["parts"]:
        by_sym.setdefault(p["symbol"], []).append((base / p["file"], p["sha256"]))
    cols = ["ts", "open", "high", "low", "close", "volume", "quote_volume", "taker_buy_volume"]
    rets_by_sym: dict[str, np.ndarray] = {}
    common_close_ts: np.ndarray | None = None
    for sym in sorted(by_sym):
        tables = []
        for fpath, exp_sha in sorted(by_sym[sym]):
            if _sha256_file(fpath) != exp_sha:
                raise ValueError(f"EVT_PARTITION_SHA_MISMATCH:{sym}")
            tables.append(pq.read_table(fpath, columns=cols))
        tbl = pa.concat_tables(tables)
        ts = tbl["ts"].to_numpy()
        order = np.argsort(ts)
        ts = ts[order]
        mask = (ts >= start_ms) & (ts < end_ms)
        ts = ts[mask]
        _, uniq = np.unique(ts, return_index=True)
        ts = ts[uniq]
        o = tbl["open"].to_numpy()[order][mask][uniq]
        h = tbl["high"].to_numpy()[order][mask][uniq]
        l = tbl["low"].to_numpy()[order][mask][uniq]
        c = tbl["close"].to_numpy()[order][mask][uniq]
        v = tbl["volume"].to_numpy()[order][mask][uniq]
        qv = tbl["quote_volume"].to_numpy()[order][mask][uniq]
        tbv = tbl["taker_buy_volume"].to_numpy()[order][mask][uniq]
        hourly = resample_minutes_to_hourly(ts, o, h, l, c, v, qv, tbv)
        close_ts = hourly.ts[1:] + HOUR_MS  # simple return r_t observed at close of hour t
        rets = hourly.close[1:] / hourly.close[:-1] - 1.0
        if common_close_ts is None:
            common_close_ts = close_ts
        elif not np.array_equal(common_close_ts, close_ts):
            raise ValueError(f"EVT_HOURLY_CLOCK_MISMATCH:{sym}")
        rets_by_sym[sym] = rets
    assert common_close_ts is not None
    return common_close_ts, rets_by_sym


def synthetic_self_test() -> None:
    """Verify full EVT calibration pipeline + exact TailRiskEngine parity on synthetic data (0 real trials)."""
    t_start = time.time()
    rng = np.random.default_rng(20261222)
    n = 3220
    t0 = 20_000 * DAY_MS
    close_ts = np.arange(t0 + HOUR_MS, t0 + (n + 1) * HOUR_MS, HOUR_MS, dtype=np.int64)
    rets = {}
    for sym in ("BTCUSDT", "ETHUSDT"):
        shocks = rng.standard_t(df=4.5, size=n) * 0.008
        rets[sym] = np.clip(shocks, -0.5, 0.5)
    # 1. Exact bar-by-bar parity against canonical TailRiskEngine.estimate() (including a forced shock bar!)
    shocked = rets["BTCUSDT"].copy()
    shocked[3035] = -0.35  # triggers VOLATILITY_SHOCK
    cfg = TailRiskConfig(alpha=0.99, q_u=0.92, decay=0.94, init_window=20, window=3000, min_exceedances=80, refit_interval=24)
    engine = TailRiskEngine(cfg)
    z_full, sig_full = _precompute_ewma(shocked, cfg)
    fcache: dict[int, Any] = {}
    for i in range(3019, 3075):
        ref = engine.estimate(
            symbol="BTCUSDT", returns=shocked[: i + 1], side=1,
            event_time_ms=close_ts[: i + 1], available_at_ms=close_ts[: i + 1],
            as_of_ms=int(close_ts[i]), data_version="synthetic",
        )
        fast = _fast_estimate_at_bar(
            symbol="BTCUSDT", side=1, cfg=cfg, data_version="synthetic",
            close_ts_ms=close_ts, z_full=z_full, sig_next_full=sig_full, i=i, fit_cache=fcache,
        )
        assert fast.status == ref.status and fast.reason == ref.reason, (i, fast.status, ref.status, fast.reason, ref.reason)
        assert fast.age_bars == ref.age_bars
        assert math.isclose(fast.sigma_next, ref.sigma_next, rel_tol=1e-12, abs_tol=1e-15)
        if ref.status is TailStatus.OK:
            assert valid_hourly_estimate(fast)
            assert math.isclose(fast.var, ref.var, rel_tol=1e-12, abs_tol=1e-15)
            assert math.isclose(fast.es, ref.es, rel_tol=1e-12, abs_tol=1e-15)
            assert math.isclose(fast.fit.xi, ref.fit.xi, rel_tol=1e-12, abs_tol=1e-15)
    # 2. Full synthetic study end-to-end
    res = run_study_on_hourly_panels(close_ts, rets, window=3000, init_window=20, refit_interval=24, data_version="synthetic")
    assert res["experiment_id"] == EXPERIMENT_ID
    assert res["daily_evt_status"] == "BLOCKED_INSUFFICIENT_TAIL_SAMPLES"
    assert res["authorizes_orders"] is False
    assert "a0.99_s1" in res["aggregate_1h"]
    assert "24h" in res["joint_horizons"]
    print(f"SYNTHETIC_SELF_TEST_AND_PARITY_OK in {time.time()-t_start:.2f}s:", json.dumps(res["aggregate_1h"]["a0.99_s1"], indent=2))


def execute_governed(root: Path) -> Path:
    root = root.resolve()
    grant = json.loads((root / GRANT_REL).read_bytes())
    specs_doc = json.loads((root / NEXT_SPECS_REL).read_bytes())
    spec_item = next(s for s in specs_doc["specs"] if s["experiment_id"] == EXPERIMENT_ID)
    recomputed = spec_sha256({k: v for k, v in spec_item.items() if k != "canonical_spec_sha256"})
    now = datetime.now(timezone.utc)
    if (grant["schema"] != "cs_mapt_evt_risk_owner/1"
            or grant["experiment_id"] != EXPERIMENT_ID
            or grant["canonical_spec_sha256"] != SPEC_SHA
            or recomputed != SPEC_SHA
            or grant["minutes_manifest_sha256"] != MINUTES_SHA
            or grant["budget"] != {"attempts": 1, "retries": 0, "risk_configurations": 3, "single_process": True}
            or grant["holdout"] is not False
            or grant["authorizes_orders"] is not False
            or not grant["owner"].strip()
            or not datetime.fromisoformat(grant["not_before"]) <= now < datetime.fromisoformat(grant["expires"])):
        raise ValueError("EVT_OWNER_AUTHORITY_INVALID")
    workspace = Path(grant["workspace"]).resolve()
    workspace.mkdir(parents=True, exist_ok=True)
    if (workspace / "research/cs_mapt_evt_risk/REVOKED").exists():
        raise ValueError("EVT_REVOKED")
    claim_dir = workspace / CLAIM_REL / SPEC_SHA[:16]
    record_id = f"EV-{now.astimezone(timezone.utc):%Y%m%d}-01"
    claim_payload = {
        "record_id": record_id,
        "experiment_id": EXPERIMENT_ID,
        "canonical_spec_sha256": SPEC_SHA,
        "grant_sha256": spec_sha256(grant),
        "budget": grant["budget"],
        "at_utc": now.isoformat(),
    }
    claim_dir.parent.mkdir(parents=True, exist_ok=True)
    claim(claim_dir, claim_payload)
    ledger = workspace / DEFAULT_LEDGER_RELPATH
    append_exploration(
        ExplorationRecord(
            f"{record_id}-EVT-BATCH",
            record_id,
            now.date().isoformat(),
            "CS-MAPT EVT risk calibration batch (R00/R02/R03)",
            "RECORDED",
            3,
            {**claim_payload, "mode": "L1_RISK_CALIBRATION_ONLY", "reservation": "ONE_SHOT_BOUND_BEFORE_EVALUATION"},
        ),
        ledger,
    )
    (claim_dir / "started").mkdir(exist_ok=False)

    t0 = time.time()
    start_ms = int(datetime(2025, 10, 27, tzinfo=timezone.utc).timestamp() * 1000)
    end_ms = int(datetime(2026, 9, 26, tzinfo=timezone.utc).timestamp() * 1000)
    minutes_manifest = Path(grant["data_root"]) / "minutes_v1" / "minutes.json"
    close_ts, rets_by_sym = _load_real_1h_returns(minutes_manifest, start_ms, end_ms)
    report = run_study_on_hourly_panels(
        close_ts, rets_by_sym, window=3000, init_window=20, refit_interval=24, data_version=MINUTES_SHA[:16],
    )
    elapsed = time.time() - t0
    run_dir = workspace / "research" / "runs" / record_id
    run_dir.mkdir(parents=True, exist_ok=True)
    full = {
        **report,
        "record_id": record_id,
        "grant_sha256": spec_sha256(grant),
        "minutes_manifest_sha256": MINUTES_SHA,
        "elapsed_seconds": round(elapsed, 2),
        "completed_at_utc": datetime.now(timezone.utc).isoformat(),
    }
    out_path = run_dir / "evt_calibration_result.json"
    tmp = out_path.with_suffix(".tmp")
    tmp.write_text(json.dumps(full, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out_path)
    summary_path = run_dir / "summary.json"
    summary_path.write_text(
        json.dumps(
            {
                "record_id": record_id,
                "experiment_id": EXPERIMENT_ID,
                "spec_sha256": SPEC_SHA,
                "elapsed_seconds": round(elapsed, 2),
                "aggregate_1h": report["aggregate_1h"],
                "joint_horizons": report["joint_horizons"],
            },
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    print(f"DONE {record_id} in {elapsed:.1f}s -> {out_path} (sha256={_sha256_file(out_path)})")
    return out_path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--synthetic-self-test", action="store_true")
    parser.add_argument("--execute", action="store_true")
    args = parser.parse_args()
    if args.synthetic_self_test:
        synthetic_self_test()
        return 0
    if args.execute:
        execute_governed(Path(__file__).resolve().parents[2])
        return 0
    parser.error("specify --synthetic-self-test or --execute")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
