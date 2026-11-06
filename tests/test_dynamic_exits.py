"""The dynamic exit of an S1 position (owner 2026-11-06: "要利用一切手段、技术、算法来制定每个仓位最合理的盈利条件";
CHG-2026-11-043): at each daily close a model estimates the return of holding the position to the Sunday close
from what is known then; the position closes when that estimate does not pay the cost of closing and buying back."""
from __future__ import annotations

import numpy as np
import pytest

from sigforge.layer7_evolution.research import dynamic_exits as dx
from sigforge.layer7_evolution.research import position_exits as px

FLAT = [(100.0, 101.0, 99.0, 100.0)] * 7


def test_the_simulator_closes_a_position_at_the_close_a_model_chose():
    days = [(100.0, 101.0, 99.0, 100.0), (100.0, 103.0, 99.0, 102.0), (102.0, 105.0, 101.0, 104.0),
            *[(104.0, 104.0, 90.0, 90.0)] * 4]
    weeks = [{"day": "2024-01-01", "targets": {"A": 50.0}, "entry": {"A": 100.0}, "sigma_w": {"A": 0.05},
              "days": {"A": days}, "funding": {"A": 0.0}}]
    held = px.simulate(weeks, px.ExitRule("BASE"), equity=120.0, cost_bps=0.0, slip=0.0)
    out = px.simulate(weeks, px.ExitRule("MODEL"), equity=120.0, cost_bps=0.0, slip=0.0,
                      close_exits={"2024-01-01": {"A": 2}})
    assert held[0]["gross"] == pytest.approx(-5.0) and out[0]["gross"] == pytest.approx(2.0)  # sold at 104 on Wednesday
    assert out[0]["exits"] == {"model": 1}


def test_rows_carry_only_what_is_known_at_each_close_and_the_remaining_return():
    days = [(100.0, 102.0, 98.0, 101.0), (101.0, 104.0, 100.0, 103.0), *[(103.0, 103.0, 103.0, 103.0)] * 4,
            (103.0, 106.0, 102.0, 105.0)]
    rows = dx.position_rows(week_day="2024-01-01", sym="A", side=-1, entry=100.0, sigma_w=0.1, days=days,
                            vol_rank=0.9, market=[0.0, 0.01, 0.01, 0.01, 0.01, 0.01, 0.02],
                            btc=[0.0] * 7, funding_by_day=[0.0001] * 7, pre_closes=[95.0, 96, 97, 98, 99, 100, 100.0])
    assert [r["day"] for r in rows] == [0, 1, 2, 3, 4, 5]  # no decision at the Sunday close
    r1 = rows[1]
    assert r1["ret_sigma"] == pytest.approx(-0.3)  # short, price +3% = -0.3 sigma
    assert r1["mfe_sigma"] == pytest.approx(0.2) and r1["mae_sigma"] == pytest.approx(-0.4)  # low 98 / high 104
    assert r1["fund_since"] == pytest.approx(0.0002)  # a short receives a positive rate
    assert r1["y"] == pytest.approx(-(105.0 / 103.0 - 1) / 0.1)  # to Sunday: +1.94% against the short
    assert r1["mkt_sigma"] == pytest.approx(-0.1) and set(dx.FEATURES) <= set(r1)


def test_walk_forward_fits_each_leg_only_on_weeks_complete_before_the_retraining():
    seen = []

    class Mean:
        def fit(self, x, y):
            seen.append(len(y))
            self.m = float(np.mean(y))
            return self

        def predict(self, x):
            return np.full(len(x), self.m)

    from datetime import date, timedelta

    rows = {}
    for w in range(6):
        day = (date(2024, 1, 1) + timedelta(weeks=w)).isoformat()
        rows[day] = [{"week": day, "sym": s, "side": side, "day": 0, **{f: 0.0 for f in dx.FEATURES},
                      "y": float(w) * side} for s, side in (("L", 1), ("S", -1))]
    preds = dx.walk_forward(rows, make_model=Mean, first_oos="2024-01-22", retrain_every=2, embargo_weeks=1)
    assert sorted({k[0] for k in preds}) == ["2024-01-22", "2024-01-29", "2024-02-05"]
    # retrain on 01-22: weeks 01-01 and 01-08 (01-15 is the embargo), each leg alone; then on 02-05
    assert seen == [2, 2, 4, 4]
    assert preds[("2024-01-22", "L", 0)] == pytest.approx(0.5) and preds[("2024-01-22", "S", 0)] == pytest.approx(-0.5)


def test_a_position_closes_at_the_first_close_whose_estimate_does_not_pay_the_cost():
    rows = [{"week": "W", "sym": "A", "side": 1, "day": d, "sigma_w": 0.1} for d in range(6)]
    preds = {("W", "A", 0): 0.5, ("W", "A", 1): -0.01, ("W", "A", 2): -0.2, ("W", "A", 3): -0.9}
    # the cost of closing and buying back: 27 bps = 0.027 sigma at 10% weekly volatility
    assert dx.exit_days(rows, preds, cost=0.0027) == {"W": {"A": 2}}
    assert dx.exit_days(rows, {("W", "A", d): 0.1 for d in range(6)}, cost=0.0027) == {}
