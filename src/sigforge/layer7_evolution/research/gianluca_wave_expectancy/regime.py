"""Strictly causal volatility percentile and online Bayesian Change-Point Detection (BOCPD).

Implements Adams & MacKay (2007) online run-length posterior recursion with a Normal-Inverse-Gamma
conjugate prior (Student-t predictive likelihood), bounded to ``max_run_length`` for O(R) per-bar
runtime and zero future lookahead.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum

import numpy as np

from sigforge.indicators.series import MINUTE_MS, OHLCVSeries
from sigforge.indicators.volatility_trend import atr as compute_atr
from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    BocpdObservationMode,
    ExpectancyStrategyConfig,
)


class VolatilityBucket(StrEnum):
    """4-tier ATR rolling percentile bucket (0-25 / 26-50 / 51-75 / 76-100)."""

    UNKNOWN = "UNKNOWN"
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    EXTREME = "EXTREME"


class RegimeAgeBucket(StrEnum):
    """Causal BOCPD regime age classification (<=30 / 31-60 / >60)."""

    FRESH = "FRESH"
    MATURE = "MATURE"
    AGED = "AGED"


@dataclass(frozen=True)
class RegimeSnapshot:
    """Strictly causal market regime diagnostics at closed bar ``t``."""

    atr: float
    atr_percentile: float  # 0..100 or NaN while warming up
    volatility_bucket: VolatilityBucket
    regime_age: int
    regime_age_bucket: RegimeAgeBucket
    changepoint_prob: float


def classify_volatility_bucket(atr_pct: float) -> VolatilityBucket:
    """Map 0-100 ATR percentile into the four specified volatility tiers."""
    if not math.isfinite(atr_pct):
        return VolatilityBucket.UNKNOWN
    if atr_pct <= 25.0:
        return VolatilityBucket.LOW
    if atr_pct <= 50.0:
        return VolatilityBucket.MEDIUM
    if atr_pct <= 75.0:
        return VolatilityBucket.HIGH
    return VolatilityBucket.EXTREME


def classify_regime_age_bucket(regime_age: int) -> RegimeAgeBucket:
    """Map causal BOCPD run length into FRESH (<=30), MATURE (31-60), or AGED (>60)."""
    if regime_age <= 30:
        return RegimeAgeBucket.FRESH
    if regime_age <= 60:
        return RegimeAgeBucket.MATURE
    return RegimeAgeBucket.AGED


class BayesianChangePointDetector:
    """Online Adams & MacKay (2007) BOCPD with Normal-Inverse-Gamma conjugate model.

    Strictly causal: ``step(x)`` consumes only ``x_t`` and internal sufficient statistics from
    ``0..t-1``, returning ``(map_run_length, changepoint_probability)``.
    """

    def __init__(
        self,
        *,
        hazard_lambda: float = 60.0,
        max_run_length: int = 240,
        prior_mu: float = 0.0,
        prior_kappa: float = 1.0,
        prior_alpha: float = 2.0,
        prior_beta: float = 1e-4,
    ) -> None:
        if hazard_lambda <= 1.0:
            raise ValueError("hazard_lambda must be > 1.0")
        if max_run_length < 10:
            raise ValueError("max_run_length must be >= 10")
        self._hazard = 1.0 / float(hazard_lambda)
        self._max_r = int(max_run_length)
        self._mu0 = float(prior_mu)
        self._kappa0 = float(prior_kappa)
        self._alpha0 = float(prior_alpha)
        self._beta0 = float(prior_beta)
        # Precompute exact Student-t normalizing log-gamma difference for r = 0..max_r
        # Since alpha[r] == alpha0 + 0.5 * r deterministically at every step, this is exact.
        self._log_norm_table = np.array(
            [
                math.lgamma(self._alpha0 + 0.5 * r + 0.5) - math.lgamma(self._alpha0 + 0.5 * r)
                for r in range(self._max_r + 2)
            ],
            dtype=np.float64,
        )
        self.reset()

    def reset(self) -> None:
        """Reset run-length posterior to fresh regime (e.g. start of series or after data gap)."""
        self._r_probs = np.array([1.0], dtype=np.float64)
        self._mu = np.array([self._mu0], dtype=np.float64)
        self._kappa = np.array([self._kappa0], dtype=np.float64)
        self._alpha = np.array([self._alpha0], dtype=np.float64)
        self._beta = np.array([self._beta0], dtype=np.float64)

    def _student_t_pdf(
        self,
        x: float,
        mu: np.ndarray,
        kappa: np.ndarray,
        alpha: np.ndarray,
        beta: np.ndarray,
    ) -> np.ndarray:
        """Vectorized Student-t predictive density for NIG sufficient statistics."""
        df = 2.0 * alpha
        scale_sq = (beta * (kappa + 1.0)) / (alpha * kappa)
        scale_sq = np.maximum(scale_sq, 1e-18)
        z_sq = ((x - mu) ** 2) / (df * scale_sq)
        half_df_p1 = alpha + 0.5
        log_norm = self._log_norm_table[: len(alpha)]
        log_pdf = log_norm - 0.5 * np.log(df * math.pi * scale_sq) - half_df_p1 * np.log1p(z_sq)
        # Shift for numerical stability (common constant cancels upon normalization)
        max_lp = float(np.max(log_pdf))
        return np.exp(np.clip(log_pdf - max_lp, -700.0, 0.0))

    def step(self, x: float) -> tuple[int, float]:
        """Advance one bar causally and return ``(regime_age, changepoint_prob)``."""
        if not math.isfinite(x):
            map_r = int(np.argmax(self._r_probs))
            return map_r, float(self._r_probs[0])

        pred = self._student_t_pdf(x, self._mu, self._kappa, self._alpha, self._beta)
        weighted = self._r_probs * pred

        growth_probs = weighted * (1.0 - self._hazard)
        cp_prob_unnorm = float(np.sum(weighted) * self._hazard)

        new_r_probs = np.empty(min(len(self._r_probs) + 1, self._max_r + 1), dtype=np.float64)
        new_r_probs[0] = cp_prob_unnorm
        keep_growth = len(new_r_probs) - 1
        new_r_probs[1:] = growth_probs[:keep_growth]

        total = float(np.sum(new_r_probs))
        if not math.isfinite(total) or total <= 0.0:
            self.reset()
            return 0, 1.0
        new_r_probs /= total

        # Conjugate NIG posterior update for each surviving run length
        mu_prev = self._mu[:keep_growth]
        kappa_prev = self._kappa[:keep_growth]
        alpha_prev = self._alpha[:keep_growth]
        beta_prev = self._beta[:keep_growth]

        kappa_next = kappa_prev + 1.0
        mu_next = (kappa_prev * mu_prev + x) / kappa_next
        alpha_next = alpha_prev + 0.5
        beta_next = beta_prev + 0.5 * (kappa_prev / kappa_next) * ((x - mu_prev) ** 2)

        self._r_probs = new_r_probs
        self._mu = np.concatenate(([self._mu0], mu_next))
        self._kappa = np.concatenate(([self._kappa0], kappa_next))
        self._alpha = np.concatenate(([self._alpha0], alpha_next))
        self._beta = np.concatenate(([self._beta0], beta_next))

        map_r = int(np.argmax(self._r_probs))
        return map_r, float(self._r_probs[0])

    def run_probability_at_most(self, k: int) -> float:
        """Cumulative *filtered* mass, after truncation and renormalization."""
        if type(k) is not int or not 0 <= k <= self._max_r:
            raise ValueError("invalid run length")
        return min(1.0, math.fsum(self._r_probs[:k + 1]))


def compute_causal_atr_percentile(atr_values: np.ndarray, window: int) -> np.ndarray:
    """Strictly causal rolling percentile rank (0..100) of ``atr_values[t]`` over ``[t-window+1 .. t]``."""
    n = len(atr_values)
    out = np.full(n, np.nan, dtype=np.float64)
    w = int(window)
    for t in range(n):
        val = float(atr_values[t])
        if not math.isfinite(val):
            continue
        start = max(0, t - w + 1)
        seg = atr_values[start : t + 1]
        finite_seg = seg[np.isfinite(seg)]
        if finite_seg.size < w:
            continue
        # Fraction of past `w` values strictly <= current value (in 0..100)
        rank = float(np.sum(finite_seg <= val)) / float(finite_seg.size) * 100.0
        out[t] = rank
    return out


def compute_causal_regime_series(
    series: OHLCVSeries,
    config: ExpectancyStrategyConfig,
    *,
    tradable_mask: np.ndarray | None = None,
) -> tuple[np.ndarray, list[RegimeSnapshot]]:
    """Compute strictly causal ATR(14), ATR percentile, and BOCPD regime snapshots for a series."""
    n = len(series)
    atr_arr = compute_atr(series.high, series.low, series.close, length=config.atr_period)
    atr_pct_arr = compute_causal_atr_percentile(atr_arr, config.atr_percentile_window)

    detector = BayesianChangePointDetector(
        hazard_lambda=config.bocpd_hazard_lambda,
        max_run_length=config.bocpd_max_run_length,
        prior_mu=config.bocpd_prior_mu,
        prior_kappa=config.bocpd_prior_kappa,
        prior_alpha=config.bocpd_prior_alpha,
        prior_beta=config.bocpd_prior_beta,
    )
    bar_ms = int(series.timeframe_minutes) * MINUTE_MS
    snapshots: list[RegimeSnapshot] = []
    prev_close: float | None = None
    prev_atr: float | None = None

    for t in range(n):
        is_gap = t > 0 and int(series.ts[t] - series.ts[t - 1]) > bar_ms
        is_tradable = True if tradable_mask is None else bool(tradable_mask[t])

        if is_gap:
            detector.reset()
            prev_close = None
            prev_atr = None

        cur_close = float(series.close[t])
        cur_atr = float(atr_arr[t])
        cur_pct = float(atr_pct_arr[t])

        obs = math.nan
        if is_tradable:
            if config.bocpd_observation is BocpdObservationMode.LOG_RETURN:
                if prev_close is not None and prev_close > 0.0 and cur_close > 0.0:
                    obs = math.log(cur_close / prev_close)
            else:
                if (
                    prev_atr is not None
                    and math.isfinite(prev_atr)
                    and prev_atr > 0.0
                    and math.isfinite(cur_atr)
                    and cur_atr > 0.0
                ):
                    obs = math.log(cur_atr / prev_atr)

        if config.enable_bocpd and math.isfinite(obs):
            age, cp_prob = detector.step(obs)
        elif config.enable_bocpd:
            age, cp_prob = 0, 1.0
        else:
            age, cp_prob = 0, 0.0

        snapshots.append(
            RegimeSnapshot(
                atr=cur_atr,
                atr_percentile=cur_pct,
                volatility_bucket=classify_volatility_bucket(cur_pct),
                regime_age=age,
                regime_age_bucket=classify_regime_age_bucket(age),
                changepoint_prob=cp_prob,
            )
        )

        if is_tradable and math.isfinite(cur_close) and cur_close > 0.0:
            prev_close = cur_close
        if is_tradable and math.isfinite(cur_atr) and cur_atr > 0.0:
            prev_atr = cur_atr

    return atr_arr, snapshots


__all__ = [
    "BayesianChangePointDetector",
    "RegimeAgeBucket",
    "RegimeSnapshot",
    "VolatilityBucket",
    "classify_regime_age_bucket",
    "classify_volatility_bucket",
    "compute_causal_atr_percentile",
    "compute_causal_regime_series",
]
