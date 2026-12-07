"""Unit tests for CPCV boundary hygiene and econometric primitive precision."""

from __future__ import annotations

import math

import numpy as np
import pytest

from sigforge.contracts.feature_label_time import (
    FeatureLabelTimeRecord,
    validate_train_test_time_isolation,
)
from sigforge.layer2_forecast.training.purged_cv import (
    combinatorial_purged_cv_splits,
    cpcv_path_count,
)
from sigforge.layer7_evolution.research.cointegration import (
    adf_test,
    engle_granger_test,
    estimate_ols_hedge_ratio,
    estimate_ou_half_life,
    johansen_trace_test,
    kpss_test,
)


def test_cpcv_path_count_and_adjacent_non_adjacent_boundaries() -> None:
    n_rows = 60
    n_groups = 6
    k_test = 2
    label_horizon = 3
    purge_gap = 2  # effective purge must be max(2, 3) = 3
    embargo_bars = 4

    splits = combinatorial_purged_cv_splits(
        n_rows,
        n_groups=n_groups,
        k_test_groups=k_test,
        label_horizon=label_horizon,
        purge_gap=purge_gap,
        embargo_bars=embargo_bars,
    )
    assert len(splits) == math.comb(n_groups, k_test) == 15
    assert cpcv_path_count(n_groups, k_test) == math.comb(n_groups - 1, k_test - 1) == 5

    # Every group appears in test sets across all splits exactly cpcv_path_count times
    group_counts = [0] * n_groups
    for sp in splits:
        for g in sp.test_groups:
            group_counts[g] += 1
    assert group_counts == [cpcv_path_count(n_groups, k_test)] * n_groups

    # Verify both adjacent (1, 2) and non-adjacent (1, 4) test-group boundaries
    by_groups = {sp.test_groups: sp for sp in splits}
    adj = by_groups[(1, 2)]
    non_adj = by_groups[(1, 4)]

    # Each of the 6 groups has exact size 10: [0,10), [10,20), [20,30), [30,40), [40,50), [50,60)
    assert adj.test_indices == tuple(range(10, 30))
    assert adj.purged_indices == (7, 8, 9)
    assert adj.embargoed_indices == (30, 31, 32, 33)
    assert adj.train_indices == tuple(range(0, 7)) + tuple(range(34, 60))

    assert non_adj.test_indices == tuple(range(10, 20)) + tuple(range(40, 50))
    assert non_adj.purged_indices == (7, 8, 9, 37, 38, 39)
    assert non_adj.embargoed_indices == (20, 21, 22, 23, 50, 51, 52, 53)
    assert non_adj.train_indices == (
        tuple(range(0, 7)) + tuple(range(24, 37)) + tuple(range(54, 60))
    )

    for sp in splits:
        tr, te, pg, em = set(sp.train_indices), set(sp.test_indices), set(sp.purged_indices), set(sp.embargoed_indices)
        assert tr.isdisjoint(te)
        assert tr.isdisjoint(pg)
        assert tr.isdisjoint(em)
        assert te.isdisjoint(pg)
        assert te.isdisjoint(em)
        assert (tr | te | pg | em) == set(range(n_rows))
        assert sp.purge_gap == 3
        assert sp.embargo_bars == 4
        assert sp.label_horizon == 3

    # Also verify k_test=3 non-adjacent (0, 2, 4) edge boundaries (start=0 & end=n_rows)
    splits_k3 = combinatorial_purged_cv_splits(
        n_rows, n_groups=6, k_test_groups=3, label_horizon=2, purge_gap=2, embargo_bars=3
    )
    assert len(splits_k3) == math.comb(6, 3) == 20
    assert cpcv_path_count(6, 3) == 10
    s024 = next(sp for sp in splits_k3 if sp.test_groups == (0, 2, 4))
    assert s024.purged_indices == (18, 19, 38, 39)  # group 0 starts at 0 -> no negative indices
    assert s024.embargoed_indices == (10, 11, 12, 30, 31, 32, 50, 51, 52)
    assert min(s024.train_indices) >= 0 and max(s024.train_indices) < n_rows

    # Verify three-clock causal isolation on adjacent split with embargo_bars >= label_horizon + 2
    step_ms = 3_600_000
    t0 = 1_704_067_200_000
    recs = [
        FeatureLabelTimeRecord(
            feature_available_ts_ms=t0 + i * step_ms,
            decision_ts_ms=t0 + i * step_ms,
            label_realized_ts_ms=t0 + (i + label_horizon) * step_ms,
            record_id=f"r:{i}",
        )
        for i in range(n_rows)
    ]
    adj_strict = next(
        sp
        for sp in combinatorial_purged_cv_splits(
            n_rows, n_groups=6, k_test_groups=2, label_horizon=label_horizon, embargo_bars=label_horizon + 2
        )
        if sp.test_groups == (1, 2)
    )
    iso = validate_train_test_time_isolation(
        [recs[i] for i in adj_strict.train_indices],
        [recs[i] for i in adj_strict.test_indices],
        embargo_ms=2 * step_ms,
    )
    assert iso.valid is True


def test_econometric_critical_values_ou_accuracy_and_multivariate_johansen() -> None:
    rng = np.random.default_rng(12345)
    n = 400

    # 1. Pure random walk vs known OU / AR(1) process (phi = 0.7 => theta = -ln(0.7) ≈ 0.3567, half_life ≈ 1.943)
    rw = np.cumsum(rng.normal(0.0, 1.0, size=n))
    assert adf_test(rw).is_stationary_5pct is False
    assert kpss_test(rw).is_stationary_5pct is False

    phi = 0.7
    true_theta = -math.log(phi)
    true_hl = math.log(2.0) / true_theta
    ou_series = np.zeros(n, dtype=np.float64)
    eps = rng.normal(0.0, 0.4, size=n)
    for t in range(1, n):
        ou_series[t] = phi * ou_series[t - 1] + eps[t]

    assert adf_test(ou_series).is_stationary_5pct is True
    assert kpss_test(ou_series).is_stationary_5pct is True
    ou_est = estimate_ou_half_life(ou_series, dt=1.0)
    assert ou_est.is_mean_reverting is True
    assert ou_est.theta == pytest.approx(true_theta, rel=0.35)
    assert ou_est.half_life == pytest.approx(true_hl, rel=0.35)

    # 2. Engle-Granger MUST use stricter 2-var cointegration MacKinnon CVs than ordinary univariate ADF
    x = 50.0 + np.cumsum(rng.normal(0.0, 0.8, size=n))
    y = 3.5 + 2.25 * x + ou_series
    ols = estimate_ols_hedge_ratio(y, x)
    assert ols.beta == pytest.approx(2.25, abs=0.05)
    assert ols.alpha == pytest.approx(3.5, abs=1.0)

    eg = engle_granger_test(y, x)
    adf_const = adf_test(eg.residuals, lags=eg.lags_used, include_constant=True)
    adf_noconst = adf_test(eg.residuals, lags=eg.lags_used, include_constant=False)
    for level in ("1%", "5%", "10%"):
        assert eg.critical_values[level] < adf_const.critical_values[level]
        assert eg.critical_values[level] < adf_noconst.critical_values[level]
    # Check exact MacKinnon (2010) 2-var response surface at eg.n_obs
    expected_5pct = round(-3.33613 - 6.1101 / eg.n_obs - 6.823 / (eg.n_obs**2), 6)
    assert eg.critical_values["5%"] == expected_5pct
    assert eg.is_cointegrated_5pct is True
    assert eg.is_cointegrated_1pct is True

    # Independent random walks must not be flagged cointegrated
    ind1 = 100.0 + np.cumsum(rng.normal(0.0, 1.0, size=n))
    ind2 = 100.0 + np.cumsum(rng.normal(0.0, 1.0, size=n))
    assert engle_granger_test(ind1, ind2).is_cointegrated_5pct is False
    assert johansen_trace_test(np.column_stack([ind1, ind2])).cointegration_rank_5pct == 0

    # 3. Johansen 2-var (rank=1, eigenvector ~ [1.0, -2.25]) and 3-var (rank=2 & rank=1)
    joh2 = johansen_trace_test(np.column_stack([y, x]))
    assert joh2.cointegration_rank_5pct == 1
    assert joh2.first_cointegrating_vector is not None
    assert joh2.first_cointegrating_vector[0] == pytest.approx(1.0)
    assert joh2.first_cointegrating_vector[1] == pytest.approx(-2.25, abs=0.15)

    # 3-var with 1 common random walk -> 2 independent cointegrating relations (rank == 2)
    u1 = np.zeros(n)
    u2 = np.zeros(n)
    e1, e2 = rng.normal(0.0, 0.3, size=n), rng.normal(0.0, 0.3, size=n)
    for t in range(1, n):
        u1[t] = 0.55 * u1[t - 1] + e1[t]
        u2[t] = 0.60 * u2[t - 1] + e2[t]
    common = 80.0 + np.cumsum(rng.normal(0.0, 0.8, size=n))
    s1 = common + u1
    s2 = 1.4 * common + u2
    s3 = 0.8 * common + rng.normal(0.0, 0.25, size=n)
    joh3_r2 = johansen_trace_test(np.column_stack([s1, s2, s3]))
    assert joh3_r2.cointegration_rank_5pct == 2

    # 3-var with 2 independent random walks -> 1 cointegrating relation (rank == 1)
    rw_a = 80.0 + np.cumsum(rng.normal(0.0, 0.9, size=n))
    rw_b = 60.0 + np.cumsum(rng.normal(0.0, 0.9, size=n))
    combo = 0.7 * rw_a + 1.3 * rw_b + u1
    joh3_r1 = johansen_trace_test(np.column_stack([combo, rw_a, rw_b]))
    assert joh3_r1.cointegration_rank_5pct == 1
