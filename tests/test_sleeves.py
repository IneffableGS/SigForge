"""Several strategies in one account (staged-capital ladder, CHG-2026-11-032): each declared in the signed scope with
its tier, equity, sizing and stop; orders go on the net target; each strategy's PnL is attributed virtually (its
own targets times the mark changes); a strategy whose virtual loss reaches its stop is zeroed, the others go on."""
from __future__ import annotations

import pytest

from sigforge.application import sleeves as sl

RAW = [
    {"id": "S1", "rule": "H-LOWVOL-1W", "environments": ["demo", "mainnet"], "tier": 1, "equity_usdt": 120.0,
     "gross_cap_usdt": 110.0, "stop_usdt": 30.0},
    {"id": "S2", "rule": "S2-TSMOM-VT-1W", "environments": ["demo"], "tier": 0, "equity_usdt": 120.0,
     "target_annual_vol": 0.25, "risk_multiplier": 1.3, "max_gross_usdt": 240.0, "stop_usdt": 30.0,
     "excluded_symbols": ["BTCUSDT"]},
]


def test_sleeves_are_read_from_the_scope_per_environment():
    specs = sl.parse_sleeves(RAW)
    assert [s.id for s in sl.for_environment(specs, "demo")] == ["S1", "S2"]
    assert [s.id for s in sl.for_environment(specs, "mainnet")] == ["S1"]
    s2 = sl.for_environment(specs, "demo")[1]
    assert (s2.tier, s2.target_annual_vol, s2.risk_multiplier, s2.excluded_symbols) == (0, 0.25, 1.3, ("BTCUSDT",))
    with pytest.raises(ValueError):
        sl.parse_sleeves([{**RAW[0], "stop_usdt": None}])  # a strategy needs its own stop
    with pytest.raises(ValueError):
        sl.parse_sleeves([RAW[0], RAW[0]])  # ids are unique


def test_orders_go_on_the_net_target():
    net = sl.combine({"S1": {"ETHUSDT": 30.0, "UNIUSDT": -10.0}, "S2": {"ETHUSDT": -12.0, "SOLUSDT": 20.0}})
    assert net == {"ETHUSDT": pytest.approx(18.0), "UNIUSDT": -10.0, "SOLUSDT": 20.0}


def test_virtual_pnl_is_the_strategys_own_targets_times_the_mark_change():
    state = sl.record_execution({}, {"S1": {"ETHUSDT": 30.0}, "S2": {"ETHUSDT": -12.0, "SOLUSDT": 20.0}},
                                marks={"ETHUSDT": 2000.0, "SOLUSDT": 100.0}, at="2026-11-09T00:45:00+00:00")
    marks = {"ETHUSDT": 2100.0, "SOLUSDT": 90.0}  # ETH +5%, SOL -10%
    assert sl.provisional_pnl(state["S1"], marks) == pytest.approx(1.5)
    assert sl.provisional_pnl(state["S2"], marks) == pytest.approx(-0.6 - 2.0)
    state = sl.record_execution(state, {"S1": {"ETHUSDT": 30.0}, "S2": {}}, marks=marks, at="2026-11-16T00:45:00+00:00")
    assert state["S2"]["cum_pnl_usdt"] == pytest.approx(-2.6) and state["S2"]["targets"] == {}
    assert [h["pnl_usdt"] for h in state["S1"]["history"]] == [pytest.approx(1.5)]


def test_a_strategy_whose_virtual_loss_reaches_its_stop_is_zeroed_and_the_others_go_on():
    specs = sl.parse_sleeves(RAW)
    state = sl.record_execution({}, {"S1": {"ETHUSDT": 30.0}, "S2": {"SOLUSDT": 100.0}},
                                marks={"ETHUSDT": 2000.0, "SOLUSDT": 100.0}, at="2026-11-09T00:45:00+00:00")
    stopped = sl.stopped(state, sl.for_environment(specs, "demo"), {"ETHUSDT": 2000.0, "SOLUSDT": 69.0})
    assert stopped == {"S2": pytest.approx(-31.0)}
    books = sl.apply_stops({"S1": {"ETHUSDT": 30.0}, "S2": {"SOLUSDT": 95.0}}, set(stopped) | {"S3"})
    assert books == {"S1": {"ETHUSDT": 30.0}, "S2": {}}
    state = sl.record_execution(state, books, marks={"ETHUSDT": 2000.0, "SOLUSDT": 69.0},
                                at="2026-11-16T00:45:00+00:00", stopped=set(stopped))
    assert state["S2"]["stopped"] is True
    assert sl.apply_stops({"S2": {"SOLUSDT": 50.0}}, sl.already_stopped(state)) == {"S2": {}}  # stays stopped
