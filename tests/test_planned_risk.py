"""Synthetic invariants for the shared account. No research campaign inputs."""
from dataclasses import replace
from itertools import permutations

import pytest

from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    PerpetualVenueConstraint,
)
from sigforge.layer7_evolution.research.planned_risk import (
    Candidate,
    Exposure,
    RiskBudget,
    account_risk,
    allocate_increases,
)

BASE = RiskBudget(stress_loss=0.10, gap_fraction=0.0)


def lot(symbol="A", qty=200.0, **kwargs):
    return replace(Exposure("CS", symbol, qty, 100.0, 1.0, 0.0), **kwargs)


def request(symbol="A", qty=200.0, score=1.0, **kwargs):
    return Candidate(
        lot(symbol, qty, **kwargs), score, 10_000_000.0,
        PerpetualVenueConstraint(symbol, 0.01, 0.1, 0.1, 5),
    )


def plan(*orders, budget=BASE, current=(), pending=(), counts=None, equity=100_000.0):
    return allocate_increases(
        orders, equity=equity, current=current, pending=pending, budget=budget,
        filled_today=counts or {},
    )


def test_no_stop_stress_and_break_even_are_not_zero_risk():
    held = (lot(qty=2, stop=95, multiplier=3, exit_fraction=0.001),
            lot("B", -2, stop=104), lot("C", 1))
    risk = account_risk(held, replace(BASE, gap_fraction=0.002))
    assert risk.loss == pytest.approx(30 + 8 + 10 + 0.6 + 1.8)
    assert risk.gross == 900 and risk.net == 500
    assert risk.margin == 900
    assert account_risk((lot(qty=1, stop=105),), BASE).loss == 0


def test_atomic_permutation_same_time_and_order_release():
    orders = [request(s) for s in "EDCBA"]
    base = plan(*orders)
    assert [row.candidate.lot.symbol for row in base] == list("ABCDE")
    assert [row.quantity for row in base] == [50, 50, 50, 50, 0]
    assert base[-1].reason == "NO_CAPACITY"
    for p in permutations(orders):
        assert plan(*p) == base
    pending = tuple(row.reserved for row in base[:4])
    assert plan(request("X"), pending=pending)[0].quantity == 0
    # Half filled, half still reserved. Cancellation releases only the unfilled half.
    current = (replace(pending[0], quantity=25),)
    remaining = (base[0].remaining(25), *pending[1:])
    assert plan(request("X"), current=current, pending=remaining)[0].quantity == 0
    assert plan(request("X"), current=current, pending=pending[1:])[0].quantity == 25
    assert base[0].remaining(50) is None
    with pytest.raises(ValueError):
        base[0].remaining(-1)


def test_ranking_liquidity_and_nonpositive_side_cap():
    first = request("B", score=2)
    second = replace(request("A", score=2), liquidity_usdt=150)
    result = plan(request("C"), second, first)
    assert [r.candidate.lot.symbol for r in result] == ["B", "A", "C"]
    assert result[1].quantity == 1.5
    assert plan(request(qty=-200), budget=replace(BASE, max_net=0.01))[0].quantity == -10
    assert plan(request(), budget=replace(BASE, scale_down=False))[0].reason == "OVER_LIMIT"
    assert plan(request(), current=(lot(qty=-1),))[0].reason == "EXIT_FIRST"
    assert plan(request(), pending=(lot(qty=1),))[0].reason == "ORDER_PENDING"
    assert plan(request(), equity=0)[0].reason == "NO_EQUITY"


def test_notional_multiplier_cost_step_and_hard_constraints():
    b = replace(BASE, stress_loss=0.001)
    q = plan(request(multiplier=3), budget=b)[0]
    assert q.quantity == 83.3  # 25000 / 300, rounded down
    assert plan(request(qty=0.01))[0].quantity == 0
    small = request(qty=0.1)
    small = replace(small, venue=replace(small.venue, min_notional=20))
    assert plan(small)[0].reason == "BELOW_MIN_NOTIONAL"
    costly = request(stop=99, exit_fraction=0.01, entry_fraction=0.01)
    r = plan(costly)[0]
    assert 0 < r.quantity < 500 / 3
    assert account_risk((r.reserved,), BASE).loss <= 0.005 * (100_000 - r.quantity)
    assert plan(request(stop=101))[0].reason == "INVALID_STOP"
    assert plan(request(qty=-10, stop=99))[0].reason == "INVALID_STOP"


def test_intra_caps_and_actual_daily_counts():
    orders = [request(s, qty=1, book="INTRA") for s in "ADBC"]
    assert [o.quantity for o in plan(*orders)] == [1, 1, 1, 0]
    assert plan(orders[0], counts={"A": 3})[0].reason == "DAILY_LIMIT"
    assert plan(orders[0], counts={"A": 2})[0].quantity == 1
    assert plan(request(qty=1), counts={"A": 3})[0].quantity == 1
    result = plan(*(request(str(i), qty=1) for i in range(9)))
    assert result[-1].reason == "POSITION_LIMIT"


def test_beta_group_and_independent_sleeves_never_relax_on_missing_inputs():
    bn = replace(BASE, max_abs_beta=0.05)
    assert plan(request(), budget=bn)[0].reason == "MISSING_BETA"
    assert plan(request(beta=1.1), budget=bn)[0].reason == "BATCH_BETA"
    both = plan(request("B", beta=1.1), request("A", -200, beta=1.1), budget=bn)
    assert [r.quantity for r in both] == [-50, 50]
    g = replace(BASE, group_cap=0.06)
    assert plan(request(), budget=g)[0].reason == "MISSING_GROUP"
    both = plan(request(group="x"), request("B", group="x"), budget=g)
    assert [o.quantity for o in both] == [50, 10]
    with pytest.raises(ValueError, match="sleeve"):
        plan(request(), request("B", book="INTRA"))
    both = plan(request(), request("B"), request("C"), request("D", book="INTRA"),
                budget=replace(BASE, split_sleeves=True))
    assert [r.quantity for r in both] == [50, 50, 0, 50]


@pytest.mark.parametrize("kwargs", [
    {"stress_loss": 0}, {"max_loss": 0.03}, {"trade_loss": 0.01},
    {"max_gross": 1.1}, {"max_symbol": 0.26}, {"max_positions": 9},
    {"gap_fraction": -0.01}, {"max_net": float("nan")}, {"max_abs_beta": 0.1},
])
def test_invalid_policy_fails_closed(kwargs):
    with pytest.raises(ValueError):
        replace(BASE, **kwargs)


def test_invalid_inputs_and_duplicate_orders():
    with pytest.raises(ValueError):
        plan(request(), request())
    for bad in (float("nan"), float("inf"), -1):
        with pytest.raises(ValueError):
            plan(request(multiplier=bad))
        with pytest.raises(ValueError):
            plan(replace(request(), liquidity_usdt=bad))
