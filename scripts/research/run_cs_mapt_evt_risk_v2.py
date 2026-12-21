"""Canonical-fingerprint v2 EVT runner for future unseen-window risk calibration (D-04).

Preserves the historical EV-20261221-01 runner (`run_cs_mapt_evt_risk.py`) untouched so
archived `code_sha256` grants remain immutable. For any future authorized unseen-window
evaluation, this v2 helper:
  1. Computes exact canonical `risk_fingerprint(metadata, t, a, values)` matching
     `TailRiskEngine.estimate()` bit-for-bit (`fit.data_sha256` & `estimate.data_sha256`).
  2. Keeps >=24h recursive FHS joint scenarios DISABLED by default (`allow_long_horizon_fhs=False`)
     per EV-20261221-01 findings (D-05: short-side variance inflation at 24h/168h).
  3. Never authorizes orders, certification, or L2/L3 promotion.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import math
import time
from typing import Any

import numpy as np

from sigforge.indicators.series import DAY_MS
from sigforge.layer7_evolution.research.tail_risk import (
    HOUR_MS,
    MODEL_VERSION,
    RiskEstimate,
    TailRiskConfig,
    TailRiskEngine,
    TailStatus,
    _fit_tail,
    gpd_var_es,
    risk_fingerprint,
    valid_hourly_estimate,
)


def precompute_ewma_exact(simple_rets: np.ndarray, cfg: TailRiskConfig) -> tuple[np.ndarray, np.ndarray]:
    """Exact prefix-equivalent causal EWMA residuals z[init_window:] and sigma_next[i]."""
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


def estimate_at_bar_canonical_fingerprint(
    *,
    symbol: str,
    side: int,
    cfg: TailRiskConfig,
    data_version: str,
    close_ts_ms: np.ndarray,
    available_at_ms: np.ndarray,
    simple_rets: np.ndarray,
    z_full: np.ndarray,
    sig_next_full: np.ndarray,
    i: int,
    fit_cache: dict[int, Any],
) -> RiskEstimate:
    """Bit-for-bit parity with `TailRiskEngine.estimate()`, including `data_sha256`."""
    n_cur = i + 1
    len_z = n_cur - cfg.init_window
    as_of = int(close_ts_ms[i])
    age = (len_z - cfg.window) % cfg.refit_interval
    anchor = n_cur - age
    metadata = dict(
        model=MODEL_VERSION,
        symbol=symbol,
        side=int(side),
        data_version=data_version,
        config=asdict(cfg),
        horizon_ms=HOUR_MS,
    )
    fit = fit_cache.get(anchor)
    if fit is None:
        anchor_key = risk_fingerprint(
            metadata, close_ts_ms[:anchor], available_at_ms[:anchor], simple_rets[:anchor]
        )
        end = anchor - cfg.init_window
        fit = _fit_tail(z_full[end - cfg.window : end], side, cfg, anchor_key)
        fit_cache[anchor] = fit
    data_sha = (
        fit.data_sha256
        if age == 0
        else risk_fingerprint(metadata, close_ts_ms[:n_cur], available_at_ms[:n_cur], simple_rets[:n_cur])
    )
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
        fit_asof_ms=int(np.max(available_at_ms[:anchor])),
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


def default_joint_horizons(*, allow_long_horizon_fhs: bool = False) -> tuple[int, ...]:
    """Return allowed joint FHS horizons; >=24h recursive FHS is disabled by default (D-05)."""
    return (4, 12, 24, 72, 168) if allow_long_horizon_fhs else (4, 12)


def synthetic_parity_self_test() -> None:
    """Verify exact numerical + SHA256 fingerprint parity with `TailRiskEngine.estimate()`."""
    t0 = time.time()
    rng = np.random.default_rng(20261222)
    n = 3100
    base_ms = 20_000 * DAY_MS
    close_ts = np.arange(base_ms + HOUR_MS, base_ms + (n + 1) * HOUR_MS, HOUR_MS, dtype=np.int64)
    rets = np.clip(rng.standard_t(df=4.5, size=n) * 0.008, -0.5, 0.5)
    rets[3035] = -0.35  # force VOLATILITY_SHOCK
    cfg = TailRiskConfig(alpha=0.99, q_u=0.92, decay=0.94, init_window=20, window=3000, min_exceedances=80, refit_interval=24)
    eng = TailRiskEngine(cfg)
    z_full, sig_full = precompute_ewma_exact(rets, cfg)
    fcache: dict[int, Any] = {}
    for i in range(3019, 3075):
        ref = eng.estimate(
            symbol="BTCUSDT",
            returns=rets[: i + 1],
            side=1,
            event_time_ms=close_ts[: i + 1],
            available_at_ms=close_ts[: i + 1],
            as_of_ms=int(close_ts[i]),
            data_version="synthetic_v2",
        )
        fast = estimate_at_bar_canonical_fingerprint(
            symbol="BTCUSDT",
            side=1,
            cfg=cfg,
            data_version="synthetic_v2",
            close_ts_ms=close_ts,
            available_at_ms=close_ts,
            simple_rets=rets,
            z_full=z_full,
            sig_next_full=sig_full,
            i=i,
            fit_cache=fcache,
        )
        assert fast.status == ref.status and fast.reason == ref.reason
        assert fast.data_sha256 == ref.data_sha256, (i, fast.data_sha256, ref.data_sha256)
        assert fast.fit is not None and ref.fit is not None and fast.fit.data_sha256 == ref.fit.data_sha256
        assert math.isclose(fast.sigma_next, ref.sigma_next, rel_tol=1e-12, abs_tol=1e-15)
        if ref.status is TailStatus.OK:
            assert valid_hourly_estimate(fast)
            assert math.isclose(fast.var, ref.var, rel_tol=1e-12, abs_tol=1e-15)
            assert math.isclose(fast.es, ref.es, rel_tol=1e-12, abs_tol=1e-15)
    assert default_joint_horizons() == (4, 12)
    print(f"EVT_V2_CANONICAL_FINGERPRINT_PARITY_OK in {time.time() - t0:.2f}s")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--synthetic-self-test", action="store_true")
    args = parser.parse_args()
    if args.synthetic_self_test:
        synthetic_parity_self_test()
        return 0
    parser.error("future unseen-window execution requires a new owner-approved spec; use --synthetic-self-test")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
