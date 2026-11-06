"""Exits inside the week for the S1 book (owner 2026-11-06: "应该增加仓位的止损或止盈"; CHG-2026-11-041): a stop or
a take-profit on one position, scaled to its own weekly volatility and triggered on the day's high or low, or a
week-to-date stop / take-profit of the whole book; the book itself still rebalances every Monday by differences."""
from __future__ import annotations

import pytest

from sigforge.layer7_evolution.research import position_exits as px

FLAT = [(100.0, 101.0, 99.0, 100.0)] * 7  # (open, high, low, close) Monday .. Sunday


def test_a_long_stop_fills_at_its_price_or_at_the_open_beyond_it():
    days = [(100.0, 101.0, 95.0, 96.0), *FLAT[1:]]
    ex = px.path_exit(1, 100.0, 0.04, days, stop_sigma=1.0, take_sigma=None, slip=0.001)
    assert (ex.day, ex.kind) == (0, "stop") and ex.price == pytest.approx(96.0 * 0.999)  # stop 96, sold 10 bps lower
    gap = [(100.0, 100.5, 99.5, 100.0), (90.0, 91.0, 89.0, 90.0), *FLAT[2:]]
    ex = px.path_exit(1, 100.0, 0.04, gap, stop_sigma=1.0, take_sigma=None, slip=0.0)
    assert (ex.day, ex.price) == (1, 90.0)  # opened through the stop: filled at the open


def test_a_short_take_profit_and_the_stop_first_when_both_are_touched_the_same_day():
    days = [(100.0, 100.5, 94.0, 95.0), *FLAT[1:]]
    ex = px.path_exit(-1, 100.0, 0.05, days, stop_sigma=None, take_sigma=1.0, slip=0.0)
    assert (ex.day, ex.kind, ex.price) == (0, "take", 95.0)
    both = [(100.0, 106.0, 94.0, 100.0), *FLAT[1:]]
    ex = px.path_exit(-1, 100.0, 0.05, both, stop_sigma=1.0, take_sigma=1.0, slip=0.0)
    assert (ex.kind, ex.price) == ("stop", 105.0)  # the order inside the day is unknown: the worse one


def test_without_a_rule_the_position_is_held_to_the_sunday_close():
    assert px.path_exit(1, 100.0, 0.04, FLAT, stop_sigma=None, take_sigma=None, slip=0.0) is None


def _week(day, targets, *, entry=100.0, days=None, sigma=0.04, funding=0.0):
    return {"day": day, "targets": targets, "entry": {s: entry for s in targets},
            "sigma_w": {s: sigma for s in targets}, "days": {s: list(days or FLAT) for s in targets},
            "funding": {s: funding for s in targets}}


def test_the_book_trades_differences_and_an_exited_position_is_bought_back_next_monday():
    down = [(100.0, 100.0, 95.0, 96.0), *[(96.0, 96.5, 95.5, 96.0)] * 6]
    weeks = [_week("2024-01-01", {"A": 50.0}, days=down), _week("2024-01-08", {"A": 50.0}, entry=96.0)]
    base = px.simulate(weeks, px.ExitRule("BASE"), equity=120.0, cost_bps=10.0, slip=0.0)
    assert base[0]["turnover"] == pytest.approx(50.0) and base[0]["gross"] == pytest.approx(-2.0)
    assert base[1]["turnover"] == pytest.approx(2.0)  # 48 USDT held, topped up to 50
    stopped = px.simulate(weeks, px.ExitRule("SL", stop_sigma=1.0), equity=120.0, cost_bps=10.0, slip=0.0)
    assert stopped[0]["gross"] == pytest.approx(-2.0) and stopped[0]["exits"] == {"stop": 1}
    assert stopped[0]["turnover"] == pytest.approx(50.0 + 48.0)  # bought, then sold at the stop
    assert stopped[1]["turnover"] == pytest.approx(50.0)  # flat over the weekend, bought back in full
    assert stopped[0]["net"] == pytest.approx(-2.0 - 98.0 * 10e-4)


def test_a_book_stop_closes_every_position_at_the_close_it_is_reached():
    drop = [(100.0, 100.0, 90.0, 92.0), *[(92.0, 93.0, 91.0, 92.0)] * 6]
    weeks = [_week("2024-01-01", {"A": 60.0, "B": 50.0}, days=drop)]
    out = px.simulate(weeks, px.ExitRule("BOOK-SL", book_stop=0.05), equity=120.0, cost_bps=0.0, slip=0.0)
    # Monday's close: -8% on 110 USDT = -8.8 USDT <= -6 USDT (5% of equity): both closed at 92
    assert out[0]["gross"] == pytest.approx(-8.8) and out[0]["exits"] == {"book_stop": 2}


def test_per_position_exits_can_apply_to_one_leg_only():
    down = [(100.0, 100.0, 95.0, 96.0), *[(96.0, 96.5, 95.5, 96.0)] * 6]
    weeks = [_week("2024-01-01", {"L": 50.0, "S": -20.0}, days=down)]
    out = px.simulate(weeks, px.ExitRule("SHORT-TP", take_sigma=1.0, legs="short"), equity=120.0, cost_bps=0.0,
                      slip=0.0)
    assert out[0]["exits"] == {"take": 1}  # the short took its profit at 96; the long's stop rule does not exist
    both = px.simulate(weeks, px.ExitRule("SL", stop_sigma=1.0, legs="short"), equity=120.0, cost_bps=0.0, slip=0.0)
    assert both[0]["exits"] == {}  # the long fell through its 1-sigma stop, but stops apply to the short leg only
    with pytest.raises(ValueError, match="legs"):
        px.ExitRule("X", stop_sigma=1.0, legs="middle")


def test_an_exit_that_comes_first_cancels_the_later_trigger_of_the_same_position():
    days = [(100.0, 100.0, 88.0, 88.0), (88.0, 88.0, 79.0, 80.0), *[(80.0, 80.0, 80.0, 80.0)] * 5]
    weeks = [_week("2024-01-01", {"A": 60.0}, days=days, sigma=0.1)]
    # the 2-sigma stop (80) is touched on Tuesday; the book stop (5% of 120 = 6 USDT) at Monday's close (-7.2)
    out = px.simulate(weeks, px.ExitRule("BOTH", stop_sigma=2.0, book_stop=0.05), equity=120.0, cost_bps=0.0, slip=0.0)
    assert out[0]["exits"] == {"book_stop": 1} and out[0]["gross"] == pytest.approx(-7.2)


def test_funding_is_paid_for_the_days_held():
    weeks = [_week("2024-01-01", {"A": 70.0}, funding=0.001)]
    out = px.simulate(weeks, px.ExitRule("BASE"), equity=120.0, cost_bps=0.0, slip=0.0)
    assert out[0]["funding"] == pytest.approx(-0.07)  # a long pays 0.1% of 70 USDT over the full week


def test_summary_reports_sharpe_drawdown_and_the_largest_giveback_from_the_peak():
    weeks = [{"day": f"2024-01-{d:02d}", "net": n} for d, n in ((1, 2.0), (8, -1.0), (15, 3.0), (22, -4.0))]
    s = px.summarize(weeks, equity=120.0)
    assert s["weeks"] == 4 and s["mean_weekly_usdt"] == pytest.approx(0.0)
    assert s["max_drawdown_usdt"] == pytest.approx(4.0) and s["peak_giveback_usdt"] == pytest.approx(4.0)
