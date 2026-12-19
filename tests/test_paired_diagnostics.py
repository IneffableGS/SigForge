"""Resampling diagnostics with generated returns and explicit time windows."""
from dataclasses import replace

import pytest

from sigforge.layer7_evolution.research.paired_diagnostics import (
    Arm, exploratory_fdr, paired_expectancy, sequence_diagnostics,
)
from sigforge.layer7_evolution.research.virtual_signals import VirtualTracker
from tests.test_net_expectancy import D, features, label
from tests.test_virtual_signals import T, settle, signal


def arm(name, shift):
    rows = tuple(label(features(day=i, symbol=s), 0.01 * ((i+1)%3-1) + shift)
                 for i in range(42) for s in ("A", "B"))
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
