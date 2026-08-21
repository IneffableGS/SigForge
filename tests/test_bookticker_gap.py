"""Task 2: per-symbol bookTicker update-id continuity tracking."""

from __future__ import annotations

from sigforge.layer1_data.sources.bookticker.gap import UpdateIdTracker


def test_contiguous_updates_no_gap() -> None:
    t = UpdateIdTracker()
    for u in range(5, 12):
        t.observe("BTCUSDT", u, event_time_ms=1000 + u, local_time_ms=1000 + u)
    assert t.gaps == {}
    assert t.counts["BTCUSDT"] == 7


def test_gap_detected_across_reconnect() -> None:
    t = UpdateIdTracker()
    for u in range(5, 11):
        t.observe("BTCUSDT", u, 1000 + u, 1000 + u)
    t.observe("BTCUSDT", 15, 9999, 10000)  # jump 10 -> 15
    assert t.gaps["BTCUSDT"][0]["from"] == 10
    assert t.gaps["BTCUSDT"][0]["to"] == 15
    assert t.gaps["BTCUSDT"][0]["gap_events"] == 4


def test_duplicate_overlap_deduped() -> None:
    t = UpdateIdTracker()
    for u in range(10, 16):
        t.observe("BTCUSDT", u, u, u)
    t.observe("BTCUSDT", 12, 12, 12)  # duplicate
    assert t.duplicates == 1
    assert t.last_by_symbol["BTCUSDT"] == 15


def test_symbols_tracked_independently() -> None:
    t = UpdateIdTracker()
    t.observe("BTCUSDT", 100, 1, 1)
    t.observe("ETHUSDT", 500, 1, 1)
    t.observe("BTCUSDT", 101, 2, 2)
    t.observe("ETHUSDT", 503, 3, 3)
    assert t.gaps == {"ETHUSDT": [{"from": 500, "to": 503, "gap_events": 2,
                                   "event_time_ms": 3, "local_time_ms": 3}]}
    assert t.duplicates == 0
