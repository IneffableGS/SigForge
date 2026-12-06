from __future__ import annotations

import pytest

from sigforge.layer2_forecast.training.purged_cv import (
    effective_purge_gap,
    purged_kfold_splits,
    walkforward_oos_indices,
)


def test_canonical_walkforward_step_six_purge_26():
    pairs = walkforward_oos_indices(
        n_rows=300,
        min_train_samples=60,
        step=6,
        purge_gap=26,
    )
    assert pairs
    test_indices = [test_i for _, test_i in pairs]
    assert all(b - a == 6 for a, b in zip(test_indices, test_indices[1:]))
    assert all(train_end <= test_i - 26 for train_end, test_i in pairs)


def test_walkforward_label_horizon_enforcement():
    assert effective_purge_gap(purge_gap=2, label_horizon=6) == 6
    with pytest.raises(ValueError, match="PURGE_GAP_BELOW_LABEL_HORIZON"):
        walkforward_oos_indices(
            n_rows=100,
            min_train_samples=30,
            step=5,
            purge_gap=2,
            label_horizon=6,
        )
    pairs = walkforward_oos_indices(
        n_rows=100,
        min_train_samples=30,
        step=5,
        purge_gap=6,
        label_horizon=6,
    )
    assert pairs and all(train_end <= test_i - 6 for train_end, test_i in pairs)


def test_purged_kfold_splits_have_pre_test_purge_and_post_test_embargo():
    n_rows = 103
    splits = purged_kfold_splits(
        n_rows,
        n_splits=5,
        label_horizon=4,
        purge_gap=2,
        embargo_bars=6,
    )
    assert len(splits) == 5
    covered_test: list[int] = []
    for sp in splits:
        assert sp.purge_gap == 4  # max(purge_gap=2, label_horizon=4)
        assert sp.embargo_bars == 6
        train_set = set(sp.train_indices)
        test_set = set(sp.test_indices)
        purged_set = set(sp.purged_indices)
        embargo_set = set(sp.embargoed_indices)

        # Disjointness
        assert train_set.isdisjoint(test_set)
        assert train_set.isdisjoint(purged_set)
        assert train_set.isdisjoint(embargo_set)
        assert purged_set.isdisjoint(test_set)
        assert embargo_set.isdisjoint(test_set)

        # Purge is strictly BEFORE test_start; embargo is strictly AFTER test_end
        if sp.purged_indices:
            assert max(sp.purged_indices) < sp.test_start
        if sp.embargoed_indices:
            assert min(sp.embargoed_indices) >= sp.test_end
            assert max(sp.embargoed_indices) < sp.test_end + 6
        if sp.train_after_indices:
            assert min(sp.train_after_indices) >= sp.test_end + 6

        # Full partition of [0, n_rows)
        assert len(train_set | test_set | purged_set | embargo_set) == n_rows
        covered_test.extend(sp.test_indices)

    assert sorted(covered_test) == list(range(n_rows))

    pct_splits = purged_kfold_splits(100, n_splits=4, label_horizon=2, embargo_pct=0.05)
    assert pct_splits[0].embargo_bars == 5
    assert pct_splits[0].embargoed_indices == (25, 26, 27, 28, 29)
