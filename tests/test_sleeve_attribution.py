from dataclasses import replace

import pytest

from sigforge.layer7_evolution.research.sleeve_attribution import (
    SleeveState, Sleeves, incremental_es, net_plan, reconcile,
)
from sigforge.layer7_evolution.research.tail_scenarios import historical_scenarios
from tests.test_tail_scenarios import _inputs


def test_internal_cross_is_not_external_turnover_and_keeps_virtual_risk():
    initial = SleeveState("A", 1, 100, 2)
    plan = net_plan(initial, Sleeves(3, -3), account_qty=0)
    assert plan.new_delta == 0 and plan.internal == Sleeves(3, -3)
    assert not plan.authorizes_orders
    state = reconcile(plan, event_ms=2, mark=100, filled_qty=0, fill_price=None, fee=0, funding=0,
                      cancelled=False, account_qty=0, account_pnl_delta=0)
    assert state.virtual_notional == 1200 and state.quantity.total == 0
    close = net_plan(state, Sleeves(), account_qty=0)
    after = reconcile(close, event_ms=3, mark=110, filled_qty=0, fill_price=None, fee=0, funding=0,
                      cancelled=False, account_qty=0, account_pnl_delta=0)
    assert after.net_pnl == Sleeves(60, -60) and after.virtual_notional == 0


@pytest.mark.parametrize("side", [1, -1])
def test_partial_fill_pending_order_and_rejection_do_not_double_reserve(side):
    start = SleeveState("A", 1, 100, 2)
    target = Sleeves(6*side, 2*side)
    plan = net_plan(start, target, account_qty=0)
    first = reconcile(plan, event_ms=2, mark=100, filled_qty=4*side, fill_price=100+side, fee=2,
                      funding=0, cancelled=False, account_qty=4*side, account_pnl_delta=-10)
    assert first.quantity == first.outstanding == Sleeves(3*side, side)
    assert first.reserved_notional == 800
    assert first.fees == Sleeves(1.5, 0.5)
    with pytest.raises(ValueError, match="CANCEL"):
        net_plan(first, Sleeves(), account_qty=4*side)
    again = net_plan(first, target, account_qty=4*side)
    assert again.new_delta == 0
    end = reconcile(again, event_ms=3, mark=101, filled_qty=0, fill_price=None, fee=0, funding=2,
                    cancelled=True, account_qty=4*side, account_pnl_delta=8*side+2)
    assert end.outstanding == Sleeves() and end.funding == Sleeves(1.5, 0.5)
    assert end.net_pnl.total == -10 + 8*side + 2
    assert net_plan(end, target, account_qty=4*side).new_delta == 4*side


def test_unequal_opposing_order_and_funding_allocated_to_net_side_only():
    plan = net_plan(SleeveState("A", 1, 100, 1), Sleeves(5, -3), account_qty=0)
    assert plan.internal == Sleeves(3, -3) and plan.external == Sleeves(2, 0)
    s = reconcile(plan, event_ms=2, mark=100, filled_qty=2, fill_price=101, fee=1, funding=0,
                  cancelled=True, account_qty=2, account_pnl_delta=-3)
    assert s.fees == Sleeves(1, 0)
    close = net_plan(s, Sleeves(), account_qty=2)
    after = reconcile(close, event_ms=3, mark=105, filled_qty=-2, fill_price=104, fee=1, funding=-1,
                      cancelled=True, account_qty=0, account_pnl_delta=6)
    assert after.net_pnl == Sleeves(18, -15)
    assert after.funding == Sleeves(-1, 0) and after.fees.total == 2


@pytest.mark.parametrize("fault", [
    {"event_ms": 0}, {"filled_qty": -1}, {"filled_qty": 3}, {"account_qty": 1},
    {"fee": 1}, {"funding": 1}, {"mark": float("nan")}, {"account_pnl_delta": 1e-5},
])
def test_unbacked_account_events_fail_closed(fault):
    p = net_plan(SleeveState("A", 1, 100, 2), Sleeves(1, 1), account_qty=0)
    base = dict(event_ms=1, mark=100, filled_qty=0, fill_price=None, fee=0, funding=0,
                cancelled=False, account_qty=0, account_pnl_delta=0)
    with pytest.raises(ValueError):
        reconcile(p, **(base | fault))


def test_shared_scenarios_require_identical_underlying_history():
    data = _inputs()
    base = historical_scenarios(**data)
    data["weights"] = {"A": 0.2, "B": -0.4}
    combined = historical_scenarios(**data)
    assert incremental_es(base, combined)["incremental_es"] == pytest.approx(combined.es-base.es)
    data["returns"]["B"][1] += 0.001
    for invalid in (historical_scenarios(**data), replace(combined, horizon_ms=24*3600000),
                    replace(combined, es=0.8), replace(combined, losses=())):
        with pytest.raises(ValueError):
            incremental_es(base, invalid)
