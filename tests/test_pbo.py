"""Probability of Backtest Overfitting via CSCV (Bailey, Borwein, Lopez de Prado & Zhu)."""

import random

import pytest

from sigforge.layer7_evolution.research.pbo import PBOError, probability_of_backtest_overfitting


def _matrix(t: int, n: int, *, seed: int, drift_col: int | None = None, drift: float = 0.0):
    rng = random.Random(seed)
    return [
        [rng.gauss(drift if j == drift_col else 0.0, 0.01) for j in range(n)]
        for _ in range(t)
    ]


def test_a_truly_superior_configuration_is_not_overfit():
    res = probability_of_backtest_overfitting(_matrix(480, 10, seed=1, drift_col=3, drift=0.004), n_blocks=8)
    assert res.pbo <= 0.05
    assert res.n_combinations == 70  # C(8, 4)


def test_pure_noise_configurations_are_overfit_about_half_the_time():
    # One draw varies a lot (the 70 splits are strongly correlated); the
    # expectation under pure noise is 0.5, so test the mean over seeds.
    values = [probability_of_backtest_overfitting(_matrix(480, 50, seed=s), n_blocks=8).pbo
              for s in range(2, 12)]
    assert 0.4 <= sum(values) / len(values) <= 0.6


def test_result_is_deterministic():
    m = _matrix(240, 8, seed=3)
    assert probability_of_backtest_overfitting(m, n_blocks=6) == probability_of_backtest_overfitting(m, n_blocks=6)


@pytest.mark.parametrize(
    ("matrix", "blocks"),
    [
        ([[0.0, 0.1]] * 10, 3),       # odd number of blocks
        ([[0.0, 0.1]] * 5, 8),        # fewer rows than blocks
        ([[0.0]] * 40, 4),            # a single configuration
        ([[0.0, 0.1], [0.0]] * 20, 4),  # ragged rows
    ],
)
def test_invalid_inputs_fail_closed(matrix, blocks):
    with pytest.raises(PBOError):
        probability_of_backtest_overfitting(matrix, n_blocks=blocks)
