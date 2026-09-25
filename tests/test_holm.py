"""Holm step-down multiple testing correction (RG-06, Human Gate 2026-09-17).

Tests the canonical Holm-Bonferroni step-down procedure.
No statistical semantics are invented: this is the standard textbook algorithm.
"""

from __future__ import annotations

import pytest

from sigforge.application.multiplicity_governance import (
    holm_step_down,
    one_sided_p_value,
)


class TestHolmStepDown:
    def test_single_test_significant(self):
        assert holm_step_down([0.03], alpha=0.05) == [True]

    def test_single_test_not_significant(self):
        assert holm_step_down([0.06], alpha=0.05) == [False]

    def test_all_significant(self):
        assert holm_step_down([0.04, 0.01, 0.02], alpha=0.05) == [True, True, True]

    def test_step_down_stops_at_first_failure(self):
        """rank 1: 0.04 > 0.025 (= 0.05/2) -> STOP."""
        assert holm_step_down([0.06, 0.01, 0.04], alpha=0.05) == [False, True, False]

    def test_step_down_preserves_original_order(self):
        assert holm_step_down([0.06, 0.01, 0.04], alpha=0.05) == [False, True, False]

    def test_empty_list(self):
        assert holm_step_down([], alpha=0.05) == []

    def test_single_test_boundary(self):
        assert holm_step_down([0.05], alpha=0.05) == [True]

    def test_very_small_p_values(self):
        assert holm_step_down([1e-10, 1e-8], alpha=0.05) == [True, True]

    def test_all_above_threshold(self):
        assert holm_step_down([0.6, 0.7, 0.8], alpha=0.05) == [False, False, False]

    def test_ties(self):
        assert holm_step_down([0.02, 0.02], alpha=0.05) == [True, True]

    def test_five_tests_mixed(self):
        pvals = [0.02, 0.005, 0.06, 0.01, 0.03]
        expected = [False, True, False, True, False]
        assert holm_step_down(pvals, alpha=0.05) == expected


class TestOneSidedPValue:
    def test_positive_mean_small_p(self):
        p = one_sided_p_value(mean_bps=30.0, std_bps=100.0, n=100)
        assert 0 < p < 0.5

    def test_zero_mean_p_half(self):
        p = one_sided_p_value(mean_bps=0.0, std_bps=100.0, n=100)
        assert p == pytest.approx(0.5)

    def test_negative_mean_large_p(self):
        p = one_sided_p_value(mean_bps=-30.0, std_bps=100.0, n=100)
        assert p > 0.5

    def test_single_observation(self):
        p = one_sided_p_value(mean_bps=30.0, std_bps=100.0, n=1)
        assert p == 1.0

    def test_zero_std(self):
        p = one_sided_p_value(mean_bps=30.0, std_bps=0.0, n=100)
        assert p == 0.0

    def test_p_monotone_in_mean(self):
        p1 = one_sided_p_value(mean_bps=10.0, std_bps=100.0, n=100)
        p2 = one_sided_p_value(mean_bps=30.0, std_bps=100.0, n=100)
        assert p2 < p1
