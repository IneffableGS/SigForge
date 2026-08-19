from __future__ import annotations

from sigforge.layer2_forecast.training.purged_cv import walkforward_oos_indices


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
