"""Synthetic replay receipts for the isolated virtual sequence."""
from dataclasses import replace

import pytest

from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer7_evolution.research.intraday_structure_timing import TimingSignal
from sigforge.layer7_evolution.research.virtual_signals import VirtualTracker

T = DAY_MS + 14 * 60 * MINUTE_MS


def signal(key, t=T, **kwargs):
    return replace(TimingSignal(key, "setup", "X", t, 1, 100, 99, 102, 105,
                                "FIXED_2R", True, 1, None, True), **kwargs)


def settle(tracker, key, **changes):
    values = dict(entry_ms=T + 10, exit_ms=T + 30, available_at_ms=T + 50,
                  entry_price=100.25, exit_price=102.25, quantity=3, multiplier=2,
                  fees=0.5, funding_cashflow=-0.2)
    tracker.settle(key, **{**values, **changes})


def test_overlap_hidden_results_original_prefix_and_publication_tie():
    tracker = VirtualTracker()
    tracker.register(signal("z", risk_valid=False), disposition="RISK_REJECTED")
    tracker.register(signal("a", T + 1), disposition="LOSS_SKIPPED")
    tracker.register(signal("b", T + 2), disposition="ACCEPTED")
    earlier = tracker.as_of(T + 40)
    settle(tracker, "z", available_at_ms=T + 100)
    settle(tracker, "b", exit_ms=T + 20)
    settle(tracker, "a")
    assert tracker.as_of(T + 40) == earlier  # closed, publication still outstanding
    assert tracker.as_of(T - 1).status == "NO_HISTORY"
    assert tracker.as_of(T + 1).pending == ("z", "a")
    overlap = tracker.as_of(T + 50)
    assert overlap.pending == ("z",) and overlap.status == "UNRESOLVED"
    assert overlap.previous is None and overlap.prefix == ()
    assert [r.signal_id for r in overlap.settled] == ["a", "b"]
    assert [r.disposition for r in overlap.settled] == ["LOSS_SKIPPED", "ACCEPTED"]
    resolved = tracker.as_of(T + 100)
    assert resolved.pending == ()
    assert [r.signal_id for r in resolved.settled] == ["a", "b", "z"]
    assert [r.signal_id for r in resolved.prefix] == ["z", "a", "b"]
    assert resolved.previous.disposition == "RISK_REJECTED"
    assert resolved.previous.net_pnl == pytest.approx(12 - 0.5 - 0.2)
    assert tracker.as_of(T + 50) == overlap


def test_unfilled_is_never_a_trade_or_zero_return():
    tracker = VirtualTracker()
    tracker.register(signal("s", side=-1), disposition="ACCEPTED")
    tracker.register(signal("c", T + 1), disposition="ACCEPTED")
    settle(tracker, "s", funding_cashflow=2.5)
    tracker.cancel("c", event_ms=T + 2, available_at_ms=T + 100, reason="GAP")
    history = tracker.as_of(T + 99)
    assert history.unfilled == () and history.previous is None
    assert history.prefix[0].gross_pnl == -12
    assert history.prefix[0].net_pnl == -10
    visible = tracker.as_of(T + 100)
    assert visible.previous.signal_id == "s" and len(visible.settled) == 1
    assert visible.unfilled[0].reason == "GAP"
    with pytest.raises(ValueError, match="TERMINAL"):
        settle(tracker, "c")


@pytest.mark.parametrize("changes, message", [
    (dict(entry_ms=T), "CLOCK"), (dict(entry_ms=T + 31), "CLOCK"),
    (dict(available_at_ms=T + 29), "PUBLICATION"), (dict(fees=-1), "ECONOMICS"),
    (dict(funding_cashflow=float("nan")), "ECONOMICS"), (dict(quantity=0), "ECONOMICS"),
    (dict(exit_price=float("inf")), "ECONOMICS"), (dict(multiplier=-1), "ECONOMICS"),
])
def test_bad_economics_or_receipts_cannot_consume_the_observation(changes, message):
    tracker = VirtualTracker()
    with pytest.raises(ValueError, match="UNKNOWN_SIGNAL"):
        settle(tracker, "a")
    with pytest.raises(ValueError, match="RISK_REJECTED"):
        tracker.register(signal("a", risk_valid=False), disposition="ACCEPTED")
    tracker.register(signal("a"), disposition="ACCEPTED")
    with pytest.raises(ValueError, match="DUPLICATE"):
        tracker.register(signal("a"), disposition="ACCEPTED")
    with pytest.raises(ValueError, match=message):
        settle(tracker, "a", **changes)
    assert tracker.as_of(T + 1000).status == "UNRESOLVED"
    settle(tracker, "a")
    with pytest.raises(ValueError, match="TERMINAL"):
        settle(tracker, "a")


def test_gianluca_controls_are_optional_per_symbol_and_causal():
    tracker = VirtualTracker()
    tracker.register(signal("loss"), disposition="RISK_REJECTED")
    settle(tracker, "loss", exit_price=99.0)
    tracker.register(signal("elsewhere", symbol="Y"), disposition="ACCEPTED")

    def compare(candidate, **kwargs):
        return tracker.gianluca(candidate, **{"atr_percentile": 51, "regime_age": 30, **kwargs})

    unknown = compare(signal("early", T + 40), loss_filter=True)
    assert unknown.loss_skip is unknown.five is unknown.six is None
    skipped = signal("skipped", T + 50)
    assert not compare(skipped).loss_skip
    assert compare(skipped, loss_filter=True).loss_skip
    tracker.register(skipped, disposition="LOSS_SKIPPED")
    # Registration order inside a single decision batch cannot affect the score.
    assert compare(skipped).six == 5
    settle(tracker, "skipped", entry_ms=T + 51, exit_ms=T + 55, available_at_ms=T + 60)
    assert compare(signal("early", T + 59)).six is None
    candidate = signal("next", T + 60)
    recovery = compare(candidate, atr_percentile=75, loss_filter=True)
    assert recovery.factors == (True,) * 6
    assert recovery.five == 5 and recovery.six == 6 and not recovery.loss_skip
    exhausted = compare(replace(candidate, leg_count=2, momentum_ratio=0.69))
    assert exhausted.five == exhausted.six == 5 and exhausted.exhausted
    assert compare(replace(candidate, leg_count=3)).exhausted
    assert compare(replace(candidate, volume_contracted=False)).five == 4
    assert compare(candidate, regime_age=None).six is None
    assert compare(candidate, atr_percentile=float("nan")).five is None
    assert compare(signal("late", T + 8 * 60 * MINUTE_MS)).five == 4
