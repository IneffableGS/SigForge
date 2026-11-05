"""Derivative factors of the research universe panels (HG-UNIVERSE-DISCOVERY-1105 item 3): point in time, from
the data before the scored day only, never zero-filled."""
from __future__ import annotations

import math
from datetime import date, datetime, timedelta, timezone

import pytest

from sigforge.layer2_factor import research_panels as rp

DAY = date(2026, 10, 12)  # a Monday
TS = datetime(2026, 10, 12, tzinfo=timezone.utc).isoformat()


def _ms(d: date, hour: int = 0) -> int:
    return int(datetime(d.year, d.month, d.day, hour, tzinfo=timezone.utc).timestamp() * 1000)


def _week_before(day: date = DAY) -> list[date]:
    return [day - timedelta(days=i) for i in range(7, 0, -1)]


def _metrics(oi=lambda i: 100.0 * (i + 1), ratio=2.0, skip=()):
    """D-8 .. D-1 daily metrics; ``skip`` holds offsets (days before DAY) left out."""
    out = {}
    for i in range(8, 0, -1):
        if i in skip:
            continue
        d = (DAY - timedelta(days=i)).isoformat()
        out[d] = (oi(8 - i), ratio, ratio * 2, ratio / 2)  # (oi_close, toptrader, long_short, taker)
    return out


def test_funding_7d_sums_the_settlements_of_the_seven_days_before():
    settlements = [(_ms(d, h), 0.0001) for d in _week_before() for h in (0, 8, 16)]
    settlements += [(_ms(DAY), 0.5), (_ms(DAY - timedelta(days=8), 16), 0.5)]  # at ts and before the window
    panel = rp.derivative_factors({"2026-10": ["AUSDT"]}, {"AUSDT": sorted(settlements)}, {}, days=[DAY])
    assert panel["funding_7d"][TS]["AUSDT"] == pytest.approx(21 * 0.0001)


def test_funding_7d_needs_a_settlement_on_every_day():
    settlements = [(_ms(d, 8), 0.0001) for d in _week_before()[1:]]  # D-7 has none
    panel = rp.derivative_factors({"2026-10": ["AUSDT"]}, {"AUSDT": settlements}, {}, days=[DAY])
    assert "AUSDT" not in panel["funding_7d"].get(TS, {})


def test_open_interest_change_and_positioning_ratios_use_the_days_before():
    panel = rp.derivative_factors({"2026-10": ["AUSDT"]}, {}, {"AUSDT": _metrics()}, days=[DAY])
    assert panel["oi_chg_7d"][TS]["AUSDT"] == pytest.approx(math.log(800.0 / 100.0))  # D-1 over D-8
    assert panel["toptrader_ls_7d"][TS]["AUSDT"] == pytest.approx(math.log(2.0))
    assert panel["long_short_7d"][TS]["AUSDT"] == pytest.approx(math.log(4.0))
    assert panel["taker_ratio_7d"][TS]["AUSDT"] == pytest.approx(math.log(1.0))


def test_a_missing_open_interest_endpoint_gives_no_change_and_ratios_need_six_days():
    panel = rp.derivative_factors({"2026-10": ["AUSDT"]}, {}, {"AUSDT": _metrics(skip=(8, 3, 2))}, days=[DAY])
    assert "AUSDT" not in panel["oi_chg_7d"].get(TS, {})
    assert "AUSDT" not in panel["taker_ratio_7d"].get(TS, {})  # 5 of 7 days


def test_only_members_of_the_month_are_scored():
    panel = rp.derivative_factors({"2026-10": ["BUSDT"]}, {}, {"AUSDT": _metrics()}, days=[DAY])
    assert all(not by_ts for by_ts in panel.values())


def test_derivative_factors_join_the_panel_only_where_a_forward_return_exists():
    factors = {"ret_28d": {TS: {"AUSDT": 0.1}}}
    extra = {"funding_7d": {TS: {"AUSDT": 0.001, "BUSDT": 0.002}, "2026-10-19T00:00:00+00:00": {"AUSDT": 0.003}}}
    merged = rp.merge_panels(factors, extra, {TS: {"AUSDT": 0.01}})
    assert merged == {"ret_28d": {TS: {"AUSDT": 0.1}}, "funding_7d": {TS: {"AUSDT": 0.001}}}
