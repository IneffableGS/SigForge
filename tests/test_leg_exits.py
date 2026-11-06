"""Exits inside the week for one leg of the S1 weekly book (owner 2026-11-06 "可以开始做①"; CHG-2026-11-042): a forward
test on demo of the short-leg stop and take-profit at 2 weekly sigma, set at each Monday rebalance."""
from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.application import leg_exits as lx

AT = datetime(2026, 11, 9, 0, 50, tzinfo=timezone.utc)
SPEC = lx.parse_exit_spec({"environments": ["demo"], "legs": "short", "stop_sigma": 2.0, "take_sigma": 2.0})


def test_the_spec_is_read_from_the_scope():
    assert (SPEC.environments, SPEC.legs, SPEC.stop_sigma, SPEC.take_sigma) == (("demo",), "short", 2.0, 2.0)
    assert SPEC.applies("demo") and not SPEC.applies("mainnet")
    with pytest.raises(ValueError, match="legs"):
        lx.parse_exit_spec({"environments": ["demo"], "legs": "middle", "stop_sigma": 2.0})
    with pytest.raises(ValueError, match="stop_sigma or take_sigma"):
        lx.parse_exit_spec({"environments": ["demo"], "legs": "short"})


def test_levels_are_set_for_the_short_leg_only_from_the_execution_marks():
    state = lx.set_levels({"UNIUSDT": -20.0, "SOLUSDT": 40.0}, {"UNIUSDT": 5.0, "SOLUSDT": 100.0},
                          {"UNIUSDT": 0.1, "SOLUSDT": 0.05}, SPEC, at=AT, plan_id="202611090050")
    assert set(state["levels"]) == {"UNIUSDT"}
    lv = state["levels"]["UNIUSDT"]
    assert (lv["entry"], lv["stop"], lv["take"]) == pytest.approx((5.0, 6.0, 4.0))  # 5 x (1 +- 2 x 10%)
    assert lv["qty"] == pytest.approx(-4.0) and state["plan_id"] == "202611090050"


def test_a_level_without_a_volatility_is_not_set():
    state = lx.set_levels({"UNIUSDT": -20.0}, {"UNIUSDT": 5.0}, {}, SPEC, at=AT, plan_id="p")
    assert state["levels"] == {} and state["skipped"] == ["UNIUSDT"]


def test_the_weekly_sigma_uses_the_newest_bars_up_to_three_days_back():
    from datetime import date, timedelta

    day = date(2026, 11, 6)
    closes = {f"{(day - timedelta(days=k)).isoformat()}T00:00:00+00:00": 100.0 * (1.02 if k % 2 else 0.98)
              for k in range(2, 40)}  # the newest bar is two days old (the crypto index task lags)
    sig = lx.weekly_sigma(closes, day)
    assert sig is not None and sig > 0
    assert lx.weekly_sigma(closes, day, max_lag_days=0) is None  # without the allowance: no volatility
    assert lx.weekly_sigma({}, day) is None


def test_a_mark_through_a_level_is_due_once():
    state = lx.set_levels({"UNIUSDT": -20.0, "WLDUSDT": -10.0}, {"UNIUSDT": 5.0, "WLDUSDT": 1.0},
                          {"UNIUSDT": 0.1, "WLDUSDT": 0.1}, SPEC, at=AT, plan_id="p")
    assert lx.due(state, {"UNIUSDT": 5.9, "WLDUSDT": 1.1}) == {}
    assert lx.due(state, {"UNIUSDT": 6.01, "WLDUSDT": 0.79}) == {"UNIUSDT": "stop", "WLDUSDT": "take"}
    state = lx.mark_done(state, "UNIUSDT", "stop", 6.01, at=AT)
    assert lx.due(state, {"UNIUSDT": 7.0, "WLDUSDT": 1.0}) == {}
    assert state["done"]["UNIUSDT"]["kind"] == "stop"
