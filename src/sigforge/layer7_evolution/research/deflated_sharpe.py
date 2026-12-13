"""Deflated Sharpe Ratio (DSR) — Bailey & López de Prado 2014.

Implements the probabilistic Sharpe Ratio (PSR) with a benchmark Sharpe
equal to the *expected maximum Sharpe* under N independent trials
(multiple-testing deflation). Pure statistics, no network, no authority:
the result is evidence input, never a claim verdict by itself.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist, fmean, stdev
from typing import Any, Sequence


class DeflatedSharpeError(ValueError):
    """Fail-closed input error for DSR computation."""


@dataclass(frozen=True)
class DeflatedSharpeResult:
    observed_sharpe: float
    benchmark_sharpe: float
    number_of_trials: int
    sample_length: int
    skewness: float
    kurtosis: float
    expected_maximum_sharpe: float
    sharpe_std_error: float
    deflated_sharpe_ratio: float
    p_value: float
    is_statistically_significant: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "observed_sharpe": self.observed_sharpe,
            "benchmark_sharpe": self.benchmark_sharpe,
            "number_of_trials": self.number_of_trials,
            "sample_length": self.sample_length,
            "skewness": self.skewness,
            "kurtosis": self.kurtosis,
            "expected_maximum_sharpe": self.expected_maximum_sharpe,
            "sharpe_std_error": self.sharpe_std_error,
            "deflated_sharpe_ratio": self.deflated_sharpe_ratio,
            "p_value": self.p_value,
            "is_statistically_significant": self.is_statistically_significant,
        }


def sharpe_ratio(returns: Sequence[float]) -> float:
    """Per-period Sharpe ratio (mean / sample std); no annualization."""
    _require_returns(returns)
    values = [float(r) for r in returns]
    std = stdev(values)
    if std == 0.0:
        raise DeflatedSharpeError("RETURNS_ZERO_DISPERSION")
    return fmean(values) / std


def skewness(returns: Sequence[float]) -> float:
    """Fisher-Pearson g1 (population-style) skewness."""
    _require_returns(returns)
    values = [float(r) for r in returns]
    n = len(values)
    mean = fmean(values)
    m2 = sum((v - mean) ** 2 for v in values) / n
    m3 = sum((v - mean) ** 3 for v in values) / n
    if m2 == 0.0:
        raise DeflatedSharpeError("RETURNS_ZERO_DISPERSION")
    return m3 / m2**1.5


def kurtosis(returns: Sequence[float]) -> float:
    """Raw kurtosis m4/m2^2 (normal distribution == 3.0)."""
    _require_returns(returns)
    values = [float(r) for r in returns]
    n = len(values)
    mean = fmean(values)
    m2 = sum((v - mean) ** 2 for v in values) / n
    m4 = sum((v - mean) ** 4 for v in values) / n
    if m2 == 0.0:
        raise DeflatedSharpeError("RETURNS_ZERO_DISPERSION")
    return m4 / m2**2


def sharpe_std_error(
    *,
    observed_sharpe: float,
    skew: float,
    kurt: float,
    sample_length: int,
) -> float:
    """σ(SR) with skewness/kurtosis correction (Bailey & López de Prado 2014)."""
    n = int(sample_length)
    if n < 2:
        raise DeflatedSharpeError("SAMPLE_LENGTH_TOO_SMALL")
    variance = (
        1.0 - skew * observed_sharpe + ((kurt - 1.0) / 4.0) * observed_sharpe**2
    ) / (n - 1)
    if variance <= 0.0:
        raise DeflatedSharpeError("SHARPE_VARIANCE_NON_POSITIVE")
    return math.sqrt(variance)


def expected_maximum_sharpe(
    *,
    number_of_trials: int,
    sharpe_variance: float,
) -> float:
    """E[max SR] under N independent trials (Euler-Mascheroni approximation)."""
    n = number_of_trials
    if type(n) is not int or n < 1:
        raise DeflatedSharpeError("TRIALS_TOO_SMALL")
    if n > 2**53:
        raise DeflatedSharpeError("TRIAL_COUNT_OUT_OF_RANGE")
    if not math.isfinite(sharpe_variance) or sharpe_variance <= 0.0:
        raise DeflatedSharpeError("SHARPE_VARIANCE_NON_POSITIVE")
    if n == 1:
        return 0.0
    gamma = 0.5772156649015329  # Euler-Mascheroni constant
    nd = NormalDist()
    e = math.e
    z1 = -nd.inv_cdf(1.0 / n)
    z2 = -nd.inv_cdf(1.0 / (n * e))
    return math.sqrt(sharpe_variance) * ((1.0 - gamma) * z1 + gamma * z2)


def evaluate_deflated_sharpe(
    returns: Sequence[float],
    *,
    number_of_trials: int,
    benchmark_sharpe: float = 0.0,
    alpha: float = 0.05,
) -> DeflatedSharpeResult:
    """Full DSR from a per-period returns series and a trial count."""
    n_trials = number_of_trials
    if type(n_trials) is not int or n_trials < 1:
        raise DeflatedSharpeError("TRIALS_TOO_SMALL")
    if not 0.0 < float(alpha) < 1.0:
        raise DeflatedSharpeError("ALPHA_OUT_OF_RANGE")
    values = list(returns)
    _require_returns(values)
    n = len(values)
    sr = sharpe_ratio(values)
    skew = skewness(values)
    kurt = kurtosis(values)
    return _deflate(
        observed_sharpe=sr,
        skew=skew,
        kurt=kurt,
        sample_length=n,
        number_of_trials=n_trials,
        benchmark_sharpe=float(benchmark_sharpe),
        alpha=float(alpha),
    )


def evaluate_deflated_sharpe_from_stats(
    *,
    observed_sharpe: float,
    skewness_value: float,
    kurtosis_value: float,
    sample_length: int,
    number_of_trials: int,
    benchmark_sharpe: float = 0.0,
    alpha: float = 0.05,
) -> DeflatedSharpeResult:
    """DSR from pre-computed moments (contract-shaped input)."""
    return _deflate(
        observed_sharpe=float(observed_sharpe),
        skew=float(skewness_value),
        kurt=float(kurtosis_value),
        sample_length=int(sample_length),
        number_of_trials=number_of_trials,
        benchmark_sharpe=float(benchmark_sharpe),
        alpha=float(alpha),
    )


def _deflate(
    *,
    observed_sharpe: float,
    skew: float,
    kurt: float,
    sample_length: int,
    number_of_trials: int,
    benchmark_sharpe: float,
    alpha: float,
) -> DeflatedSharpeResult:
    if not 0 < alpha < 1 or not all(map(math.isfinite, (observed_sharpe, skew, kurt, benchmark_sharpe))):
        raise DeflatedSharpeError("INVALID_SHARPE_INPUT")
    sigma = sharpe_std_error(
        observed_sharpe=observed_sharpe,
        skew=skew,
        kurt=kurt,
        sample_length=sample_length,
    )
    # Single-series approximation: no empirical cross-trial SR variance is available.
    expected_max = expected_maximum_sharpe(
        number_of_trials=number_of_trials,
        sharpe_variance=sigma**2,
    ) + benchmark_sharpe
    # PSR with the deflation hurdle: DSR = Φ( (SR − SR*) / σ(SR) ), where
    # SR* = benchmark + E[max SR] under N trials. σ(SR) already carries the
    # 1/(n−1) term, so this equals Φ( (SR − SR*)·sqrt(n−1) / sqrt(1 − γ3·SR + (γ4−1)/4·SR²) ).
    dsr = NormalDist().cdf((observed_sharpe - expected_max) / sigma)
    p_value = 1.0 - dsr
    return DeflatedSharpeResult(
        observed_sharpe=observed_sharpe,
        benchmark_sharpe=benchmark_sharpe,
        number_of_trials=number_of_trials,
        sample_length=sample_length,
        skewness=skew,
        kurtosis=kurt,
        expected_maximum_sharpe=expected_max,
        sharpe_std_error=sigma,
        deflated_sharpe_ratio=dsr,
        p_value=p_value,
        is_statistically_significant=p_value < alpha,
    )


def _require_returns(returns: Sequence[float]) -> None:
    values = list(returns)
    if len(values) < 2:
        raise DeflatedSharpeError("RETURNS_TOO_SMALL")
    for value in values:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise DeflatedSharpeError("RETURNS_NON_NUMERIC")
        if not math.isfinite(float(value)):
            raise DeflatedSharpeError("RETURNS_NON_FINITE")
