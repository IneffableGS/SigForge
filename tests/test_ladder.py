"""The weekly ladder report (staged-capital ladder §2.2-2.4, CHG-2026-11-033): per strategy, the tier, the weeks
observed and the three promotion criteria - operations, measured cost, returns against the halved expectation -
with a verdict; promotion itself needs the owner to transfer the funds and confirm."""
from __future__ import annotations

import math

import pytest

from sigforge.application import ladder as ld

EXPECT = {"weekly_return": 0.0015, "weekly_std": 0.036}


def _weeks(rets, equity=120.0):
    return [{"at": f"2026-11-{9 + 7 * i:02d}T00:45:00+00:00", "pnl_usdt": r * equity} for i, r in enumerate(rets)]


def test_the_return_band_of_each_tier():
    # tier 1 -> 2: cumulative >= expected - 2 sigma sqrt(n)
    n = 4
    floor = EXPECT["weekly_return"] * n - 2.0 * EXPECT["weekly_std"] * math.sqrt(n)
    assert ld.returns_ok(1, floor + 1e-9, n, EXPECT) and not ld.returns_ok(1, floor - 1e-6, n, EXPECT)
    # tier 2 -> 3: also above zero
    assert not ld.returns_ok(2, -0.001, 12, EXPECT) and ld.returns_ok(2, 0.01, 12, EXPECT)
    # tier 3 -> 4: t >= 1 on the live weeks
    assert ld.returns_ok(3, 1.01 * EXPECT["weekly_std"] * math.sqrt(26), 26, EXPECT)
    assert not ld.returns_ok(3, 0.99 * EXPECT["weekly_std"] * math.sqrt(26), 26, EXPECT)


def test_below_the_three_sigma_floor_a_strategy_is_demoted():
    n = 4
    floor3 = EXPECT["weekly_return"] * n - 3.0 * EXPECT["weekly_std"] * math.sqrt(n)
    assert ld.below_floor(floor3 - 1e-6, n, EXPECT) and not ld.below_floor(floor3 + 1e-6, n, EXPECT)


def test_cost_is_fees_plus_slippage_against_the_planned_price():
    orders = [{"side": "BUY", "planned_price": 100.0, "fill_price": 100.05, "notional": 50.0, "fee": 0.025},
              {"side": "SELL", "planned_price": 10.0, "fill_price": 9.99, "notional": 30.0, "fee": 0.015}]
    c = ld.measured_cost(orders)
    assert c["fee_bps_per_side"] == pytest.approx(5.0)
    assert c["slippage_bps_per_side"] == pytest.approx((5.0 * 50 + 10.0 * 30) / 80)
    # (5 + 6.875) x 2 = 23.75 bps round trip > the 17 bps assumption + 5
    assert ld.cost_ok(c, assumed_round_trip_bps=17.0) is False
    assert ld.cost_ok({"fee_bps_per_side": 5.0, "slippage_bps_per_side": 2.0}, assumed_round_trip_bps=17.0) is True
    assert ld.cost_ok(None, assumed_round_trip_bps=17.0) is None  # no fills yet: unknown, never a pass


def test_the_verdict_needs_the_minimum_weeks_and_all_three_criteria():
    good = _weeks([0.01, 0.0, 0.005, 0.002])
    r = ld.verdict(tier=1, history=good, equity=120.0, expectation=EXPECT, runs_failed=0,
                   cost={"fee_bps_per_side": 5.0, "slippage_bps_per_side": 1.0}, assumed_round_trip_bps=17.0)
    assert r["verdict"] == "PROMOTABLE" and r["weeks"] == 4 and r["criteria"] == {
        "weeks": True, "operations": True, "cost": True, "returns": True}
    early = ld.verdict(tier=1, history=good[:2], equity=120.0, expectation=EXPECT, runs_failed=0,
                       cost={"fee_bps_per_side": 5.0, "slippage_bps_per_side": 1.0}, assumed_round_trip_bps=17.0)
    assert early["verdict"] == "OBSERVING" and early["weeks_to_go"] == 2
    failing = ld.verdict(tier=1, history=good, equity=120.0, expectation=EXPECT, runs_failed=1,
                         cost={"fee_bps_per_side": 5.0, "slippage_bps_per_side": 1.0}, assumed_round_trip_bps=17.0)
    assert failing["verdict"] == "OBSERVING" and failing["criteria"]["operations"] is False
    crash = ld.verdict(tier=1, history=_weeks([-0.15, -0.05]), equity=120.0, expectation=EXPECT, runs_failed=0,
                       cost=None, assumed_round_trip_bps=17.0)
    assert crash["verdict"] == "DEMOTE"
    stopped = ld.verdict(tier=1, history=good, equity=120.0, expectation=EXPECT, runs_failed=0, cost=None,
                         assumed_round_trip_bps=17.0, stopped=True)
    assert stopped["verdict"] == "STOPPED"


EVENT_EXPECT = {"event_return": 0.0307, "event_std": 0.404, "notional_usdt": 10.0}


def test_an_event_strategy_needs_four_weeks_and_four_completed_events_at_tier_one():
    # CHG-2026-11-038: the unit is the completed event; the bands are per event on its notional, in USDT
    r = ld.event_verdict(tier=1, completed=4, weeks=5, cum_pnl_usdt=1.0, expectation=EVENT_EXPECT, runs_failed=0)
    assert r["verdict"] == "PROMOTABLE" and r["criteria"] == {"weeks": True, "events": True, "operations": True,
                                                              "returns": True}
    few = ld.event_verdict(tier=1, completed=2, weeks=6, cum_pnl_usdt=3.0, expectation=EVENT_EXPECT, runs_failed=0)
    assert few["verdict"] == "OBSERVING" and few["criteria"]["events"] is False and few["events_to_go"] == 2
    # 4 events: expected +1.23 USDT, 3 sigma sqrt(4) = 24.2 USDT below it is the floor
    crash = ld.event_verdict(tier=1, completed=4, weeks=5, cum_pnl_usdt=-23.5, expectation=EVENT_EXPECT, runs_failed=0)
    assert crash["verdict"] == "DEMOTE"
    none_yet = ld.event_verdict(tier=1, completed=0, weeks=0, cum_pnl_usdt=0.0, expectation=EVENT_EXPECT, runs_failed=0)
    assert none_yet["verdict"] == "OBSERVING" and none_yet["criteria"]["returns"] is False
    assert ld.event_verdict(tier=1, completed=4, weeks=5, cum_pnl_usdt=1.0, expectation=EVENT_EXPECT, runs_failed=0,
                            stopped=True)["verdict"] == "STOPPED"
