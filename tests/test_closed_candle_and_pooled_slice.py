"""Focused slice: closed-candle filter + pooled rejection + BOTH multiplicity.

Static fixtures only. No network, no H03 LOCK, no real dataset.
Covers: unclosed tail excluded, duplicates/unordered/unclosed rejected,
mixed-direction pooled evidence rejected, BOTH = 2 tests sharing one family.
"""
from __future__ import annotations

import pytest

from sigforge.application.canonical_research_measurement import (
    CanonicalMeasurementError,
    build_directional_evidence,
    measure_event_direction_oos,
)
from sigforge.application.closed_candle_acquisition import (
    ClosedCandleAcquisitionError,
    filter_closed_window,
    verify_window,
)
from sigforge.application.directional_claim import directional_family_multiplicity
from sigforge.layer2_factor.ma_crossover import detect_crossover_events

HOUR = 3_600_000


def _bars(n: int, *, start_ms: int = 1_700_000_000_000) -> list[dict]:
    bars = []
    price = 100.0
    for i in range(n):
        price += 1.5 if (i // 25) % 2 == 0 else -1.0
        bars.append(
            {
                "timestamp": start_ms + i * HOUR,
                "open": price - 0.5,
                "high": price + 0.5,
                "low": price - 1.0,
                "close": price,
                "volume": 10.0,
            }
        )
    return bars


class _Run:
    research_run_id = "f" * 64
    run_fingerprint = "a" * 64
    research_unit_ref = "H03-direct-no-unit"
    lock_sha256 = "b" * 64
    economic_unit_version = "hg09-economic-unit-v1"

    class _Seq:
        sequence_id = "c" * 64
        sequence_fingerprint = "c" * 64

    sequence_ref = _Seq()

    class _Ds:
        dataset_identity_fingerprint = "d" * 64

    dataset_identity = _Ds()

    class _Hyp:
        mapping_fingerprint = "e" * 64

    hypothesis_identity = _Hyp()


def test_unclosed_tail_excluded_and_window_respected() -> None:
    start = 1_700_000_000_000
    observed = start + 3 * HOUR + 60_000
    end = start + 4 * HOUR
    bars = _bars(5, start_ms=start)
    accepted, exclusions = filter_closed_window(
        bars, timeframe="1h", start_ms=start, end_ms=end, observed_at_ms=observed
    )
    assert [b["timestamp"] for b in accepted] == [start, start + HOUR, start + 2 * HOUR]
    assert exclusions["excluded_unclosed_tail"] == 1
    assert exclusions["excluded_out_of_window"] == 1


def test_verify_window_rejects_bad_inputs() -> None:
    start = 1_700_000_000_000
    observed = start + 3 * HOUR
    good = _bars(3, start_ms=start)
    verify_window(good, timeframe="1h", start_ms=start, end_ms=start + 3 * HOUR, observed_at_ms=observed)
    with pytest.raises(ClosedCandleAcquisitionError, match="DUPLICATE"):
        verify_window(good + [good[0]], timeframe="1h", start_ms=start, end_ms=start + 3 * HOUR, observed_at_ms=observed)
    with pytest.raises(ClosedCandleAcquisitionError, match="ORDERED"):
        verify_window(list(reversed(good)), timeframe="1h", start_ms=start, end_ms=start + 3 * HOUR, observed_at_ms=observed)
    with pytest.raises(ClosedCandleAcquisitionError, match="UNCLOSED"):
        verify_window(good, timeframe="1h", start_ms=start, end_ms=start + 3 * HOUR, observed_at_ms=start + HOUR)


def test_pooled_mixed_directions_rejected() -> None:
    bars = _bars(1200)
    events = detect_crossover_events([b["close"] for b in bars], fast=10, slow=30)
    long_pts = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    assert long_pts
    with pytest.raises(CanonicalMeasurementError, match="DIRECTIONAL_EVIDENCE_MIXED_DIRECTIONS"):
        build_directional_evidence(
            points=long_pts, direction=-1, run=_Run(),
            dataset_ref="slice-ref", hypothesis_id="H03",
            horizon_bars=9, cost_bps=17.0,
        )


def test_both_directions_share_one_family_with_two_tests() -> None:
    fam = directional_family_multiplicity(
        measurements={1: {"edge_bps": 5.0, "returns_std_bps": 20.0, "sample_n": 60}, -1: {"edge_bps": -2.0, "returns_std_bps": 20.0, "sample_n": 60}},
    )
    assert fam["tests_conducted"] == 2
    assert fam["enumerated_attempt_count"] == 1
    assert fam["correction_required"] is True
    assert sorted(fam["directions"]) == [-1, 1]
