"""Layered economic verdict of the certification standard (cert-v2, CHG-2026-11-012)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import numpy as np

from sigforge.application.certification_standard import (
    CRITERIA,
    evaluate_layered_economics,
)

START = datetime(2026, 1, 1, tzinfo=timezone.utc)


def _samples(nets, *, cost_bps=10.0, provenance="HISTORICAL_OOS_RECONSTRUCTED", days_between=1.0):
    out = []
    for i, net in enumerate(nets):
        entry = START + timedelta(days=days_between * i)
        notional = Decimal("100")
        cost = Decimal(str(cost_bps)) * notional / Decimal("10000")
        out.append(SimpleNamespace(
            state="COMPLETE", provenance=provenance, net_bps=Decimal(str(round(float(net), 6))),
            fee=cost / 2, slippage=cost / 2, entry_notional=notional,
            entry_event=SimpleNamespace(event_ts=entry.isoformat()),
            exit_event=SimpleNamespace(event_ts=(entry + timedelta(hours=20)).isoformat())))
    return out


def _strong(n=200):
    return np.random.default_rng(0).normal(60, 100, n)


def test_strong_edge_passes_every_layer():
    out = evaluate_layered_economics(_samples(_strong()), confirmatory_tests=16, planned_notional_usdt=Decimal("100"))
    assert out.verdict == "PASS", out.criteria
    assert set(out.criteria) == set(CRITERIA)
    assert out.cost_source == "modeled"


def test_fewer_than_50_samples_fail():
    out = evaluate_layered_economics(_samples(_strong(40)), confirmatory_tests=16, planned_notional_usdt=Decimal("100"))
    assert out.criteria["n_ge_50"] == "FAIL" and out.verdict == "FAIL"


def test_deflation_by_many_tests_can_fail_a_weak_edge():
    weak = np.random.default_rng(1).normal(14, 100, 300)
    one = evaluate_layered_economics(_samples(weak), confirmatory_tests=1, planned_notional_usdt=Decimal("100"))
    many = evaluate_layered_economics(_samples(weak), confirmatory_tests=500, planned_notional_usdt=Decimal("100"))
    assert many.statistics["dsr"] < one.statistics["dsr"]
    assert many.criteria["dsr_ge_0_95"] == "FAIL"


def test_low_annualized_sharpe_fails():
    # same per-trade Sharpe, but one trade a month -> ~12 trades a year
    out = evaluate_layered_economics(_samples(_strong(), days_between=30.0), confirmatory_tests=16,
                                     planned_notional_usdt=Decimal("100"))
    assert out.criteria["sharpe_annualized_gt_1_5"] == "PASS"
    sparse = evaluate_layered_economics(_samples(np.random.default_rng(2).normal(10, 100, 200), days_between=30.0),
                                        confirmatory_tests=16, planned_notional_usdt=Decimal("100"))
    assert sparse.criteria["sharpe_annualized_gt_1_5"] == "FAIL"


def test_doubled_cost_fails_a_thin_edge():
    out = evaluate_layered_economics(_samples(np.full(100, 5.0) + np.random.default_rng(3).normal(0, 1, 100),
                                              cost_bps=10.0),
                                     confirmatory_tests=16, planned_notional_usdt=Decimal("100"))
    assert out.criteria["net_mean_gt_0_at_2x_cost"] == "FAIL"


def test_capacity_beyond_the_validated_notional_is_unknown():
    out = evaluate_layered_economics(_samples(_strong()), confirmatory_tests=16, planned_notional_usdt=Decimal("5000"))
    assert out.criteria["capacity_within_validated_notional"] == "UNKNOWN"
    assert out.verdict == "UNKNOWN"
    none = evaluate_layered_economics(_samples(_strong()), confirmatory_tests=16, planned_notional_usdt=None)
    assert none.criteria["capacity_within_validated_notional"] == "UNKNOWN"


def test_mixed_provenance_fails():
    samples = _samples(_strong(100)) + _samples(_strong(100), provenance="REAL_EXCHANGE_FILL")
    out = evaluate_layered_economics(samples, confirmatory_tests=16, planned_notional_usdt=Decimal("100"))
    assert out.criteria["cost_source_single"] == "FAIL" and out.cost_source == "mixed"


def test_missing_timestamps_make_sharpe_unknown():
    samples = _samples(_strong())
    samples[0].exit_event = None
    out = evaluate_layered_economics(samples, confirmatory_tests=16, planned_notional_usdt=Decimal("100"))
    assert out.criteria["sharpe_annualized_gt_1_5"] == "UNKNOWN" and out.verdict == "UNKNOWN"


def test_unknown_trial_count_is_unknown():
    out = evaluate_layered_economics(_samples(_strong()), confirmatory_tests=None, planned_notional_usdt=Decimal("100"))
    assert out.criteria["dsr_ge_0_95"] == "UNKNOWN" and out.verdict == "UNKNOWN"


def test_incomplete_samples_are_ignored():
    samples = _samples(_strong(60))
    samples[0].state = "INVALID"
    out = evaluate_layered_economics(samples, confirmatory_tests=16, planned_notional_usdt=Decimal("100"))
    assert out.statistics["n"] == 59
