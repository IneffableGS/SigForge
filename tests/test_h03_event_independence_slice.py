"""Focused slice: H03 EVENT LONG/SHORT independence on synthetic bars.

Static synthetic bars only to prove directional separation. No network,
no H03 dataset, no LOCK, no qualification claim. Covers: LONG/SHORT
identities differ, mixed directions rejected, empty subset rejected.
"""
from __future__ import annotations

import pytest

from sigforge.application.canonical_research_measurement import (
    CanonicalMeasurementError,
    build_directional_evidence,
    measure_event_direction_oos,
)
from sigforge.layer2_factor.ma_crossover import detect_crossover_events


def _bars(n: int = 1200) -> list[dict]:
    bars = []
    price = 100.0
    for i in range(n):
        price += 1.5 if (i // 25) % 2 == 0 else -1.0
        bars.append(
            {
                "timestamp": 1700000000000 + i * 3600000,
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


def _events():
    bars = _bars()
    closes = [b["close"] for b in bars]
    events = detect_crossover_events(closes, fast=10, slow=30)
    assert events, "synthetic bars must yield crossover events"
    return bars, events


def test_long_short_evidence_identities_differ() -> None:
    bars, events = _events()
    long_pts = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    short_pts = measure_event_direction_oos(bars, events, direction=-1, horizon_bars=9)
    assert long_pts and short_pts
    long_ev = build_directional_evidence(
        points=long_pts, direction=1, run=_Run(),
        dataset_ref="slice-ref", hypothesis_id="H03",
        horizon_bars=9, cost_bps=17.0,
    )
    short_ev = build_directional_evidence(
        points=short_pts, direction=-1, run=_Run(),
        dataset_ref="slice-ref", hypothesis_id="H03",
        horizon_bars=9, cost_bps=17.0,
    )
    assert (
        long_ev["identity"].evidence_identity_fingerprint
        != short_ev["identity"].evidence_identity_fingerprint
    )
    assert long_ev["record"]["direction"] == 1
    assert short_ev["record"]["direction"] == -1


def test_mixed_directions_rejected() -> None:
    bars, events = _events()
    long_pts = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    assert long_pts
    with pytest.raises(CanonicalMeasurementError, match="DIRECTIONAL_EVIDENCE_MIXED_DIRECTIONS"):
        build_directional_evidence(
            points=long_pts, direction=-1, run=_Run(),
            dataset_ref="slice-ref", hypothesis_id="H03",
            horizon_bars=9, cost_bps=17.0,
        )


def test_empty_subset_rejected() -> None:
    with pytest.raises(CanonicalMeasurementError, match="DIRECTIONAL_EVIDENCE_EMPTY"):
        build_directional_evidence(
            points=[], direction=1, run=_Run(),
            dataset_ref="slice-ref", hypothesis_id="H03",
            horizon_bars=9, cost_bps=17.0,
        )
