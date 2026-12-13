"""Exercise row-based splitters against actual feature and label clocks."""

from __future__ import annotations

import math
from unittest.mock import patch

import pytest

from sigforge.contracts.feature_label_time import (
    FeatureLabelTimeRecord,
    validate_feature_label_times,
    validate_train_test_time_isolation,
)
from sigforge.layer2_forecast.training.purged_cv import (
    combinatorial_purged_cv_splits,
    cpcv_path_count,
    purged_kfold_splits,
)


def _row(t: int, horizon: int = 1) -> FeatureLabelTimeRecord:
    return FeatureLabelTimeRecord(t, t, t + horizon)


def test_fold_training_starts_no_earlier_than_last_test_label() -> None:
    # The last held-out row i consumes [i, i+3). A zero requested
    # embargo still has to exclude decisions i+1 and i+2.
    rows = [_row(i, 3) for i in range(61)]
    folds = purged_kfold_splits(len(rows), n_splits=6, label_horizon=3)
    assert folds[0].train_after_indices[0] == 13
    combinations = combinatorial_purged_cv_splits(len(rows), n_groups=6, k_test_groups=2, label_horizon=3)
    for split in [*folds, *combinations]:
        assert split.embargo_bars == 2
        for train in split.train_indices:
            for test in split.test_indices:
                assert train + 3 <= test or test + 3 <= train
        isolation = validate_train_test_time_isolation(
            [rows[i] for i in split.train_indices], [rows[i] for i in split.test_indices]
        )
        assert isolation.valid, isolation.violations


def test_disjoint_test_intervals_preserve_clean_middle_and_check_both_boundaries() -> None:
    # Reversed test order, nested and duplicate-start intervals. The first
    # outer label remains unresolved longer than its two neighbours.
    test = [_row(40, 5), _row(12, 1), _row(10, 10), _row(10, 1)]
    middle = _row(22, 18)
    result = validate_train_test_time_isolation([middle, _row(47)], test, embargo_ms=2)
    assert result.valid, result.violations
    # Old feature from inside the embargo and label reaching into the next
    # test block are independent violations even for the same training row.
    breach = FeatureLabelTimeRecord(21, 23, 41)
    bad = validate_train_test_time_isolation([breach], test, embargo_ms=2)
    by_code = {v["code"]: v for v in bad.violations}
    assert by_code["POST_TEST_EMBARGO_BREACH"]["required_after_ms"] == 22
    assert by_code["PRE_TEST_LABEL_OVERLAP"]["test_decision_start_ms"] == 40


def test_invalid_clock_cannot_pass_through_unordered_comparisons() -> None:
    for value in (math.nan, math.inf, True, None, "5", 1.25):
        malformed = FeatureLabelTimeRecord(0, value, 10)
        check = validate_feature_label_times([malformed])
        assert not check.valid
        assert check.violations[0]["code"] == "INVALID_TIMESTAMP"
        assert not validate_train_test_time_isolation([_row(1)], [malformed]).valid
    with pytest.raises(ValueError, match="embargo_ms"):
        validate_train_test_time_isolation([_row(10)], [_row(2)], embargo_ms=math.nan)


def test_cpcv_preflights_split_and_retained_index_counts() -> None:
    # Counting paths does not materialize splits and has its own semantics.
    assert cpcv_path_count(32, 16) == math.comb(31, 15)
    with patch("sigforge.layer2_forecast.training.purged_cv.itertools.combinations",
               side_effect=AssertionError("must reject before enumeration")):
        with pytest.raises(ValueError, match="SPLIT_INDEX_BUDGET"):
            combinatorial_purged_cv_splits(32, n_groups=32, k_test_groups=16)
        with pytest.raises(ValueError, match="SPLIT_INDEX_BUDGET"):
            combinatorial_purged_cv_splits(525_600, n_groups=6, k_test_groups=2)
