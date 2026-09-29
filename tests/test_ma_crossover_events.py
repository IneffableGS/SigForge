"""Slice 1 — Generic MA / Event Crossover Capability (focused unit tests).

Pure deterministic tests over synthetic close series (test-only scaffolding).
No orders, no execution, no network, no DB writes.
"""

from __future__ import annotations

import pytest

from sigforge.layer2_factor.ma_crossover import (
    CrossoverEvent,
    detect_crossover_events,
    sma,
)


def _trend(n: int = 120, start: float = 100.0, step: float = 1.0) -> list[float]:
    return [start + i * step for i in range(n)]


def _flat(n: int = 120, price: float = 100.0) -> list[float]:
    return [price] * n


# SMA correctness
def test_sma_correctness():
    assert sma([1.0, 2.0, 3.0, 4.0, 5.0], 3) == pytest.approx(4.0)
    assert sma([10.0, 10.0, 10.0], 3) == pytest.approx(10.0)


# SMA warm-up
def test_sma_warmup_none_until_full_window():
    closes = [1.0, 2.0, 3.0]
    assert sma(closes[:2], 3) is None
    assert sma(closes[:3], 3) == pytest.approx(2.0)


# SMA insufficient history
def test_sma_insufficient_history_no_fake_value():
    assert sma([], 20) is None
    assert sma([5.0], 20) is None
    with pytest.raises(ValueError):
        sma([1.0, 2.0], 0)


# LONG crossover: dip then rise through
def test_long_crossover_event():
    closes = [100.0] * 60 + [90.0] * 10 + [100.0 + i for i in range(30)]
    events = detect_crossover_events(closes, fast=20, slow=50)
    longs = [e for e in events if e.direction == 1]
    assert longs, "expected at least one LONG event"
    for e in longs:
        assert e.prev_fast <= e.prev_slow
        assert e.fast > e.slow


# SHORT crossover: rally then fall through
def test_short_crossover_event():
    closes = [100.0] * 60 + [110.0] * 10 + [100.0 - i for i in range(30)]
    events = detect_crossover_events(closes, fast=20, slow=50)
    shorts = [e for e in events if e.direction == -1]
    assert shorts, "expected at least one SHORT event"
    for e in shorts:
        assert e.prev_fast >= e.prev_slow
        assert e.fast < e.slow


# equality -> upward crossover fires LONG only
def test_equality_upward_fires_long_only():
    closes = [100.0] * 60
    closes += [100.0 + max(0, i - 5) * 2.0 for i in range(40)]
    events = detect_crossover_events(closes, fast=5, slow=20)
    ups = [e for e in events if e.direction == 1]
    downs = [e for e in events if e.direction == -1]
    assert ups, "flat-then-rise must fire LONG"
    assert not downs, "no SHORT on a pure rise"


# equality -> downward crossover fires SHORT only
def test_equality_downward_fires_short_only():
    closes = [100.0] * 60
    closes += [100.0 - max(0, i - 5) * 2.0 for i in range(40)]
    events = detect_crossover_events(closes, fast=5, slow=20)
    ups = [e for e in events if e.direction == 1]
    downs = [e for e in events if e.direction == -1]
    assert downs, "flat-then-fall must fire SHORT"
    assert not ups, "no LONG on a pure fall"


# no repeated event while state remains above/below
def test_no_repeated_event_in_sustained_trend():
    events = detect_crossover_events(_trend(300), fast=20, slow=50)
    assert len([e for e in events if e.direction == 1]) <= 1
    assert not [e for e in events if e.direction == -1]


# flat market: no events at all
def test_flat_market_no_events():
    assert detect_crossover_events(_flat(200), fast=20, slow=50) == []


# no future data: event at index i depends only on closes[:i+1]
def test_no_future_data():
    closes = [100.0] * 60 + [90.0] * 10 + [100.0 + i for i in range(30)]
    base = detect_crossover_events(closes, fast=20, slow=50)
    extended = detect_crossover_events(closes + [500.0] * 50, fast=20, slow=50)
    assert [e.index for e in base] == [e.index for e in extended[:len(base)]]
    assert base == extended[:len(base)]


# timestamp correctness: event carries its signal-bar index
def test_timestamp_index_correctness():
    closes = [100.0] * 60 + [90.0] * 10 + [100.0 + i for i in range(30)]
    events = detect_crossover_events(closes, fast=20, slow=50)
    assert events
    for e in events:
        assert isinstance(e, CrossoverEvent)
        assert 50 <= e.index < len(closes)


# long/short symmetry: inverted series mirrors directions
def test_long_short_symmetry():
    base = [100.0 + ((i // 25) % 2) * 20.0 - (i % 25) * 0.4 for i in range(200)]
    inv = [-x for x in base]
    ev_base = {(e.index, e.direction) for e in detect_crossover_events(base, fast=10, slow=30)}
    ev_inv = {(e.index, e.direction) for e in detect_crossover_events(inv, fast=10, slow=30)}
    assert ev_base, "base series must produce events"
    assert {(i, -d) for i, d in ev_base} == ev_inv


# deterministic output
def test_deterministic_output():
    closes = [100.0] * 60 + [90.0] * 10 + [100.0 + i for i in range(30)]
    assert (detect_crossover_events(closes, fast=20, slow=50)
            == detect_crossover_events(closes, fast=20, slow=50))


# invalid windows rejected
def test_invalid_windows_rejected():
    with pytest.raises(ValueError):
        detect_crossover_events([1.0] * 30, fast=0, slow=10)
    with pytest.raises(ValueError):
        detect_crossover_events([1.0] * 30, fast=10, slow=10)
