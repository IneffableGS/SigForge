"""Tests for per-window claim statistics (ADR-0514 / EP1 Phase 11 I4).

HG-3: each OOS cycle computes its own bootstrap CI; cross-cycle pooling is
impossible (no pooling API). Deterministic with fixed seeds.
"""

from __future__ import annotations

import sigforge.layer7_evolution.alpha.claim_stats as claim_stats_module
from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy
from sigforge.layer7_evolution.alpha.claim_stats import (
    WindowClaimStats,
    decide_falsified,
    evaluate_window,
    normalize_ics,
    window_claim_stats,
)

POLICY = ClaimPolicy()


def test_direction_normalization_via_canonical() -> None:
    assert normalize_ics([0.05, -0.02], "short") == [-0.05, 0.02]
    assert normalize_ics([0.05, -0.02], "long") == [0.05, -0.02]


def _ok_stats() -> WindowClaimStats:
    return WindowClaimStats(
        ic_mean=0.05,
        ic_ir=0.5,
        hit_rate=0.6,
        stability=0.7,
        ci_lower=0.02,
        ci_upper=0.08,
        sample_n=210,
    )


def test_window_gate_all_conditions_and() -> None:
    ok = _ok_stats()
    assert evaluate_window(ok, ok.ic_mean, (-0.02, 0.02), POLICY) is True
    bad = [
        WindowClaimStats(0.05, 0.5, 0.6, 0.7, 0.02, 0.08, 199),
        WindowClaimStats(0.05, 0.29, 0.6, 0.7, 0.02, 0.08, 210),
        WindowClaimStats(0.05, 0.5, 0.52, 0.7, 0.02, 0.08, 210),
        WindowClaimStats(0.05, 0.5, 0.6, 0.59, 0.02, 0.08, 210),
        WindowClaimStats(0.05, 0.5, 0.6, 0.7, 0.0, 0.08, 210),
        WindowClaimStats(0.01, 0.5, 0.6, 0.7, 0.02, 0.08, 210),
    ]
    for stats in bad:
        assert (
            evaluate_window(stats, stats.ic_mean, (-0.02, 0.02), POLICY) is False
        )


def test_ci_per_window_isolated() -> None:
    positive = window_claim_stats([0.05] * 210, POLICY, window_seed=1)
    negative = window_claim_stats([-0.05] * 210, POLICY, window_seed=1)
    assert positive.ci_lower > 0.0
    assert negative.ci_lower < 0.0


def test_no_cross_cycle_pooling_api() -> None:
    assert not hasattr(claim_stats_module, "pool")
    assert not any("pool" in name for name in dir(claim_stats_module))


def test_ci_deterministic_same_seed() -> None:
    ics = [0.03 + (i % 7) * 0.002 for i in range(210)]
    first = window_claim_stats(ics, POLICY, window_seed=42)
    second = window_claim_stats(ics, POLICY, window_seed=42)
    assert first.ci_lower == second.ci_lower
    assert first.ci_upper == second.ci_upper


def test_falsified_when_ci_upper_below_zero_or_in_noise_band() -> None:
    negative = WindowClaimStats(-0.05, 0.5, 0.4, 0.7, -0.08, -0.02, 210)
    assert decide_falsified(negative, -0.05, (-0.02, 0.02)) is True
    noise = WindowClaimStats(0.0, 0.5, 0.5, 0.7, -0.02, 0.02, 210)
    assert decide_falsified(noise, 0.0, (-0.02, 0.02)) is True
    healthy = _ok_stats()
    assert decide_falsified(healthy, 0.05, (-0.02, 0.02)) is False
