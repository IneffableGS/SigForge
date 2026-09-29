"""Slice 5 — Directional evidence + regime filter (focused tests)."""

from __future__ import annotations

import pytest

from sigforge.application.canonical_research_measurement import (
    CanonicalMeasurementError,
    build_directional_evidence,
    filter_events_by_regime,
    measure_event_direction_oos,
)
from sigforge.layer2_factor.ma_crossover import detect_crossover_events


def _bars(n: int = 200) -> list[dict]:
    bars = []
    price = 100.0
    for i in range(n):
        price += 1.5 if (i // 25) % 2 == 0 else -1.0
        bars.append({"timestamp": 1700000000000 + i * 3600000,
                     "open": price - 0.5, "high": price + 0.5,
                     "low": price - 1.0, "close": price, "volume": 10.0})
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


def _points(direction: int):
    bars = _bars(1200)
    events = detect_crossover_events([b["close"] for b in bars], fast=10, slow=30)
    return bars, measure_event_direction_oos(bars, events, direction=direction,
                                             horizon_bars=9)


def test_long_short_identities_differ():
    bars, _ = _points(1)
    closes = [b["close"] for b in bars]
    events = detect_crossover_events(closes, fast=10, slow=30)
    long_pts = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    short_pts = measure_event_direction_oos(bars, events, direction=-1, horizon_bars=9)
    assert long_pts and short_pts
    long_ev = build_directional_evidence(points=long_pts, direction=1, run=_Run(),
                                         dataset_ref="test-ref", hypothesis_id="H03",
                                         horizon_bars=9, cost_bps=17.0)
    short_ev = build_directional_evidence(points=short_pts, direction=-1, run=_Run(),
                                          dataset_ref="test-ref", hypothesis_id="H03",
                                          horizon_bars=9, cost_bps=17.0)
    assert (long_ev["identity"].evidence_identity_fingerprint
            != short_ev["identity"].evidence_identity_fingerprint)


def test_short_uses_signed_returns():
    bars, short_pts = _points(-1)
    assert short_pts
    out = build_directional_evidence(points=short_pts, direction=-1, run=_Run(),
                                     dataset_ref="test-ref", hypothesis_id="H03",
                                     horizon_bars=9, cost_bps=17.0)
    assert out["evidence"] is not None
    assert out["record"]["direction"] == -1


def test_empty_subset_fails_closed():
    with pytest.raises(CanonicalMeasurementError):
        build_directional_evidence(points=[], direction=1, run=_Run(),
                                   dataset_ref="test-ref", hypothesis_id="H03",
                                   horizon_bars=9, cost_bps=17.0)


def test_direction_mismatch_rejected():
    bars, long_pts = _points(1)
    with pytest.raises(CanonicalMeasurementError):
        build_directional_evidence(points=long_pts, direction=-1, run=_Run(),
                                   dataset_ref="test-ref", hypothesis_id="H03",
                                   horizon_bars=9, cost_bps=17.0)


def test_regime_filter_keeps_only_wanted():
    bars = _bars()
    closes = [b["close"] for b in bars]
    events = detect_crossover_events(closes, fast=10, slow=30)
    calls = []

    def fake_label(window, *, symbol=""):
        calls.append(True)
        return "trending" if len(window) % 2 == 0 else "ranging"

    kept = filter_events_by_regime(bars, events, label_fn=fake_label,
                                   regimes=("trending",), lookback=60,
                                   symbol="SOL/USDT")
    assert kept
    eligible = [e for e in events if e.index + 1 >= 60]
    assert len(calls) == len(eligible)
    assert all(e.index >= 60 for e in kept)


def test_regime_filter_pit_window():
    bars = _bars()
    closes = [b["close"] for b in bars]
    events = detect_crossover_events(closes, fast=10, slow=30)
    seen = {}

    def spy_label(window, *, symbol=""):
        seen[len(window)] = True
        return "trending"

    filter_events_by_regime(bars, events, label_fn=spy_label,
                            regimes=("trending",), lookback=60, symbol="SOL/USDT")
    assert set(seen) == {60}, f"label window must end at signal bar (lookback bars): {seen}"
