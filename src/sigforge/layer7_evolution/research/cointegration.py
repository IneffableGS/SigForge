"""Econometric primitives for Statistical Arbitrage research (Batch 5).

Pure exploratory research econometrics using stdlib + NumPy + ``scipy.linalg``
(no external dependencies, no network calls, no order authorization):

- ``estimate_ols_hedge_ratio``: OLS regression & spread residuals
- ``adf_test``: Augmented Dickey-Fuller unit-root test (MacKinnon 2010 CVs)
- ``kpss_test``: KPSS level-stationarity test (Newey-West Bartlett kernel)
- ``engle_granger_test``: Two-step Engle-Granger cointegration test
- ``johansen_trace_test``: Johansen reduced-rank trace & max-eigenvalue tests
- ``estimate_ou_half_life``: Discrete-to-continuous Ornstein-Uhlenbeck speed & half-life
- ``compute_spread_zscore``: Strictly causal rolling spread Z-score series
- ``evaluate_rolling_stability``: Rolling-window cointegration & hedge stability
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
from scipy import linalg

_KPSS_CRITICAL_LEVEL = {
    "10%": 0.347,
    "5%": 0.463,
    "2.5%": 0.574,
    "1%": 0.739,
}

# Osterwald-Lenum (1992) Table 1, Case 3 (unrestricted constant), 5% critical values
_JOHANSEN_TRACE_5PCT = {
    1: 3.8415,
    2: 15.4943,
    3: 29.7961,
    4: 47.8545,
    5: 69.8189,
}
_JOHANSEN_MAXEIG_5PCT = {
    1: 3.8415,
    2: 14.2639,
    3: 21.1314,
    4: 27.5858,
    5: 33.8777,
}


def _to_1d_float(values: Sequence[float], *, name: str = "series", min_len: int = 3) -> np.ndarray:
    arr = np.asarray(values, dtype=np.float64)
    if arr.ndim != 1:
        raise ValueError(f"{name} must be 1D")
    if arr.size < min_len:
        raise ValueError(f"{name} requires at least {min_len} observations, got {arr.size}")
    if not np.all(np.isfinite(arr)):
        raise ValueError(f"{name} contains non-finite values")
    return arr


def _maybe_log(arr: np.ndarray, *, use_log_prices: bool, name: str) -> np.ndarray:
    if not use_log_prices:
        return arr
    if np.any(arr <= 0.0):
        raise ValueError(f"{name} must be strictly positive when use_log_prices=True")
    return np.log(arr)


def _mackinnon_adf_cv(n_obs: int, *, include_constant: bool) -> dict[str, float]:
    n = max(int(n_obs), 10)
    if include_constant:
        return {
            "1%": round(-3.43035 - 6.5393 / n - 16.786 / (n**2), 6),
            "5%": round(-2.86154 - 2.8903 / n - 4.234 / (n**2), 6),
            "10%": round(-2.56677 - 1.5384 / n - 2.809 / (n**2), 6),
        }
    return {
        "1%": round(-2.56574 - 2.2358 / n - 3.627 / (n**2), 6),
        "5%": round(-1.94100 - 0.2686 / n - 3.365 / (n**2), 6),
        "10%": round(-1.61682 + 0.2656 / n - 2.714 / (n**2), 6),
    }


def _mackinnon_eg_2var_cv(n_obs: int) -> dict[str, float]:
    n = max(int(n_obs), 10)
    return {
        "1%": round(-3.89644 - 10.9519 / n - 22.527 / (n**2), 6),
        "5%": round(-3.33613 - 6.1101 / n - 6.823 / (n**2), 6),
        "10%": round(-3.04445 - 4.2412 / n - 2.720 / (n**2), 6),
    }


@dataclass(frozen=True)
class OLSHedgeRatioResult:
    beta: float
    alpha: float
    r_squared: float
    residual_std: float
    n_obs: int
    residuals: tuple[float, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "beta": self.beta,
            "alpha": self.alpha,
            "r_squared": self.r_squared,
            "residual_std": self.residual_std,
            "n_obs": self.n_obs,
        }


def estimate_ols_hedge_ratio(
    y: Sequence[float],
    x: Sequence[float],
    *,
    use_log_prices: bool = False,
    include_intercept: bool = True,
) -> OLSHedgeRatioResult:
    """Estimate OLS hedge ratio ``y ~ alpha + beta * x``."""
    arr_y = _maybe_log(_to_1d_float(y, name="y", min_len=3), use_log_prices=use_log_prices, name="y")
    arr_x = _maybe_log(_to_1d_float(x, name="x", min_len=3), use_log_prices=use_log_prices, name="x")
    if arr_y.size != arr_x.size:
        raise ValueError("y and x must have identical length")
    if float(np.std(arr_x)) <= 1e-12:
        raise ValueError("x has zero variance")

    if include_intercept:
        design = np.column_stack([arr_x, np.ones_like(arr_x)])
        coef, *_ = np.linalg.lstsq(design, arr_y, rcond=None)
        beta = float(coef[0])
        alpha = float(coef[1])
        fitted = alpha + beta * arr_x
    else:
        design = arr_x.reshape(-1, 1)
        coef, *_ = np.linalg.lstsq(design, arr_y, rcond=None)
        beta = float(coef[0])
        alpha = 0.0
        fitted = beta * arr_x

    resid = arr_y - fitted
    ss_res = float(np.sum(resid**2))
    centered = arr_y - np.mean(arr_y) if include_intercept else arr_y
    ss_tot = float(np.sum(centered**2))
    r_sq = 1.0 - (ss_res / ss_tot) if ss_tot > 1e-15 else 0.0
    resid_std = float(np.std(resid, ddof=1))
    return OLSHedgeRatioResult(
        beta=beta,
        alpha=alpha,
        r_squared=r_sq,
        residual_std=resid_std,
        n_obs=int(arr_y.size),
        residuals=tuple(float(v) for v in resid),
    )


@dataclass(frozen=True)
class ADFTestResult:
    statistic: float
    lags_used: int
    n_obs: int
    critical_values: dict[str, float]
    is_stationary_5pct: bool
    is_stationary_1pct: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "statistic": self.statistic,
            "lags_used": self.lags_used,
            "n_obs": self.n_obs,
            "critical_values": dict(self.critical_values),
            "is_stationary_5pct": self.is_stationary_5pct,
            "is_stationary_1pct": self.is_stationary_1pct,
        }


def _fit_adf_regression(
    arr: np.ndarray,
    dy: np.ndarray,
    *,
    lags: int,
    start: int,
    include_constant: bool,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n_eff = dy.size - start
    target = dy[start:]
    cols: list[np.ndarray] = [arr[start : arr.size - 1]]
    if include_constant:
        cols.append(np.ones(n_eff, dtype=np.float64))
    for j in range(1, lags + 1):
        cols.append(dy[start - j : dy.size - j])
    design = np.column_stack(cols)
    coef, *_ = np.linalg.lstsq(design, target, rcond=None)
    resid = target - design @ coef
    return design, coef, resid


def adf_test(
    series: Sequence[float],
    *,
    lags: int | None = None,
    include_constant: bool = True,
) -> ADFTestResult:
    """Augmented Dickey-Fuller unit-root test with AIC lag selection & MacKinnon (2010) CVs."""
    arr = _to_1d_float(series, name="series", min_len=8)
    n_total = int(arr.size)
    dy = np.diff(arr)

    if lags is None:
        schwert = int(math.floor(12.0 * ((n_total / 100.0) ** 0.25)))
        max_lag = min(schwert, max(0, (n_total - 6) // 3))
        n_aic = dy.size - max_lag
        best_lag = 0
        best_aic = float("inf")
        for p in range(0, max_lag + 1):
            design_p, _, resid_p = _fit_adf_regression(
                arr,
                dy,
                lags=p,
                start=max_lag,
                include_constant=include_constant,
            )
            rss_p = max(float(np.sum(resid_p**2)), 1e-300)
            aic_p = n_aic * math.log(rss_p / n_aic) + 2.0 * design_p.shape[1]
            if aic_p < best_aic:
                best_aic = aic_p
                best_lag = p
        lags_used = best_lag
    else:
        if lags < 0:
            raise ValueError("lags must be >= 0")
        lags_used = int(lags)

    start = lags_used
    n_eff = dy.size - start
    k_params = 1 + (1 if include_constant else 0) + lags_used
    if n_eff <= k_params + 1:
        raise ValueError("insufficient observations for requested ADF lag order")

    design, coef, resid = _fit_adf_regression(
        arr,
        dy,
        lags=lags_used,
        start=start,
        include_constant=include_constant,
    )
    dof = n_eff - design.shape[1]
    rss = float(np.sum(resid**2))
    s2 = rss / dof
    xtx_inv = np.linalg.pinv(design.T @ design)
    var_gamma = max(0.0, float(s2 * xtx_inv[0, 0]))
    se_gamma = math.sqrt(var_gamma)
    stat = float(coef[0] / se_gamma) if se_gamma > 1e-15 else 0.0

    cvs = _mackinnon_adf_cv(n_eff, include_constant=include_constant)
    return ADFTestResult(
        statistic=stat,
        lags_used=lags_used,
        n_obs=n_eff,
        critical_values=cvs,
        is_stationary_5pct=stat < cvs["5%"],
        is_stationary_1pct=stat < cvs["1%"],
    )


@dataclass(frozen=True)
class KPSSTestResult:
    statistic: float
    lags_used: int
    n_obs: int
    critical_values: dict[str, float]
    is_stationary_5pct: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "statistic": self.statistic,
            "lags_used": self.lags_used,
            "n_obs": self.n_obs,
            "critical_values": dict(self.critical_values),
            "is_stationary_5pct": self.is_stationary_5pct,
        }


def kpss_test(
    series: Sequence[float],
    *,
    lags: int | None = None,
) -> KPSSTestResult:
    """KPSS level-stationarity test (null hypothesis: series is stationary)."""
    arr = _to_1d_float(series, name="series", min_len=8)
    n = int(arr.size)
    if lags is None:
        lags_used = min(int(math.floor(4.0 * ((n / 100.0) ** 0.25))), n - 2)
    else:
        if lags < 0:
            raise ValueError("lags must be >= 0")
        lags_used = min(int(lags), n - 2)

    resid = arr - float(np.mean(arr))
    partial = np.cumsum(resid)
    s2 = float(np.sum(resid**2)) / n
    for lag in range(1, lags_used + 1):
        weight = 1.0 - lag / (lags_used + 1.0)
        cov = float(np.dot(resid[lag:], resid[: n - lag])) / n
        s2 += 2.0 * weight * cov

    if s2 <= 1e-15:
        stat = 0.0
    else:
        stat = float(np.sum(partial**2) / ((n**2) * s2))

    cvs = dict(_KPSS_CRITICAL_LEVEL)
    return KPSSTestResult(
        statistic=stat,
        lags_used=lags_used,
        n_obs=n,
        critical_values=cvs,
        is_stationary_5pct=stat < cvs["5%"],
    )


@dataclass(frozen=True)
class EngleGrangerResult:
    hedge_ratio: float
    intercept: float
    r_squared: float
    adf_statistic: float
    lags_used: int
    n_obs: int
    critical_values: dict[str, float]
    is_cointegrated_5pct: bool
    is_cointegrated_1pct: bool
    residuals: tuple[float, ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "hedge_ratio": self.hedge_ratio,
            "intercept": self.intercept,
            "r_squared": self.r_squared,
            "adf_statistic": self.adf_statistic,
            "lags_used": self.lags_used,
            "n_obs": self.n_obs,
            "critical_values": dict(self.critical_values),
            "is_cointegrated_5pct": self.is_cointegrated_5pct,
            "is_cointegrated_1pct": self.is_cointegrated_1pct,
        }


def engle_granger_test(
    y: Sequence[float],
    x: Sequence[float],
    *,
    use_log_prices: bool = False,
    lags: int | None = None,
) -> EngleGrangerResult:
    """Two-step Engle-Granger cointegration test with MacKinnon (2010) critical values."""
    ols = estimate_ols_hedge_ratio(y, x, use_log_prices=use_log_prices, include_intercept=True)
    adf = adf_test(ols.residuals, lags=lags, include_constant=False)
    cvs = _mackinnon_eg_2var_cv(adf.n_obs)
    return EngleGrangerResult(
        hedge_ratio=ols.beta,
        intercept=ols.alpha,
        r_squared=ols.r_squared,
        adf_statistic=adf.statistic,
        lags_used=adf.lags_used,
        n_obs=adf.n_obs,
        critical_values=cvs,
        is_cointegrated_5pct=adf.statistic < cvs["5%"],
        is_cointegrated_1pct=adf.statistic < cvs["1%"],
        residuals=ols.residuals,
    )


@dataclass(frozen=True)
class JohansenTestResult:
    n_series: int
    n_obs: int
    k_ar_diff: int
    eigenvalues: tuple[float, ...]
    trace_statistics: tuple[float, ...]
    trace_critical_5pct: tuple[float, ...]
    max_eig_statistics: tuple[float, ...]
    max_eig_critical_5pct: tuple[float, ...]
    cointegration_rank_5pct: int
    first_cointegrating_vector: tuple[float, ...] | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "n_series": self.n_series,
            "n_obs": self.n_obs,
            "k_ar_diff": self.k_ar_diff,
            "eigenvalues": list(self.eigenvalues),
            "trace_statistics": list(self.trace_statistics),
            "trace_critical_5pct": list(self.trace_critical_5pct),
            "max_eig_statistics": list(self.max_eig_statistics),
            "max_eig_critical_5pct": list(self.max_eig_critical_5pct),
            "cointegration_rank_5pct": self.cointegration_rank_5pct,
            "first_cointegrating_vector": (
                list(self.first_cointegrating_vector)
                if self.first_cointegrating_vector is not None
                else None
            ),
        }


def _inv_sqrt_psd(mat: np.ndarray) -> np.ndarray:
    vals, vecs = linalg.eigh(0.5 * (mat + mat.T))
    floor = max(1e-12, float(np.max(vals)) * 1e-12)
    safe_vals = np.maximum(vals, floor)
    return vecs @ np.diag(1.0 / np.sqrt(safe_vals)) @ vecs.T


def johansen_trace_test(
    series_matrix: Sequence[Sequence[float]] | np.ndarray,
    *,
    k_ar_diff: int = 1,
    use_log_prices: bool = False,
) -> JohansenTestResult:
    """Johansen reduced-rank VECM trace & max-eigenvalue cointegration test."""
    if k_ar_diff < 1:
        raise ValueError("k_ar_diff must be >= 1")
    arr = np.asarray(series_matrix, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError("series_matrix must be 2D (T, k)")
    t_len, k = arr.shape
    if k < 2 or k > 5:
        raise ValueError(f"johansen_trace_test supports 2 <= k <= 5 series, got {k}")
    if not np.all(np.isfinite(arr)):
        raise ValueError("series_matrix contains non-finite values")
    if use_log_prices:
        if np.any(arr <= 0.0):
            raise ValueError("series_matrix must be strictly positive when use_log_prices=True")
        arr = np.log(arr)

    min_t = max(20, k + k_ar_diff + 6)
    if t_len < min_t:
        raise ValueError(f"series_matrix requires at least {min_t} rows, got {t_len}")

    dy = np.diff(arr, axis=0)
    y_lag1 = arr[:-1]
    start = k_ar_diff
    n_eff = dy.shape[0] - start
    if n_eff <= k + k_ar_diff + 2:
        raise ValueError("insufficient effective rows for Johansen test")

    dy_t = dy[start:]
    y_t1 = y_lag1[start:]
    z_cols: list[np.ndarray] = [np.ones((n_eff, 1), dtype=np.float64)]
    for lag in range(1, k_ar_diff + 1):
        z_cols.append(dy[start - lag : dy.shape[0] - lag])
    z = np.hstack(z_cols)

    b0, *_ = np.linalg.lstsq(z, dy_t, rcond=None)
    b1, *_ = np.linalg.lstsq(z, y_t1, rcond=None)
    r0 = dy_t - z @ b0
    r1 = y_t1 - z @ b1

    s00 = (r0.T @ r0) / n_eff
    s11 = (r1.T @ r1) / n_eff
    s01 = (r0.T @ r1) / n_eff
    s10 = s01.T

    s11_inv_sqrt = _inv_sqrt_psd(s11)
    s00_inv = linalg.pinv(0.5 * (s00 + s00.T))
    whitened = s11_inv_sqrt @ s10 @ s00_inv @ s01 @ s11_inv_sqrt
    whitened = 0.5 * (whitened + whitened.T)

    raw_vals, raw_vecs = linalg.eigh(whitened)
    order = np.argsort(raw_vals)[::-1]
    eigvals = np.clip(raw_vals[order], 0.0, 1.0 - 1e-12)
    eigvecs = s11_inv_sqrt @ raw_vecs[:, order]

    trace_stats: list[float] = []
    max_eig_stats: list[float] = []
    trace_cvs: list[float] = []
    max_eig_cvs: list[float] = []
    for r in range(k):
        rem_eigs = eigvals[r:]
        tr_val = float(-n_eff * np.sum(np.log(1.0 - rem_eigs)))
        me_val = float(-n_eff * math.log(1.0 - float(eigvals[r])))
        trace_stats.append(tr_val)
        max_eig_stats.append(me_val)
        trace_cvs.append(_JOHANSEN_TRACE_5PCT[k - r])
        max_eig_cvs.append(_JOHANSEN_MAXEIG_5PCT[k - r])

    rank = 0
    for tr_stat, tr_cv in zip(trace_stats, trace_cvs, strict=True):
        if tr_stat > tr_cv:
            rank += 1
        else:
            break

    first_vec: tuple[float, ...] | None = None
    v0 = eigvecs[:, 0]
    if abs(float(v0[0])) > 1e-12:
        normed = v0 / float(v0[0])
        first_vec = tuple(float(v) for v in normed)
    else:
        first_vec = tuple(float(v) for v in v0)

    return JohansenTestResult(
        n_series=k,
        n_obs=n_eff,
        k_ar_diff=k_ar_diff,
        eigenvalues=tuple(float(v) for v in eigvals),
        trace_statistics=tuple(trace_stats),
        trace_critical_5pct=tuple(trace_cvs),
        max_eig_statistics=tuple(max_eig_stats),
        max_eig_critical_5pct=tuple(max_eig_cvs),
        cointegration_rank_5pct=rank,
        first_cointegrating_vector=first_vec,
    )


@dataclass(frozen=True)
class OUProcessResult:
    is_mean_reverting: bool
    ar1_slope: float
    theta: float | None
    half_life: float | None
    mu: float | None
    sigma: float
    n_obs: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "is_mean_reverting": self.is_mean_reverting,
            "ar1_slope": self.ar1_slope,
            "theta": self.theta,
            "half_life": self.half_life,
            "mu": self.mu,
            "sigma": self.sigma,
            "n_obs": self.n_obs,
        }


def estimate_ou_half_life(spread: Sequence[float], *, dt: float = 1.0) -> OUProcessResult:
    """Estimate Ornstein-Uhlenbeck mean-reversion speed and half-life via discrete AR(1)."""
    if dt <= 0.0:
        raise ValueError("dt must be > 0")
    arr = _to_1d_float(spread, name="spread", min_len=5)
    ds = np.diff(arr)
    s_lag = arr[:-1]
    design = np.column_stack([s_lag, np.ones_like(s_lag)])
    coef, *_ = np.linalg.lstsq(design, ds, rcond=None)
    b = float(coef[0])
    a = float(coef[1])
    resid = ds - (a + b * s_lag)
    sigma = float(np.std(resid, ddof=1) / math.sqrt(dt))

    if -1.0 < b < 0.0:
        theta = -math.log(1.0 + b) / dt
        half_life = math.log(2.0) / theta
        mu = -a / b
        return OUProcessResult(
            is_mean_reverting=True,
            ar1_slope=b,
            theta=theta,
            half_life=half_life,
            mu=mu,
            sigma=sigma,
            n_obs=int(s_lag.size),
        )
    return OUProcessResult(
        is_mean_reverting=False,
        ar1_slope=b,
        theta=None,
        half_life=None,
        mu=None,
        sigma=sigma,
        n_obs=int(s_lag.size),
    )


@dataclass(frozen=True)
class SpreadZScoreSeries:
    spread: tuple[float, ...]
    zscore: tuple[float | None, ...]
    rolling_mean: tuple[float | None, ...]
    rolling_std: tuple[float | None, ...]
    window: int


def compute_spread_zscore(
    y: Sequence[float],
    x: Sequence[float],
    *,
    hedge_ratio: float | Sequence[float],
    intercept: float | Sequence[float] = 0.0,
    window: int = 20,
    use_log_prices: bool = False,
) -> SpreadZScoreSeries:
    """Compute strictly causal rolling spread Z-score over ``[t - window + 1, t]``."""
    if window < 2:
        raise ValueError("window must be >= 2")
    arr_y = _maybe_log(_to_1d_float(y, name="y", min_len=2), use_log_prices=use_log_prices, name="y")
    arr_x = _maybe_log(_to_1d_float(x, name="x", min_len=2), use_log_prices=use_log_prices, name="x")
    n = arr_y.size
    if arr_x.size != n:
        raise ValueError("y and x must have identical length")

    if isinstance(hedge_ratio, (int, float)):
        betas = np.full(n, float(hedge_ratio), dtype=np.float64)
    else:
        betas = _to_1d_float(hedge_ratio, name="hedge_ratio", min_len=n)
        if betas.size != n:
            raise ValueError("hedge_ratio sequence length must match y and x")

    if isinstance(intercept, (int, float)):
        alphas = np.full(n, float(intercept), dtype=np.float64)
    else:
        alphas = _to_1d_float(intercept, name="intercept", min_len=n)
        if alphas.size != n:
            raise ValueError("intercept sequence length must match y and x")

    spread_arr = arr_y - alphas - betas * arr_x
    z_out: list[float | None] = []
    mean_out: list[float | None] = []
    std_out: list[float | None] = []
    for t in range(n):
        if t + 1 < window:
            z_out.append(None)
            mean_out.append(None)
            std_out.append(None)
            continue
        win = spread_arr[t - window + 1 : t + 1]
        m = float(np.mean(win))
        s = float(np.std(win, ddof=1))
        mean_out.append(m)
        std_out.append(s)
        z_out.append((float(spread_arr[t]) - m) / s if s > 1e-12 else None)

    return SpreadZScoreSeries(
        spread=tuple(float(v) for v in spread_arr),
        zscore=tuple(z_out),
        rolling_mean=tuple(mean_out),
        rolling_std=tuple(std_out),
        window=window,
    )


@dataclass(frozen=True)
class RollingStabilityResult:
    window: int
    step: int
    windows_evaluated: int
    cointegrated_windows: int
    cointegrated_fraction: float
    mean_reverting_fraction: float
    hedge_ratio_mean: float | None
    hedge_ratio_std: float | None
    hedge_ratio_cv: float | None
    median_half_life: float | None
    status: str
    window_details: tuple[dict[str, Any], ...]

    def to_dict(self) -> dict[str, Any]:
        return {
            "window": self.window,
            "step": self.step,
            "windows_evaluated": self.windows_evaluated,
            "cointegrated_windows": self.cointegrated_windows,
            "cointegrated_fraction": self.cointegrated_fraction,
            "mean_reverting_fraction": self.mean_reverting_fraction,
            "hedge_ratio_mean": self.hedge_ratio_mean,
            "hedge_ratio_std": self.hedge_ratio_std,
            "hedge_ratio_cv": self.hedge_ratio_cv,
            "median_half_life": self.median_half_life,
            "status": self.status,
            "window_details": [dict(d) for d in self.window_details],
        }


def evaluate_rolling_stability(
    y: Sequence[float],
    x: Sequence[float],
    *,
    window: int = 60,
    step: int = 20,
    use_log_prices: bool = False,
) -> RollingStabilityResult:
    """Evaluate cointegration & hedge-ratio stability across rolling sub-windows."""
    if window < 20:
        raise ValueError("window must be >= 20")
    if step < 1:
        raise ValueError("step must be >= 1")
    arr_y = _maybe_log(_to_1d_float(y, name="y", min_len=window), use_log_prices=use_log_prices, name="y")
    arr_x = _maybe_log(_to_1d_float(x, name="x", min_len=window), use_log_prices=use_log_prices, name="x")
    if arr_y.size != arr_x.size:
        raise ValueError("y and x must have identical length")

    n = int(arr_y.size)
    details: list[dict[str, Any]] = []
    betas: list[float] = []
    half_lives: list[float] = []
    coint_count = 0
    mr_count = 0

    for start in range(0, n - window + 1, step):
        end = start + window
        eg = engle_granger_test(arr_y[start:end], arr_x[start:end], use_log_prices=False)
        ou = estimate_ou_half_life(eg.residuals)
        if eg.is_cointegrated_5pct:
            coint_count += 1
        if ou.is_mean_reverting and ou.half_life is not None:
            mr_count += 1
            half_lives.append(ou.half_life)
        betas.append(eg.hedge_ratio)
        details.append(
            {
                "start_idx": start,
                "end_idx": end,
                "hedge_ratio": eg.hedge_ratio,
                "adf_statistic": eg.adf_statistic,
                "is_cointegrated_5pct": eg.is_cointegrated_5pct,
                "is_mean_reverting": ou.is_mean_reverting,
                "half_life": ou.half_life,
            }
        )

    evaluated = len(details)
    coint_frac = (coint_count / evaluated) if evaluated > 0 else 0.0
    mr_frac = (mr_count / evaluated) if evaluated > 0 else 0.0
    hr_mean = statistics.fmean(betas) if betas else None
    hr_std = statistics.stdev(betas) if len(betas) >= 2 else (0.0 if len(betas) == 1 else None)
    hr_cv = (
        abs(hr_std / hr_mean)
        if (hr_mean is not None and hr_std is not None and abs(hr_mean) > 1e-12)
        else None
    )
    med_hl = statistics.median(half_lives) if half_lives else None

    if evaluated < 2:
        status = "INSUFFICIENT_WINDOWS"
    elif coint_frac >= 0.5 and hr_cv is not None and hr_cv <= 0.5:
        status = "STABLE"
    else:
        status = "UNSTABLE"

    return RollingStabilityResult(
        window=window,
        step=step,
        windows_evaluated=evaluated,
        cointegrated_windows=coint_count,
        cointegrated_fraction=coint_frac,
        mean_reverting_fraction=mr_frac,
        hedge_ratio_mean=hr_mean,
        hedge_ratio_std=hr_std,
        hedge_ratio_cv=hr_cv,
        median_half_life=med_hl,
        status=status,
        window_details=tuple(details),
    )


__all__ = [
    "ADFTestResult",
    "EngleGrangerResult",
    "JohansenTestResult",
    "KPSSTestResult",
    "OLSHedgeRatioResult",
    "OUProcessResult",
    "RollingStabilityResult",
    "SpreadZScoreSeries",
    "adf_test",
    "compute_spread_zscore",
    "engle_granger_test",
    "estimate_ols_hedge_ratio",
    "estimate_ou_half_life",
    "evaluate_rolling_stability",
    "johansen_trace_test",
    "kpss_test",
]
