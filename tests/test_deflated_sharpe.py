"""Tests for the Deflated Sharpe Ratio implementation (Bailey & LP 2014)."""

import math
import random
from statistics import NormalDist

import pytest

from sigforge.layer7_evolution.research.deflated_sharpe import (
    DeflatedSharpeError,
    evaluate_deflated_sharpe,
    evaluate_deflated_sharpe_from_stats,
    expected_maximum_sharpe,
    kurtosis,
    sharpe_ratio,
    sharpe_std_error,
    skewness,
)


def test_moments_match_reference_values():
    rng = random.Random(7)
    returns = [rng.gauss(0.001, 0.02) for _ in range(500)]
    mean = sum(returns) / len(returns)
    m2 = sum((r - mean) ** 2 for r in returns) / len(returns)
    m3 = sum((r - mean) ** 3 for r in returns) / len(returns)
    m4 = sum((r - mean) ** 4 for r in returns) / len(returns)
    assert sharpe_ratio(returns) == pytest.approx(mean / _sample_std(returns), rel=1e-9)
    assert skewness(returns) == pytest.approx(m3 / m2**1.5, rel=1e-9)
    assert kurtosis(returns) == pytest.approx(m4 / m2**2, rel=1e-9)


def _sample_std(values):
    n = len(values)
    mean = sum(values) / n
    return math.sqrt(sum((v - mean) ** 2 for v in values) / (n - 1))


def test_dsr_matches_manual_psr_formula():
    # Closed-form check: SR=0.15, skew=0, kurt=3 (normal), n=100, 1 trial.
    # PSR = Phi((SR - SR*) / sigma(SR)), sigma(SR) already carries the 1/(n-1).
    res = evaluate_deflated_sharpe_from_stats(
        observed_sharpe=0.15,
        skewness_value=0.0,
        kurtosis_value=3.0,
        sample_length=100,
        number_of_trials=1,
    )
    sigma = math.sqrt((1 - 0 + (3 - 1) / 4 * 0.15**2) / 99)
    expected = NormalDist().cdf(0.15 / sigma)
    assert res.deflated_sharpe_ratio == pytest.approx(expected, rel=1e-9)
    assert res.deflated_sharpe_ratio == pytest.approx(0.93111, abs=1e-4)
    assert res.p_value == pytest.approx(1 - expected, rel=1e-9)
    assert res.expected_maximum_sharpe == 0.0  # single trial, zero benchmark


@pytest.mark.parametrize(
    ("sr", "skew", "kurt", "n", "trials"),
    [(0.15, 0.0, 3.0, 100, 1), (0.08, -0.4, 5.0, 365, 20), (0.02, 0.3, 4.0, 60, 3)],
)
def test_dsr_matches_vectorbt_and_lean_forms(sr, skew, kurt, n, trials):
    # vectorbt returns/metrics.py::deflated_sharpe_ratio:
    #   Phi((SR - SR0) * sqrt(T - 1) / sqrt(1 - skew*SR + (kurt - 1)/4 * SR^2))
    # LEAN Common/Statistics/Statistics.cs::ProbabilisticSharpeRatio:
    #   Phi((SR - SR0) / sqrt((1 - skew*SR + (kurt - 1)/4 * SR^2) / (n - 1)))
    res = evaluate_deflated_sharpe_from_stats(
        observed_sharpe=sr,
        skewness_value=skew,
        kurtosis_value=kurt,
        sample_length=n,
        number_of_trials=trials,
    )
    sr0 = res.expected_maximum_sharpe
    v = 1 - skew * sr + (kurt - 1) / 4 * sr**2
    vectorbt_form = NormalDist().cdf((sr - sr0) * math.sqrt(n - 1) / math.sqrt(v))
    lean_form = NormalDist().cdf((sr - sr0) / math.sqrt(v / (n - 1)))
    assert res.deflated_sharpe_ratio == pytest.approx(vectorbt_form, rel=1e-9)
    assert res.deflated_sharpe_ratio == pytest.approx(lean_form, rel=1e-9)


def test_dsr_is_not_saturated_for_a_modest_sharpe():
    # SR = 0.1 per period over 253 periods is roughly a 1.6 t-stat, not a certainty.
    res = evaluate_deflated_sharpe_from_stats(
        observed_sharpe=0.1,
        skewness_value=0.0,
        kurtosis_value=3.0,
        sample_length=253,
        number_of_trials=1,
    )
    assert 0.90 < res.deflated_sharpe_ratio < 0.97


def test_more_trials_deflate_dsr():
    rng = random.Random(11)
    returns = [rng.gauss(0.0002, 0.01) for _ in range(120)]
    few = evaluate_deflated_sharpe(returns, number_of_trials=1)
    many = evaluate_deflated_sharpe(returns, number_of_trials=1000)
    assert few.deflated_sharpe_ratio > many.deflated_sharpe_ratio
    assert many.expected_maximum_sharpe > few.expected_maximum_sharpe


def test_negative_skew_lowers_dsr_positive_skew_raises():
    base = dict(sample_length=30, number_of_trials=1)
    low = evaluate_deflated_sharpe_from_stats(observed_sharpe=0.05, skewness_value=-1.0, kurtosis_value=3.0, **base)
    high = evaluate_deflated_sharpe_from_stats(observed_sharpe=0.05, skewness_value=1.0, kurtosis_value=3.0, **base)
    assert high.deflated_sharpe_ratio > low.deflated_sharpe_ratio


def test_significance_flag_follows_alpha():
    res = evaluate_deflated_sharpe_from_stats(
        observed_sharpe=0.05,
        skewness_value=0.0,
        kurtosis_value=3.0,
        sample_length=30,
        number_of_trials=5000,
    )
    assert res.is_statistically_significant is False


def test_fail_closed_inputs():
    with pytest.raises(DeflatedSharpeError):
        evaluate_deflated_sharpe([0.1, 0.2], number_of_trials=0)
    with pytest.raises(DeflatedSharpeError):
        evaluate_deflated_sharpe([0.1], number_of_trials=1)
    with pytest.raises(DeflatedSharpeError):
        evaluate_deflated_sharpe([0.1, 0.1, 0.1], number_of_trials=1)  # zero dispersion
    with pytest.raises(DeflatedSharpeError):
        evaluate_deflated_sharpe_from_stats(
            observed_sharpe=0.1, skewness_value=0.0, kurtosis_value=3.0,
            sample_length=1, number_of_trials=1,
        )


def test_expected_max_sharpe_monotonic_in_trials():
    prev = -math.inf
    for n in (2, 10, 100, 10000):
        val = expected_maximum_sharpe(number_of_trials=n, sharpe_variance=1.0)
        assert val > prev
        prev = val
