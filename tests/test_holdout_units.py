"""Historical holdout units, first batch (two-stage evaluation, CHG-2026-11-015): the discovery
factors (``vision_derivative_factors``) on the holdout perpetual index, built point-in-time and
judged on the factor long-short portfolio net of the turnover actually traded."""
from __future__ import annotations

import math
import sqlite3
from dataclasses import replace
from datetime import date, datetime, timedelta, timezone

import pytest

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer1_data.sources.binance_vision import VisionStore
from sigforge.layer7_evolution.research.factor_screen import long_short_periods
from sigforge.layer7_evolution.research.holdout_units import (
    HOLDOUT_UNITS,
    HoldoutUnit,
    build_holdout_periods,
    data_windows,
    holdout_coverage,
    holdout_universe,
    unused_check,
)

MEMBERS = ("AAAUSDT", "BBBUSDT", "CCCUSDT", "DDDUSDT", "EEEUSDT", "FFFUSDT")
OUTSIDER = "GGGUSDT"
RATIO = {s: 0.8 + 0.1 * k for k, s in enumerate(MEMBERS)} | {OUTSIDER: 5.0}
DAILY = {s: 0.01 * (k - 2.5) for k, s in enumerate(MEMBERS)} | {OUTSIDER: -0.2}
FIRST, LAST = date(2022, 1, 1), date(2022, 3, 1)
INDEX = {"2022-01": MEMBERS, "2022-02": MEMBERS, "2022-03": MEMBERS}
# a derivative-metrics unit, to drive the synthetic metrics (not part of batch 1)
TAKER = HoldoutUnit(
    unit_id="TEST-TAKER-1D", factor_id="vis_taker_ratio", window_hours=24, direction="long", rebalance_every=1,
    quantile=0.3, families=("derivative_metrics", "orderflow"),
    segments=((date(2021, 12, 2), date(2023, 5, 31)), (date(2023, 8, 3), date(2025, 9, 30))),
    signal_lookback_days=1, excluded_symbols=(), rationale="test")


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


@pytest.fixture()
def dbs(tmp_path):
    vision, funding, bars = tmp_path / "vision.db", tmp_path / "funding.db", tmp_path / "bars.db"
    VisionStore(vision)
    rows = []
    for s in RATIO:
        for slot in range(_ms(FIRST - timedelta(days=2)), _ms(LAST), 300_000):
            leak = slot % 86_400_000 == 86_400_000 - 300_000  # 23:55, inside every decision's 10-minute lag
            taker = (1e6 if s == "AAAUSDT" else 1e-6) if leak else RATIO[s]
            rows.append((s, slot, 100.0, 1e6, 1.0, 1.0, 1.0, taker))
    with sqlite3.connect(vision) as conn:
        conn.executemany("INSERT INTO metrics_5m VALUES (?,?,?,?,?,?,?,?)", rows)
    with sqlite3.connect(funding) as conn:
        conn.execute("CREATE TABLE funding_rates (symbol TEXT, funding_time INTEGER, payload TEXT)")
    with sqlite3.connect(bars) as conn:
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL)")
        for s in RATIO:
            for i in range((LAST - FIRST).days):
                conn.execute("INSERT INTO daily_bars VALUES (?,?,?,?)",
                             (s, (FIRST + timedelta(days=i)).isoformat(), 100.0 * (1 + DAILY[s]) ** i, 1e6))
    return dict(vision_db=vision, funding_db=funding, bars_db=bars)


def _expected(unit, members):
    days = [FIRST + timedelta(days=i) for i in range((LAST - FIRST).days)]
    days = [d for d in days if any(a <= d <= b for a, b in unit.segments) and d - timedelta(days=1) >= FIRST]
    ts = [datetime(d.year, d.month, d.day, tzinfo=timezone.utc).isoformat() for d in days]
    factors = {t: {s: math.log(RATIO[s]) for s in members} for t in ts}
    forwards = {t: {s: DAILY[s] for s in members} for t in ts}
    rows, _ = long_short_periods(factors, forwards, direction=unit.direction, quantile=unit.quantile,
                                 rebalance_every=unit.rebalance_every)
    return rows


def _unit(**over):
    return replace(TAKER, segments=((date(2022, 1, 5), date(2022, 2, 20)),), **over)


def test_periods_equal_the_discovery_portfolio_on_point_in_time_values(dbs):
    unit = _unit()
    periods, degenerate = build_holdout_periods(unit, index_months=INDEX, **dbs)
    expected = _expected(unit, MEMBERS)
    assert degenerate == 0 and len(periods) == len(expected) == 47
    for p, (ts, gross, turnover) in zip(periods, expected):
        assert p.timestamp == int(datetime.fromisoformat(ts).timestamp())
        assert p.gross_bps == pytest.approx(gross, rel=1e-9)
        assert p.net_bps == pytest.approx(gross - 2 * PRODUCTION_CONSERVATIVE_TCA_BPS * turnover, rel=1e-9)
    assert all(p.gross_bps > 0 for p in periods)  # the outsider and the 23:55 rows were never read


def test_excluded_symbols_leave_the_universe(dbs):
    unit = _unit(excluded_symbols=("FFFUSDT",))
    assert holdout_universe(unit, INDEX, date(2022, 2, 1)) == MEMBERS[:-1]
    periods, _ = build_holdout_periods(unit, index_months=INDEX, **dbs)
    assert [p.gross_bps for p in periods] == pytest.approx([g for _, g, _ in _expected(unit, MEMBERS[:-1])])


def test_weekly_rebalance_charges_cost_only_on_rebalance_days(dbs):
    periods, _ = build_holdout_periods(_unit(rebalance_every=7), index_months=INDEX, **dbs)
    charged = [i for i, p in enumerate(periods) if p.net_bps != p.gross_bps]
    assert charged == [0]  # ranks never change, so later rebalances trade nothing


def test_first_batch_windows_were_unused_until_the_batch_itself_ran():
    # after the 2026-11-04 holdout stage the uses of HO-FUNDING-7D's window are its own record and, from
    # 2026-11-05, the S5 machine-learning factor that read the funding of every research-universe member
    funding = next(u for u in HOLDOUT_UNITS if u.unit_id == "HO-FUNDING-7D")
    assert [h["id"] for h in unused_check(funding, ["ADAUSDT", "XRPUSDT"])] == [
        "HOLDOUT-B1-HO-FUNDING-7D", "S5-ML-GBM-1W-FUNDING"]
    # the derivative-metrics window was then used by batch 2 (HO-TAKER-4H) and nothing else
    assert {h["id"] for h in unused_check(TAKER, ["ADAUSDT", "XRPUSDT"])} == {
        "HOLDOUT-B2-HO-TAKER-4H", "HOLDOUT-B2-HO-TAKER-4H-ORDERFLOW"}


def test_used_windows_or_symbols_are_refused():
    funding = next(u for u in HOLDOUT_UNITS if u.unit_id == "HO-FUNDING-7D")
    assert unused_check(funding, ["BTCUSDT", "XYZUSDT"]) == []  # BTC is excluded; XYZ was never used
    assert {h["id"] for h in unused_check(replace(funding, excluded_symbols=()), ["BTCUSDT"])} >= {"BASIS-CARRY"}
    oflow = replace(TAKER, segments=((date(2023, 5, 1), date(2023, 6, 15)),))
    assert "H-OFLOW-CHD" in {h["id"] for h in unused_check(oflow, ["ADAUSDT"])}
    # the signal reads the day before each decision: a segment starting the day after a used range conflicts
    edge = replace(TAKER, segments=((date(2023, 8, 2), date(2023, 9, 1)),))
    assert data_windows(edge)[0][0] < date(2023, 8, 2)
    assert "H-OFLOW-CHD" in {h["id"] for h in unused_check(edge, ["ADAUSDT"])}


def test_download_plan_covers_exactly_what_the_units_read():
    from sigforge.layer7_evolution.research.holdout_units import required_funding_months, required_metrics_days

    index = {"2022-01": ("AAAUSDT", "BBBUSDT"), "2022-02": ("BBBUSDT", "CCCUSDT")}
    taker = replace(TAKER, segments=((date(2022, 1, 31), date(2022, 2, 1)),))
    assert required_metrics_days(taker, index) == {("AAAUSDT", date(2022, 1, 30)), ("BBBUSDT", date(2022, 1, 30)),
                                                   ("BBBUSDT", date(2022, 1, 31)), ("CCCUSDT", date(2022, 1, 31))}
    assert required_funding_months(taker, index) == set()  # the taker signal reads no funding
    funding = replace(next(u for u in HOLDOUT_UNITS if u.unit_id == "HO-FUNDING-7D"),
                      segments=((date(2022, 2, 1), date(2022, 2, 3)),), excluded_symbols=("CCCUSDT",))
    assert required_funding_months(funding, index) == {("BBBUSDT", "2022-01"), ("BBBUSDT", "2022-02")}
    assert required_metrics_days(funding, index) == set()


def test_coverage_counts_scorable_days_without_computing_returns(dbs):
    assert holdout_coverage(_unit(), index_months=INDEX, **dbs) == {"decision_days": 47, "scorable_days": 47}
    longer = replace(TAKER, segments=((date(2022, 2, 20), date(2022, 3, 9)),))  # bars end 2022-02-28
    assert holdout_coverage(longer, index_months=INDEX, **dbs) == {"decision_days": 18, "scorable_days": 9}
