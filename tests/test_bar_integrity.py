"""Phase 1 temporal and data-integrity contract. Legacy resample stays unchanged."""
from __future__ import annotations

import sqlite3
from pathlib import Path

import numpy as np
import pytest

from sigforge.indicators.bar_integrity import (
    ANNUALIZATION_NOT_APPLICABLE,
    AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE,
    BINANCE_HISTORICAL_AUDIT_NOT_RUN,
    CLOSE_EQ_OPEN_PLUS_TIMEFRAME,
    EXCHANGE_CLOSE_TIME_ABSENT,
    FUNDING_GRID_NOT_CLASSIFIED,
    FUNDING_PNL_NOT_COMPUTED,
    LOCAL_STORE_ONLY,
    MISSING_OR_UNEQUAL_SAMPLES,
    MS_PER_YEAR,
    NAIVE_SQRT_PERIODS,
    OVERLAPPING_RETURN_INTERVALS,
    RETURN_AUTOCORRELATION_NOT_ASSESSED,
    SHARPE_ANNUALIZATION_METHOD,
    BarTime,
    ResearchSummary,
    ReturnSample,
    assess_return_annualization,
    bar_time,
    check_open_times,
    classify_utc_buckets,
    decision_readable,
    local_coverage_report,
    naive_sharpe,
    strict_resample_ohlcv,
    summaries_comparable,
    theoretical_close_ts,
)
from sigforge.indicators.series import MINUTE_MS, OHLCVSeries, align_higher_timeframe, resample_ohlcv


def _series(opens: list[int], *, minutes: int = 1) -> OHLCVSeries:
    n = len(opens)
    idx = np.arange(n, dtype=np.float64)
    return OHLCVSeries(
        ts=np.array(opens, dtype=np.int64),
        open=idx + 10,
        high=idx + 12,
        low=idx + 9,
        close=idx + 11,
        volume=np.ones(n),
        timeframe_minutes=minutes,
    )


def test_theoretical_close_is_open_plus_timeframe_and_labels_assumptions() -> None:
    open_ts = 1_700_000_000_000
    clock = bar_time(open_ts, 5 * MINUTE_MS)
    assert isinstance(clock, BarTime)
    assert clock.open_ts == open_ts
    assert clock.close_ts == theoretical_close_ts(open_ts, 5 * MINUTE_MS)
    assert clock.close_ts == open_ts + 5 * MINUTE_MS
    assert clock.close_rule == CLOSE_EQ_OPEN_PLUS_TIMEFRAME
    assert clock.availability == AVAILABILITY_ASSUMED_AT_THEORETICAL_CLOSE
    assert clock.exchange_close_ts is None
    assert clock.exchange_close_status == EXCHANGE_CLOSE_TIME_ABSENT
    assert decision_readable(clock.close_ts - 1, clock.close_ts) is False
    assert decision_readable(clock.close_ts, clock.close_ts) is True


def test_exchange_close_must_be_the_inclusive_last_millisecond() -> None:
    open_ts = 0
    timeframe_ms = MINUTE_MS
    close_ts = open_ts + timeframe_ms
    ok = bar_time(open_ts, timeframe_ms, exchange_close_ts=close_ts - 1)
    assert ok.exchange_close_ts == close_ts - 1
    with pytest.raises(ValueError, match="EXCHANGE_CLOSE_TIME"):
        bar_time(open_ts, timeframe_ms, exchange_close_ts=close_ts)


def test_strict_resample_uses_utc_half_open_buckets_and_ignores_raw_end_for_membership() -> None:
    # 00:04 belongs to [00:00, 00:05). A valid inclusive end must not push it forward.
    open_ts = 4 * MINUTE_MS
    series = _series([open_ts])
    raw_end = np.array([open_ts + MINUTE_MS - 1], dtype=np.int64)
    result = strict_resample_ohlcv(series, 5, exchange_close_ts=raw_end)
    assert result.dropped_incomplete == 1
    assert result.series.ts.size == 0
    classified = classify_utc_buckets(series.ts, MINUTE_MS, 5 * MINUTE_MS)
    assert classified["INCOMPLETE_EDGE_BUCKETS"] == 1
    assert classified["MISSING_BUCKETS"] == 0


def test_rejects_unordered_duplicate_and_misaligned_opens() -> None:
    with pytest.raises(ValueError, match="NON_MONOTONIC"):
        check_open_times(np.array([MINUTE_MS, 0], dtype=np.int64), MINUTE_MS)
    with pytest.raises(ValueError, match="DUPLICATE"):
        check_open_times(np.array([0, 0], dtype=np.int64), MINUTE_MS)
    with pytest.raises(ValueError, match="MISALIGNED"):
        check_open_times(np.array([0, MINUTE_MS + 1], dtype=np.int64), MINUTE_MS)


def test_strict_resample_drops_incomplete_buckets_without_changing_legacy_resample() -> None:
    first = [i * MINUTE_MS for i in range(4)]  # incomplete [00:00, 00:05)
    second = [(5 + i) * MINUTE_MS for i in range(5)]  # complete [00:05, 00:10)
    series = _series(first + second)
    legacy = resample_ohlcv(series, 5)
    strict = strict_resample_ohlcv(series, 5)
    assert len(legacy) == 2
    assert legacy.ts[0] == 0
    assert len(strict.series) == 1
    assert int(strict.series.ts[0]) == 5 * MINUTE_MS
    assert strict.series.open[0] == series.open[4]
    assert strict.series.close[0] == series.close[8]
    assert strict.series.high[0] == np.max(series.high[4:9])
    assert strict.series.low[0] == np.min(series.low[4:9])
    assert strict.series.volume[0] == 5
    assert strict.buckets["INCOMPLETE_EDGE_BUCKETS"] == 1
    assert strict.buckets["MISSING_BUCKETS"] == 0
    assert strict.buckets["INCOMPLETE_BUCKETS"] == 0


def test_bucket_classes_are_separate() -> None:
    # [00:00, 00:05) full, [00:05, 00:10) missing, [00:10, 00:15) two bars, [00:15, 00:20) full.
    opens = [i * MINUTE_MS for i in range(5)]
    opens += [(10 + i) * MINUTE_MS for i in range(2)]
    opens += [(15 + i) * MINUTE_MS for i in range(5)]
    counts = classify_utc_buckets(np.array(opens, dtype=np.int64), MINUTE_MS, 5 * MINUTE_MS)
    assert counts["MISSING_BUCKETS"] == 1
    assert counts["INCOMPLETE_BUCKETS"] == 1
    assert counts["INCOMPLETE_EDGE_BUCKETS"] == 0
    assert counts["COMPLETE_BUCKETS"] == 2


def test_existing_alignment_still_hides_an_unclosed_higher_bar() -> None:
    ts = np.arange(6, dtype=np.int64) * MINUTE_MS
    series = _series(ts.tolist())
    higher = resample_ohlcv(series, 5)
    aligned = align_higher_timeframe(series.close_ts, higher.close_ts, higher.close)
    assert np.all(np.isnan(aligned[:4]))
    assert aligned[4] == pytest.approx(higher.close[0])


def _samples(stride: int, n: int, *, length: int | None = None) -> list[ReturnSample]:
    span = stride if length is None else length
    return [ReturnSample(i * stride, i * stride + span, 0.01) for i in range(n)]


def test_annualization_uses_sample_stride_not_bar_minutes() -> None:
    stride = 15 * MINUTE_MS
    assessed = assess_return_annualization(_samples(stride, 4), sample_stride_ms=stride)
    assert assessed.applicable is True
    assert assessed.periods_per_year == MS_PER_YEAR / stride
    assert assessed.periods_per_year != MS_PER_YEAR / (5 * MINUTE_MS)
    assert assessed.method == SHARPE_ANNUALIZATION_METHOD == NAIVE_SQRT_PERIODS
    assert assessed.autocorrelation == RETURN_AUTOCORRELATION_NOT_ASSESSED
    values = [0.01, -0.02, 0.03, 0.0]
    samples = [ReturnSample(i * stride, (i + 1) * stride, values[i]) for i in range(4)]
    score = naive_sharpe(samples, sample_stride_ms=stride)
    assert score is not None
    manual = float(np.mean(values) / np.std(values, ddof=1) * np.sqrt(MS_PER_YEAR / stride))
    assert score == pytest.approx(manual)


def test_holding_duration_is_not_a_gate_on_annualization() -> None:
    stride = MINUTE_MS * 60
    samples = _samples(stride, 4)  # non-overlapping 1h evaluation slices
    assessed = assess_return_annualization(samples, sample_stride_ms=stride)
    assert assessed.applicable is True
    summary = ResearchSummary(
        universe_id="fixed-perp-20",
        cost_model_id="not-modeled",
        sample_start=0,
        sample_end=4 * stride,
        bar_minutes=5,
        sample_stride_ms=stride,
        holding_duration_ms=4 * stride,
        annualization=assessed,
    )
    assert summary.holding_duration_ms > summary.sample_stride_ms
    assert summary.annualization.applicable is True
    assert "HOLDING" not in (summary.annualization.reason or "")


def test_overlap_or_missing_samples_are_not_annualized() -> None:
    stride = MINUTE_MS * 60
    overlap = [
        ReturnSample(0, 2 * stride, 0.01),
        ReturnSample(stride, 3 * stride, 0.02),
    ]
    refused = assess_return_annualization(overlap, sample_stride_ms=stride)
    assert refused.applicable is False
    assert refused.status == ANNUALIZATION_NOT_APPLICABLE
    assert refused.reason == OVERLAPPING_RETURN_INTERVALS
    assert refused.periods_per_year is None
    assert naive_sharpe(overlap, sample_stride_ms=stride) is None

    gapped = [ReturnSample(0, stride, 0.01), ReturnSample(2 * stride, 3 * stride, 0.02)]
    missing = assess_return_annualization(gapped, sample_stride_ms=stride)
    assert missing.applicable is False
    assert missing.reason == MISSING_OR_UNEQUAL_SAMPLES


def test_summaries_compare_on_universe_cost_window_and_stride_only() -> None:
    stride = 15 * MINUTE_MS
    base = dict(
        universe_id="fixed-perp-20",
        cost_model_id="constant-bps",
        sample_start=0,
        sample_end=10 * stride,
        bar_minutes=5,
        sample_stride_ms=stride,
        holding_duration_ms=stride,
        annualization=assess_return_annualization(_samples(stride, 3), sample_stride_ms=stride),
    )
    left = ResearchSummary(**base)
    longer_hold = ResearchSummary(**{**base, "holding_duration_ms": 8 * stride})
    assert summaries_comparable(left, longer_hold) is True
    other_universe = ResearchSummary(**{**base, "universe_id": "spot-v2"})
    assert summaries_comparable(left, other_universe) is False
    assert left.funding_pnl is None
    assert left.sharpe is None


def test_local_coverage_report_is_store_local_and_splits_bucket_classes(tmp_path: Path) -> None:
    studies = tmp_path / "research" / "studies"
    studies.mkdir(parents=True)
    db = studies / "minute_klines.db"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE klines_1m (symbol TEXT, ts INTEGER)")
        # full 5m, missing 5m, partial interior 5m, full 5m
        opens = [i * MINUTE_MS for i in range(5)]
        opens += [(10 + i) * MINUTE_MS for i in range(2)]
        opens += [(15 + i) * MINUTE_MS for i in range(5)]
        conn.executemany("INSERT INTO klines_1m VALUES (?, ?)", [("AAAUSDT", ts) for ts in opens])
    report = local_coverage_report(tmp_path, timeframes=(5,))
    assert report["coverage_identity"] == LOCAL_STORE_ONLY
    assert report["binance_historical_audit"] == BINANCE_HISTORICAL_AUDIT_NOT_RUN
    assert report["funding_grid"] == FUNDING_GRID_NOT_CLASSIFIED
    assert report["funding_pnl"] == FUNDING_PNL_NOT_COMPUTED
    row = report["rows"][0]
    assert row["source"] == "minute_klines_resampled"
    assert row["symbol"] == "AAAUSDT"
    assert row["MISSING_BUCKETS"] == 1
    assert row["INCOMPLETE_BUCKETS"] == 1
    assert row["INCOMPLETE_EDGE_BUCKETS"] == 0
    assert row["official_history_coverage"] is False
