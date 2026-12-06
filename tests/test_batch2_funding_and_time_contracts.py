"""Tests for Batch 2 zero-schema Python contracts: funding semantics & three-clock ML hygiene."""

from __future__ import annotations

import pytest

from sigforge.contracts.feature_label_time import (
    FeatureLabelTimeRecord,
    FeatureLabelTimeViolationCode,
    validate_feature_label_times,
    validate_train_test_time_isolation,
)
from sigforge.contracts.funding_semantics import (
    FundingCoverageStatus,
    FundingStatus,
    infer_funding_interval_hours,
    summarize_book_funding_coverage,
    summarize_funding_window,
)
from sigforge.layer1_data.models import OHLCVBar
from sigforge.layer2_forecast.training.dataset import build_training_rows, training_row_time_record
from sigforge.layer2_forecast.training.history_data import (
    AlignmentPointStatus,
    align_series_to_bars,
    align_series_to_bars_strict,
)
from sigforge.layer2_forecast.training.purged_cv import purged_kfold_splits


def _bars(count: int, *, step_ms: int = 3_600_000, start_ms: int = 1_700_000_000_000) -> list[OHLCVBar]:
    bars: list[OHLCVBar] = []
    price = 100.0
    for i in range(count):
        price += 0.5 if i % 3 else -0.2
        bars.append(
            OHLCVBar(
                timestamp=start_ms + i * step_ms,
                open=price - 0.1,
                high=price + 0.3,
                low=price - 0.3,
                close=price,
                volume=100.0 + i,
            )
        )
    return bars


def test_infer_funding_interval_hours_handles_cadences_mixed_and_unknown() -> None:
    h8 = 8 * 3_600_000
    h4 = 4 * 3_600_000
    h1 = 1 * 3_600_000
    t0 = 1_704_067_200_000

    assert infer_funding_interval_hours([t0, t0 + h8, t0 + 2 * h8]) == (8.0, FundingStatus.OBSERVED)
    assert infer_funding_interval_hours([t0 + h4, t0, t0 + 2 * h4]) == (4.0, FundingStatus.OBSERVED)
    assert infer_funding_interval_hours([t0, t0 + h1, t0 + 2 * h1]) == (1.0, FundingStatus.OBSERVED)
    assert infer_funding_interval_hours([t0, t0 + h8, t0 + h8 + h4]) == (6.0, FundingStatus.MIXED_INTERVAL)
    assert infer_funding_interval_hours([t0]) == (None, FundingStatus.UNKNOWN_INTERVAL)
    assert infer_funding_interval_hours([]) == (None, FundingStatus.UNKNOWN_INTERVAL)


def test_summarize_funding_window_distinguishes_zero_rate_and_missing() -> None:
    h8 = 8 * 3_600_000
    lo = 1_704_067_200_000
    hi = lo + 7 * 86_400_000

    missing_empty = summarize_funding_window([], lo, hi)
    assert missing_empty.status is FundingStatus.MISSING
    assert missing_empty.total_rate is None
    assert missing_empty.missing_data_fallback_zero is True
    assert missing_empty.interval_status is FundingStatus.UNKNOWN_INTERVAL

    zero_obs = summarize_funding_window([(lo, 0.0), (lo + h8, 0.0)], lo, hi)
    assert zero_obs.status is FundingStatus.ZERO_RATE
    assert zero_obs.total_rate == 0.0
    assert zero_obs.settlement_count == 2
    assert zero_obs.missing_data_fallback_zero is False
    assert zero_obs.inferred_interval_hours == 8.0
    assert zero_obs.interval_status is FundingStatus.OBSERVED

    nonzero_obs = summarize_funding_window([(lo, 0.0001), (lo + h8, 0.0002)], lo, hi)
    assert nonzero_obs.status is FundingStatus.OBSERVED
    assert nonzero_obs.total_rate == pytest.approx(0.0003)
    assert nonzero_obs.missing_data_fallback_zero is False

    # Out-of-window timestamps still yield MISSING
    out_of_win = summarize_funding_window([(hi, 0.0005)], lo, hi)
    assert out_of_win.status is FundingStatus.MISSING
    assert out_of_win.total_rate is None
    assert out_of_win.missing_data_fallback_zero is True


def test_summarize_book_funding_coverage_all_states() -> None:
    lo = 1_704_067_200_000  # 2024-01-01 00:00 UTC
    h8 = 8 * 3_600_000
    periods = [{"day": "2024-01-01", "weights": {"BTCUSDT": 0.5, "ETHUSDT": -0.5}}]
    funding_full = {
        "BTCUSDT": [(lo, 0.0001), (lo + h8, 0.0002)],
        "ETHUSDT": [(lo, 0.0), (lo + h8, 0.0)],
    }

    complete = summarize_book_funding_coverage(periods, funding_full)
    assert complete["status"] == str(FundingCoverageStatus.COMPLETE)
    assert complete["total_weight_slots"] == 2
    assert complete["observed_slots"] == 1
    assert complete["zero_rate_slots"] == 1
    assert complete["missing_slots"] == 0
    assert complete["observed_intervals_hours"] == [8.0]
    assert complete["has_silent_zero_fallback"] is False
    assert complete["schema_mutation"] is False

    partial = summarize_book_funding_coverage(periods, {"BTCUSDT": funding_full["BTCUSDT"]})
    assert partial["status"] == str(FundingCoverageStatus.PARTIAL_MISSING)
    assert partial["missing_slots"] == 1
    assert partial["coverage_ratio"] == 0.5
    assert partial["has_silent_zero_fallback"] is True
    assert partial["missing_symbols_sample"] == ["ETHUSDT"]

    none_found = summarize_book_funding_coverage(periods, {})
    assert none_found["status"] == str(FundingCoverageStatus.NO_FUNDING_DATA)
    assert none_found["coverage_ratio"] == 0.0
    assert none_found["has_silent_zero_fallback"] is True

    no_pos = summarize_book_funding_coverage([{"day": "2024-01-01", "weights": {}}], funding_full)
    assert no_pos["status"] == str(FundingCoverageStatus.NO_POSITIONS)
    assert no_pos["coverage_ratio"] is None


def test_feature_label_three_clock_contracts_and_dataset_integration() -> None:
    t0 = 1_704_067_200_000
    rec_ok = FeatureLabelTimeRecord(t0, t0, t0 + 3_600_000, record_id="ok")
    assert validate_feature_label_times([rec_ok]).valid is True

    lookahead = FeatureLabelTimeRecord(t0 + 100, t0, t0 + 3_600_000, record_id="bad_feat")
    non_causal = FeatureLabelTimeRecord(t0, t0, t0, record_id="bad_lbl")
    res = validate_feature_label_times([lookahead, non_causal])
    assert res.valid is False
    codes = {v["code"] for v in res.violations}
    assert codes == {
        str(FeatureLabelTimeViolationCode.LOOKAHEAD_FEATURE),
        str(FeatureLabelTimeViolationCode.NON_CAUSAL_LABEL),
    }

    # Train/test overlap & embargo checks
    test_rec = [FeatureLabelTimeRecord(t0 + 10_000, t0 + 10_000, t0 + 20_000, record_id="test")]
    pre_overlap = [FeatureLabelTimeRecord(t0, t0, t0 + 15_000, record_id="pre_leak")]
    post_breach = [FeatureLabelTimeRecord(t0 + 21_000, t0 + 21_000, t0 + 25_000, record_id="post_leak")]
    iso_fail = validate_train_test_time_isolation(pre_overlap + post_breach, test_rec, embargo_ms=5_000)
    assert iso_fail.valid is False
    assert {v["code"] for v in iso_fail.violations} == {
        str(FeatureLabelTimeViolationCode.PRE_TEST_LABEL_OVERLAP),
        str(FeatureLabelTimeViolationCode.POST_TEST_EMBARGO_BREACH),
    }

    # Integration with dataset.build_training_rows + purged_kfold_splits
    bars = _bars(80)
    horizon = 3
    rows = build_training_rows(bars, horizon=horizon, min_bars=40, feature_set="ohlcv")
    assert len(rows) > 20
    time_recs = [training_row_time_record(r) for r in rows]
    assert validate_feature_label_times(time_recs).valid is True

    splits = purged_kfold_splits(len(rows), n_splits=4, purge_gap=horizon, embargo_bars=horizon + 2)
    step_ms = 3_600_000
    for split in splits:
        train_recs = [time_recs[i] for i in split.train_indices]
        test_recs = [time_recs[i] for i in split.test_indices]
        iso = validate_train_test_time_isolation(train_recs, test_recs, embargo_ms=2 * step_ms)
        assert iso.valid is True


def test_history_data_strict_alignment_vs_legacy_backwards_compat() -> None:
    bars = _bars(5)
    # Legacy default fills missing leading points with 0.0
    series = [(bars[2].timestamp, 0.002)]
    legacy = align_series_to_bars(bars, series)
    assert legacy == [0.0, 0.0, 0.002, 0.002, 0.002]
    assert align_series_to_bars(bars, series, fill_missing=None) == [None, None, 0.002, 0.002, 0.002]

    strict_empty = align_series_to_bars_strict(bars, [])
    assert strict_empty.values == [None] * 5
    assert strict_empty.missing_count == 5
    assert strict_empty.has_missing is True
    assert all(s == str(AlignmentPointStatus.MISSING_EMPTY_SERIES) for s in strict_empty.statuses)

    strict_stale = align_series_to_bars_strict(bars, series, max_staleness_ms=3_600_000)
    assert strict_stale.values == [None, None, 0.002, 0.002, None]
    assert strict_stale.observed_count == 2
    assert strict_stale.missing_count == 2
    assert strict_stale.stale_count == 1
    assert strict_stale.has_missing is True
    assert strict_stale.statuses == [
        str(AlignmentPointStatus.MISSING_BEFORE_START),
        str(AlignmentPointStatus.MISSING_BEFORE_START),
        str(AlignmentPointStatus.OBSERVED),
        str(AlignmentPointStatus.OBSERVED),
        str(AlignmentPointStatus.STALE),
    ]
