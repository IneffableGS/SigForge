"""Resampling diagnostics with generated returns and explicit time windows."""
from dataclasses import replace

import pytest

from sigforge.layer7_evolution.research.net_expectancy import realize_label
from sigforge.layer7_evolution.research.paired_diagnostics import (
    Arm, exploratory_fdr, paired_expectancy, sequence_diagnostics,
)
from sigforge.layer7_evolution.research.virtual_signals import VirtualTracker
from tests.test_net_expectancy import D, H, features, fill, label, receipts
from tests.test_virtual_signals import T, settle, signal


def arm(name, shift):
    def path(i, s):
        f = features(day=i, symbol=s)
        net = 0.01 * ((i+1)%3-1) + shift
        fills = [
            dict(fill(i*D+H, 1, 100, symbol=s), decision_ts_ms=i*D, reference_price=99.9),
            dict(fill(i*D+5*H, -1, 100*(1+net), symbol=s), reference_price=100*(1+net)),
        ]
        return realize_label(f, receipts(f, fills), [], expected_funding_ms=(), available_at_ms=i*D+5*H)

    rows = tuple(path(i, s) for i in range(42) for s in ("A", "B"))
    return Arm(name, "a"*64, rows, (0.1,)*len(rows), 0.03)


OPTIONS = dict(folds=((0, 14*D), (14*D, 28*D), (28*D, 42*D)), book="INTRA", as_of_ms=43*D, block_days=2)


def test_resample_whole_days_together_including_baseline_and_costs():
    a, b = arm("a", 0.012), arm("b", 0.004)
    d = paired_expectancy(a, b, **OPTIONS)
    assert d["candidate"]["mean"] == pytest.approx(0.012)
    assert d["candidate"]["mean_2x"] == pytest.approx(0.011)
    assert d["candidate"]["n"] == 84 and d["candidate"]["traded_days"] == 42
    assert d["candidate"]["decay_over_half"] and d["candidate"]["decay"] == 0.6
    assert d["increment_ci95"] == pytest.approx((0.008, 0.008))
    assert d["status"] == "DIAGNOSTICS_ONLY" and not d["authorizes_orders"]
    assert paired_expectancy(b, a, **OPTIONS)["status"] == "NOT_SUPPORTED"
    assert d == paired_expectancy(a, b, **OPTIONS)
    empty = replace(b, labels=(), extra_costs=())
    assert paired_expectancy(a, empty, **OPTIONS)["status"] == "INCONCLUSIVE"


def test_no_comparison_across_contracts_or_future_receipts():
    a, b = arm("a", 0.01), arm("b", 0.0)
    for bad in (replace(a, common_contract_sha256="b"*64), replace(a, config_id="b"),
                replace(a, labels=(*a.labels[:-1], replace(a.labels[-1], available_at_ms=44*D))),
                replace(a, labels=(*a.labels[:-1], a.labels[0]))):
        with pytest.raises(ValueError):
            paired_expectancy(bad, b, **OPTIONS)
    with pytest.raises(ValueError):
        paired_expectancy(a, b, **(OPTIONS | {"folds": ((0, 21*D), (20*D, 42*D))}))
    two = OPTIONS | {"folds": ((0, 21*D), (21*D, 42*D))}
    assert paired_expectancy(a, b, **two)["ci95"] is None


def test_no_selective_family_or_implicit_significance():
    pytest.importorskip("scipy.stats")
    levels = exploratory_fdr({"A": 0.01, "B": 0.2}, registered=["B", "A"])
    assert levels == pytest.approx({"A": 0.03, "B": 0.3})
    with pytest.raises(ValueError):
        exploratory_fdr({"A": 0.01}, registered=["A", "B"])


def test_loss_sequence_observes_published_results_only():
    tracker = VirtualTracker()
    for i in range(6):
        t = T + i*100
        tracker.register(signal(str(i), t), disposition="ACCEPTED")
        settle(tracker, str(i), entry_ms=t+10, exit_ms=t+30, available_at_ms=t+(105 if i==0 else 40),
               exit_price=101 if i%2 else 99)
    assert sequence_diagnostics(tracker.as_of(T+520))["status"] == "UNRESOLVED"
    d = sequence_diagnostics(tracker.as_of(T+600))
    assert not d["enabled"] and d["runs"] == 6
    assert d["n_after_nonwin"] == 2 and d["win_after_nonwin"] == 1
    assert d["unconditional_win"] == 0.5


@pytest.mark.parametrize("cancelled", [False, True])
def test_runs_and_loss_conditions_match_the_online_filter_at_each_decision(cancelled):
    tracker = VirtualTracker()
    signals = []
    # A settles after B and C. At C the known loss B must still be masked.
    # At D, A has become available exactly at the decision.
    for name, decision, receipt, win in (
        ("A", 0, 300, False), ("B", 100, 150, False), ("C", 200, 250, True),
        ("D", 300, 350, False), ("E", 400, 450, True), ("F", 500, 550, True),
    ):
        s = signal(name, T + decision)
        signals.append(s)
        tracker.register(s, disposition="ACCEPTED")
        settle(tracker, name, entry_ms=s.decision_ms+1, exit_ms=s.decision_ms+2,
               available_at_ms=T+receipt, exit_price=101 if win else 99)
    if cancelled:
        tracker.register(signal("K", T+360), disposition="ACCEPTED")
        tracker.cancel("K", event_ms=T+361, available_at_ms=T+430, reason="IOC")
    online = [tracker.gianluca(s, atr_percentile=60, regime_age=3, loss_filter=True).loss_skip
              for s in signals]
    assert online == [False, None, None, True, None if cancelled else True, False]
    history = tracker.as_of(T+600)
    assert [x.signal_id for x in history.settled] == list("BCADEF")
    d = sequence_diagnostics(history)
    assert d["runs"] == 4
    assert d["n_after_nonwin"] == sum(s is True for s in online)
    assert d["win_after_nonwin"] == (0 if cancelled else .5)
    assert d["masked_pending"] == sum(s is None for s in online)
    assert not d["enabled"]


def test_publication_tie_uses_signal_id_in_both_diagnostics_and_online_filter():
    tracker = VirtualTracker()
    for key, decision, receipt, win in (
            ("z", 0, 200, False), ("a", 100, 200, True),
            ("b", 200, 260, True), ("x", 300, 360, False)):
        tracker.register(signal(key, T+decision), disposition="ACCEPTED")
        settle(tracker, key, entry_ms=T+decision+1, exit_ms=T+decision+2,
               available_at_ms=T+receipt, exit_price=101 if win else 99)
    d = sequence_diagnostics(tracker.as_of(T+400))
    assert d["runs"] == 4 and d["n_after_nonwin"] == 1 and d["win_after_nonwin"] == 1


@pytest.mark.parametrize("changes", [{"side": -1}, {"exit_rule": "RANK_BUFFER"}])
def test_pairing_does_not_pool_opposite_directions_or_different_exit_contracts(changes):
    a, b = arm("a", .02), arm("b", .01)
    altered = tuple(replace(row, signal=replace(row.signal, key=replace(row.signal.key, **changes)))
                    for row in b.labels)
    with pytest.raises(ValueError, match="UNMATCHED"):
        paired_expectancy(a, replace(b, labels=altered), **OPTIONS)
    with pytest.raises(ValueError, match="UNMATCHED"):
        paired_expectancy(a, replace(b, labels=(*altered[:-1], b.labels[-1])), **OPTIONS)


def test_no_two_times_cost_without_fill_level_reconciliation():
    a, b = arm("a", .02), arm("b", .01)
    for claimed in (0., .09, .11):
        with pytest.raises(ValueError, match="COST"):
            paired_expectancy(replace(a, extra_costs=(claimed,)*len(a.labels)), b, **OPTIONS)
    missing = label(a.labels[0].signal, .02)  # generic label with no pre-slippage trade price
    with pytest.raises(ValueError, match="COST"):
        paired_expectancy(replace(a, labels=(missing, *a.labels[1:])), b, **OPTIONS)
