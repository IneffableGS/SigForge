"""Task 2: per-symbol bookTicker update-id tracking.

Corrected semantics (validated live on 2026-08-21): ``u`` is the order-book
update id, NOT a per-message counter. bookTicker emits only top-of-book
changes, so forward ``u`` jumps are NORMAL (never a gap). ``u`` is used only
to detect duplicates / out-of-order delivery after a reconnect.
"""

from __future__ import annotations

from sigforge.layer1_data.sources.bookticker.gap import UpdateIdTracker


def test_contiguous_updates_no_gap() -> None:
    t = UpdateIdTracker()
    for u in range(5, 12):
        t.observe("BTCUSDT", u, event_time_ms=1000 + u, local_time_ms=1000 + u)
    assert t.u_skips == {}
    assert t.counts["BTCUSDT"] == 7


def test_forward_u_jump_is_normal_and_recorded_as_skip() -> None:
    t = UpdateIdTracker()
    for u in range(5, 11):
        t.observe("BTCUSDT", u, 1000 + u, 1000 + u)
    t.observe("BTCUSDT", 15, 9999, 10000)  # forward jump 10 -> 15: NORMAL
    assert t.u_skips["BTCUSDT"] == {"count": 1, "max_skip": 4}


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
    assert t.u_skips == {"ETHUSDT": {"count": 1, "max_skip": 2}}
    assert t.duplicates == 0


def test_u_regression_counts_as_duplicate_order_anomaly() -> None:
    t = UpdateIdTracker()
    t.observe("BTCUSDT", 100, 1, 1)
    t.observe("BTCUSDT", 200, 2, 2)
    t.observe("BTCUSDT", 150, 3, 3)  # u went backwards: order anomaly
    assert t.duplicates == 1
    assert t.last_by_symbol["BTCUSDT"] == 200
