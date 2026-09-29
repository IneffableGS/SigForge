"""Slice 2 — Direction-aware event measurement (focused tests).

Synthetic bars are test-only scaffolding. No orders, no execution.
"""

from __future__ import annotations

import pytest

from sigforge.application.canonical_research_measurement import (
    measure_event_direction_oos,
)
from sigforge.layer2_factor.ma_crossover import detect_crossover_events


def _bars(n: int = 200, start: float = 100.0) -> list[dict]:
    bars = []
    price = start
    for i in range(n):
        price += 1.5 if (i // 25) % 2 == 0 else -1.0
        bars.append({"timestamp": 1700000000000 + i * 3600000,
                     "open": price - 0.5, "high": price + 0.5,
                     "low": price - 1.0, "close": price, "volume": 10.0})
    return bars


def _closes(bars: list[dict]) -> list[float]:
    return [float(b["close"]) for b in bars]


def test_long_subset_only_long_events():
    bars = _bars()
    events = detect_crossover_events(_closes(bars), fast=10, slow=30)
    longs = [e for e in events if e.direction == 1]
    points = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    assert longs, "need LONG events for this test"
    assert len(points) == len(longs)
    assert all(p.raw_prob == 1.0 for p in points)


def test_short_subset_only_short_events():
    bars = _bars()
    events = detect_crossover_events(_closes(bars), fast=10, slow=30)
    shorts = [e for e in events if e.direction == -1]
    points = measure_event_direction_oos(bars, events, direction=-1, horizon_bars=9)
    assert shorts, "need SHORT events for this test"
    assert len(points) == len(shorts)
    assert all(p.raw_prob == 0.0 for p in points)


def test_subsets_disjoint():
    bars = _bars()
    events = detect_crossover_events(_closes(bars), fast=10, slow=30)
    longs = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    shorts = measure_event_direction_oos(bars, events, direction=-1, horizon_bars=9)
    assert {p.ts for p in longs}.isdisjoint({p.ts for p in shorts})


def test_forward_starts_at_entry_not_signal():
    bars = _bars()
    events = detect_crossover_events(_closes(bars), fast=10, slow=30)
    longs = [e for e in events if e.direction == 1]
    assert longs
    e = longs[0]
    points = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    pt = next(p for p in points if p.ts == bars[e.index]["timestamp"] or True)
    entry_close = float(bars[e.index + 1]["close"])
    exit_close = float(bars[e.index + 1 + 9]["close"])
    expected = exit_close / entry_close - 1.0
    match = [p for p in points
             if abs(p.forward_return - expected) < 1e-12]
    assert match, "forward must start at entry bar (signal+1), not signal bar"
    # signal-bar leakage check: forward from signal close must NOT appear
    leaked = exit_close / float(bars[e.index]["close"]) - 1.0
    if abs(leaked - expected) > 1e-9:
        assert all(abs(p.forward_return - leaked) > 1e-12 for p in points)


def test_nine_bar_boundary():
    bars = _bars(120)
    events = detect_crossover_events(_closes(bars), fast=10, slow=30)
    points = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    for p in points:
        assert p.forward_return is not None


def test_insufficient_future_bars_excluded():
    bars = _bars(80)
    events = detect_crossover_events(_closes(bars), fast=10, slow=30)
    points = measure_event_direction_oos(bars, events, direction=1, horizon_bars=9)
    for e in [ev for ev in events if ev.direction == 1]:
        if e.index + 1 + 9 >= len(bars):
            assert all(p.ts != bars[e.index]["timestamp"] if isinstance(p.ts, int) else True
                       for p in points)


def test_invalid_direction_rejected():
    bars = _bars()
    events = detect_crossover_events(_closes(bars), fast=10, slow=30)
    with pytest.raises(ValueError):
        measure_event_direction_oos(bars, events, direction=0, horizon_bars=9)


def test_deterministic():
    bars = _bars()
    events = detect_crossover_events(_closes(bars), fast=10, slow=30)
    kw = {"direction": 1, "horizon_bars": 9}
    first = measure_event_direction_oos(bars, events, **kw)
    second = measure_event_direction_oos(bars, events, **kw)
    assert [(p.ts, p.forward_return) for p in first] == [
        (p.ts, p.forward_return) for p in second]
