"""Index panels on the crypto 20 membership: 1d holding with slow signals and 1w holding
(symbol standard §8–§9, CHG-2026-11-013). Point-in-time by construction."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta

import pytest

from sigforge.layer2_factor.index_panels import (
    FACTOR_IDS,
    build_daily_panel,
    build_weekly_panel,
)

START = date(2026, 1, 1)


def _bars(n_days: int, *, close=lambda i: 100.0 * (1.001 ** i), qv=lambda i: 1e6 * (1 + i % 3)) -> dict:
    return {(START + timedelta(days=i)).isoformat(): (close(i), qv(i)) for i in range(n_days)}


def _ts(d: date) -> str:
    return datetime(d.year, d.month, d.day).isoformat() + "+00:00"


def test_factor_ids():
    assert FACTOR_IDS == ("ret_1d", "ret_7d", "ret_28d", "vol_28d", "size_qv90", "amihud_28d")


def test_factors_use_no_bar_at_or_after_ts():
    members = {"2026-04": ["A/USDT"], "2026-05": ["A/USDT"]}
    base = {"A/USDT": _bars(140)}
    day = date(2026, 4, 20)
    f1, _ = build_daily_panel(members, base, start=day.isoformat(), end=day.isoformat())
    shocked = {"A/USDT": dict(base["A/USDT"])}
    for k in range(0, 20):  # change every bar from ts onwards
        key = (day + timedelta(days=k)).isoformat()
        shocked["A/USDT"][key] = (1e9, 1e15)
    f2, _ = build_daily_panel(members, shocked, start=day.isoformat(), end=day.isoformat())
    for fid in FACTOR_IDS:
        assert f1[fid][_ts(day)] == f2[fid][_ts(day)], fid


def test_volume_factors_values():
    members = {"2026-04": ["A/USDT"]}
    bars = {"A/USDT": _bars(120, close=lambda i: 100.0, qv=lambda i: 2e6)}
    day = date(2026, 4, 25)
    factors, _ = build_daily_panel(members, bars, start=day.isoformat(), end=day.isoformat())
    assert factors["size_qv90"][_ts(day)]["A/USDT"] == pytest.approx(math.log(2e6))
    assert factors["amihud_28d"][_ts(day)]["A/USDT"] == pytest.approx(0.0)  # flat price


def test_membership_switch_at_the_month_boundary():
    members = {"2026-04": ["A/USDT"], "2026-05": ["B/USDT"]}
    bars = {"A/USDT": _bars(150), "B/USDT": _bars(150)}
    factors, forwards = build_daily_panel(members, bars, start="2026-04-29", end="2026-05-02")
    assert set(forwards[_ts(date(2026, 4, 30))]) == {"A/USDT"}
    assert set(forwards[_ts(date(2026, 5, 1))]) == {"B/USDT"}


def test_weekly_panel_on_mondays_with_a_full_week_forward():
    members = {"2026-04": ["A/USDT"], "2026-05": ["A/USDT"]}
    bars = {"A/USDT": _bars(140)}
    factors, forwards = build_weekly_panel(members, bars, start="2026-04-01", end="2026-05-15")
    stamps = sorted(forwards)
    assert stamps and all(datetime.fromisoformat(ts).weekday() == 0 for ts in stamps)
    monday = date.fromisoformat(stamps[0][:10])
    c = bars["A/USDT"]
    expected = c[(monday + timedelta(days=6)).isoformat()][0] / c[(monday - timedelta(days=1)).isoformat()][0] - 1
    assert forwards[stamps[0]]["A/USDT"] == pytest.approx(expected)
    assert set(factors) == set(FACTOR_IDS)


def test_missing_last_bar_gives_no_forward_not_zero():
    members = {"2026-04": ["A/USDT"], "2026-05": ["A/USDT"]}
    bars = {"A/USDT": _bars(140)}
    monday = date(2026, 4, 20)
    del bars["A/USDT"][(monday + timedelta(days=6)).isoformat()]
    _, forwards = build_weekly_panel(members, bars, start="2026-04-20", end="2026-04-20")
    assert "A/USDT" not in forwards.get(_ts(monday), {})
