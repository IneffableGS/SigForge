"""Trend following, time-series momentum (S2 of the staged-capital ladder, CHG-2026-11-028): per-symbol
direction from past returns, inverse-volatility weights, weekly holding with costs and funding. Point in time:
a rebalance on Monday D reads closes up to Sunday D-1 only."""
from __future__ import annotations

import math
from datetime import date, timedelta

import pytest

from sigforge.layer7_evolution.research import trend_following as tf

MONDAY = date(2026, 6, 1)


def _closes(start_price: float, daily: float, *, days: int = 120, end: date = MONDAY + timedelta(days=13)):
    """``days`` closes ending at ``end``; ``daily`` is the daily log return (a function of the offset or a constant)."""
    out, price = {}, start_price
    first = end - timedelta(days=days - 1)
    for k in range(days):
        d = first + timedelta(days=k)
        step = daily(k) if callable(daily) else daily
        price = price * math.exp(step) if k else price
        out[d.isoformat()] = price
    return out


def test_the_signal_is_the_mean_direction_of_the_four_and_twelve_week_returns():
    assert tf.trend_signal(_closes(100, 0.01), MONDAY) == 1.0
    assert tf.trend_signal(_closes(100, -0.01), MONDAY) == -1.0
    # down over twelve weeks, up over the last four: the two lookbacks disagree
    mixed = _closes(100, lambda k: -0.02 if k < 90 else 0.03)
    assert tf.trend_signal(mixed, MONDAY) == 0.0


def test_the_signal_reads_nothing_from_the_rebalance_day_on():
    closes = _closes(100, 0.01)
    before = tf.trend_signal(closes, MONDAY)
    closes[MONDAY.isoformat()] = 1.0  # a crash on Monday itself is not known at the rebalance
    assert tf.trend_signal(closes, MONDAY) == before
    del closes[(MONDAY - timedelta(days=84 + 1)).isoformat()]
    assert tf.trend_signal(closes, MONDAY) is None  # a missing lookback close gives no signal


def test_weights_scale_by_inverse_volatility_and_sum_to_one_in_absolute_value():
    calm = _closes(100, lambda k: 0.004 + (0.01 if k % 2 else -0.01))
    wild = _closes(100, lambda k: -0.004 + (0.04 if k % 2 else -0.04))
    flat = _closes(100, lambda k: (0.01 if k % 2 else -0.01) if k < 100 else 0.0)
    w = tf.target_weights({"CALMUSDT": calm, "WILDUSDT": wild, "BTCUSDT": calm, "FLATUSDT": flat},
                          ["CALMUSDT", "WILDUSDT", "BTCUSDT", "FLATUSDT"], MONDAY, excluded=("BTCUSDT",))
    assert set(w) <= {"CALMUSDT", "WILDUSDT", "FLATUSDT"} and "BTCUSDT" not in w
    assert w["CALMUSDT"] > 0 > w["WILDUSDT"]
    assert abs(w["CALMUSDT"]) > abs(w["WILDUSDT"])  # four times the volatility, about a quarter of the weight
    assert sum(abs(v) for v in w.values()) == pytest.approx(1.0)


def test_a_week_holds_from_sunday_close_to_the_next_sunday_close_net_of_costs_and_funding():
    up = _closes(100, lambda k: 0.01 + (0.005 if k % 2 else -0.005))  # rising, with volatility
    members = {"2026-06": ["AUSDT"]}
    ms = lambda d: int((d - date(1970, 1, 1)).total_seconds() * 1000)  # noqa: E731
    funding = {"AUSDT": [(ms(MONDAY) + 8 * 3600 * 1000 * i, 0.0001) for i in range(21)]}  # 7 days x 3
    [week] = tf.weekly_periods(members, {"AUSDT": up}, funding, start=MONDAY, end=MONDAY,
                               cost_bps_per_side=8.5)
    gross = up[(MONDAY + timedelta(days=6)).isoformat()] / up[(MONDAY - timedelta(days=1)).isoformat()] - 1
    assert week["gross"] == pytest.approx(gross)
    assert week["turnover"] == pytest.approx(1.0) and week["cost"] == pytest.approx(8.5e-4)
    assert week["funding"] == pytest.approx(-21 * 0.0001)  # a long pays positive funding
    assert week["net"] == pytest.approx(gross - 8.5e-4 - 21 * 0.0001)
    assert week["net_exposure"] == pytest.approx(1.0)


def test_turnover_is_the_change_of_weights_between_rebalances():
    up = _closes(100, lambda k: 0.01 + (0.005 if k % 2 else -0.005), days=140, end=MONDAY + timedelta(days=20))
    weeks = tf.weekly_periods({"2026-06": ["AUSDT"]}, {"AUSDT": up}, {}, start=MONDAY,
                              end=MONDAY + timedelta(days=7), cost_bps_per_side=8.5)
    assert [w["turnover"] for w in weeks] == [pytest.approx(1.0), pytest.approx(0.0)]  # same single long


def test_summary_annualizes_weekly_returns():
    s = tf.summarize([{"net": 0.01}, {"net": -0.005}, {"net": 0.02}, {"net": 0.0}])
    mean = (0.01 - 0.005 + 0.02) / 4
    assert s["weeks"] == 4 and s["mean_weekly"] == pytest.approx(mean)
    assert s["sharpe_annualized"] == pytest.approx(mean / s["std_weekly"] * math.sqrt(52))


def test_the_volatility_is_the_low_volatility_books_formula():
    from sigforge.application.low_vol_book import vol_28d_at

    closes = _closes(100, lambda k: 0.003 * math.sin(k) + (0.02 if k % 3 else -0.01))
    stamped = {f"{d}T00:00:00+00:00": c for d, c in closes.items()}
    assert tf.realized_vol(closes, MONDAY) == pytest.approx(vol_28d_at(stamped, MONDAY))


def test_the_evidence_script_runs_once_per_spec(tmp_path, capsys):
    import importlib.util
    import json
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location("trend_following_evidence",
                                                  root / "scripts" / "research" / "trend_following_evidence.py")
    script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(script)
    spec_path = tmp_path / "spec.json"
    spec_path.write_text(json.dumps({"strategy_id": "S2-TEST", "rule": {}, "trials": []}), encoding="utf-8")
    out = tmp_path / "data" / "research" / "incubation" / "s2-test_evidence.json"
    out.parent.mkdir(parents=True)
    out.write_text("{}", encoding="utf-8")
    assert script.main(["--spec", str(spec_path), "--data-dir", str(tmp_path / "data")]) == 2
    assert "one shot" in capsys.readouterr().err


def test_a_volatility_target_sizes_the_whole_book_and_reports_the_prediction():
    import numpy as np

    from sigforge.layer2_factor.portfolio_risk import ex_ante_annual_vol

    rng = np.random.default_rng(12)
    end = MONDAY + timedelta(days=13)
    closes = {s: _closes(100, lambda k, r=rng.normal(0.004, 0.05, 140): r[k], days=140, end=end)
              for s in ("AUSDT", "BUSDT")}
    members = {"2026-06": ["AUSDT", "BUSDT"]}
    [plain] = tf.weekly_periods(members, closes, {}, start=MONDAY, end=MONDAY, cost_bps_per_side=8.5)
    [sized] = tf.weekly_periods(members, closes, {}, start=MONDAY, end=MONDAY, cost_bps_per_side=8.5,
                                target_annual_vol=0.25, risk_multiplier=1.8, max_gross=2.0)
    vol = ex_ante_annual_vol(plain["weights"], closes, MONDAY)
    scale = min(2.0, 0.25 / (1.8 * vol))
    assert sized["gross_exposure"] == pytest.approx(scale)
    assert sized["gross"] == pytest.approx(scale * plain["gross"])
    assert sized["predicted_vol"] == pytest.approx(scale * vol)  # before the multiplier: the raw ex-ante estimate
