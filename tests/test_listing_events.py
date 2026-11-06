"""Announcement event study (CHG-2026-11-035): the spot-listing announcements of Binance, the contracts they name,
and each event's market-adjusted return of a short entered after the announcement; the announcement history is
backfilled page by page (data only)."""
from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

import pytest

from sigforge.layer1_data.sources.binance_announcements import AnnouncementStore, backfill
from sigforge.layer7_evolution.research import listing_events as le


def _payload(catalog_id, articles):
    return {"data": {"catalogs": [{"catalogId": catalog_id, "catalogName": "x", "articles": articles}]}}


def test_backfill_walks_the_pages_until_an_empty_one(tmp_path):
    pages = {1: [{"id": 1, "code": "a", "title": "Binance Will List Foo (FOO)", "releaseDate": 3}],
             2: [{"id": 2, "code": "b", "title": "Binance Will List Bar (BAR)", "releaseDate": 2}], 3: []}
    asked = []

    def get(url, params):
        asked.append(params["pageNo"])
        return _payload(params["catalogId"], pages.get(params["pageNo"], []))

    store = AnnouncementStore(tmp_path / "binance.db")
    report = backfill(store, [], get=get, catalogs=[48], max_pages=10)
    assert report["new"] == 2 and asked == [1, 2, 3]


def test_spot_listings_name_their_ticker():
    assert le.listed_ticker("Binance Will List Dogwifhat (WIF) with Seed Tag Applied") == "WIF"
    assert le.listed_ticker("Binance Will List Predict (PREDICT) with Seed Tag Applied") == "PREDICT"
    assert le.listed_ticker("Binance Will List Bonk (BONK)") == "BONK"
    for title in ("Binance Futures Will Launch USDⓈ-Margined CTUSDT Perpetual Contract (2026-10-01)",
                  "Binance Will Add 4 bStocks Tokenized Securities as Collateral Asset - 2026-10-07",
                  "Binance Will List RWUSD and Introduce RWUSD Zero Trading Fee Promotion",
                  "Notice on New Trading Pairs & Trading Bots Services on Binance Spot - 2026-10-28"):
        assert le.listed_ticker(title) is None, title


def test_an_event_return_is_a_short_entered_the_day_after_net_of_the_market():
    day = date(2024, 3, 1)
    perp = {(day + timedelta(days=k)).isoformat(): 100.0 * (1 - 0.01 * k) for k in range(0, 30)}  # drifts down 1%/day
    market = {(day + timedelta(days=k)).isoformat(): 1.0 for k in range(0, 30)}  # flat market
    r = le.event_return(perp, market, announced=datetime(2024, 3, 1, 9, 0, tzinfo=timezone.utc),
                        entry_lag_days=1, hold_days=21)
    entry, exit_ = perp[(day + timedelta(days=1)).isoformat()], perp[(day + timedelta(days=22)).isoformat()]
    assert r == pytest.approx(-(exit_ / entry - 1))  # a short gains what the contract loses beyond the market
    assert le.event_return({}, market, announced=datetime(2024, 3, 1, tzinfo=timezone.utc),
                           entry_lag_days=1, hold_days=21) is None


def test_events_are_the_earliest_listing_or_launch_of_each_new_perpetual():
    ms = lambda d, h=9: int(datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc).timestamp() * 1000)  # noqa: E731
    rows = [("Binance Will List Foo (FOO)", ms(date(2024, 3, 1))),                                  # perp trades by D+1
            ("Binance Futures Will Launch USDⓈ-M FOOUSDT Perpetual Contract", ms(date(2024, 3, 2))),  # same perp, later
            ("Binance Futures Will Launch USDⓈ-M BARUSDT Perpetual Contract", ms(date(2024, 5, 1))),  # first close D+2
            ("Binance Futures Will Launch Multiple USDⓈ-M Perpetual Contracts", ms(date(2024, 5, 3))),
            ("Binance Will List Old (OLD)", ms(date(2020, 6, 1))),                                    # outside the window
            ("Binance Will List Nope (NOPE)", ms(date(2024, 7, 1)))]                                  # no perpetual
    first = {"FOOUSDT": "2024-03-01", "BARUSDT": "2024-05-03", "OLDUSDT": "2020-05-01"}
    events = le.build_events(rows, first, start=date(2021, 1, 1), end=date(2025, 9, 7))
    assert [(e["symbol"], e["kind"], e["entry_day"]) for e in events] == [
        ("FOOUSDT", "spot_listing", "2024-03-02"), ("BARUSDT", "futures_launch", "2024-05-04")]


def test_the_bootstrap_resamples_whole_months_of_events():
    assert le.cluster_bootstrap_p([0.01, 0.02, 0.03], ["2024-01", "2024-02", "2024-03"], n_boot=500, seed=0) == 0.0
    assert le.cluster_bootstrap_p([-0.01, -0.02], ["2024-01", "2024-02"], n_boot=500, seed=0) == 1.0
    assert le.cluster_bootstrap_p([0.05, 0.04], ["2024-01", "2024-01"], n_boot=500, seed=0) == 1.0  # one month: no test
    # one month of ten winners and four months of one loser each: resampled by event the mean is almost surely
    # positive, resampled by month it is negative whenever the winning month is not drawn, (4/5)^5 = 0.33
    values = [1.0] * 10 + [-1.0] * 4
    months = ["2024-01"] * 10 + ["2024-02", "2024-03", "2024-04", "2024-05"]
    assert 0.28 < le.cluster_bootstrap_p(values, months, n_boot=5000, seed=0) < 0.38


def test_a_short_receives_the_funding_settled_while_it_is_held():
    ms = lambda d, h: int(datetime(d.year, d.month, d.day, h, tzinfo=timezone.utc).timestamp() * 1000)  # noqa: E731
    settlements = [(ms(date(2024, 3, 2), 16), 0.5),   # before the entry close of 03-02: not held
                   (ms(date(2024, 3, 3), 0), 0.001),  # the first settlement after the entry close
                   (ms(date(2024, 3, 23), 16), 0.002),
                   (ms(date(2024, 3, 24), 0), 0.7)]   # after the exit close of 03-23: not held
    assert le.held_funding(settlements, entry_day=date(2024, 3, 2), hold_days=21) == pytest.approx(0.003)


def _flat_market(day, n=40):
    return {(day + timedelta(days=k)).isoformat(): 1.0 for k in range(n)}


def test_each_event_is_booked_with_its_price_funding_and_cost_or_left_unknown():
    day = date(2024, 3, 2)
    closes = {"FOOUSDT": {day.isoformat(): 100.0, (day + timedelta(days=21)).isoformat(): 80.0}}
    events = [{"symbol": "FOOUSDT", "kind": "spot_listing", "announced": "2024-03-01T09:00:00+00:00",
               "entry_day": day.isoformat()},
              {"symbol": "BARUSDT", "kind": "futures_launch", "announced": "2024-03-01T09:00:00+00:00",
               "entry_day": day.isoformat()}]
    rec = le.event_records(events, closes, _flat_market(day), {"FOOUSDT": 0.01, "BARUSDT": 0.0},
                           hold_days=21, cost_round_trip=0.0017)
    assert rec[0]["price"] == pytest.approx(0.2) and rec[0]["net"] == pytest.approx(0.2 + 0.01 - 0.0017)
    assert rec[0]["net_2x_cost"] == pytest.approx(0.2 + 0.01 - 0.0034) and rec[0]["month"] == "2024-03"
    assert rec[1]["price"] is None and rec[1]["net"] is None  # no closes: nothing estimated
    unfunded = le.event_records(events[:1], closes, _flat_market(day), {}, hold_days=21, cost_round_trip=0.0017)
    assert unfunded[0]["price"] == pytest.approx(0.2) and unfunded[0]["funding"] is None and unfunded[0]["net"] is None


def test_the_summary_measures_only_events_with_known_funding():
    recs = [{"kind": "spot_listing", "month": m, "price": p, "funding": f,
             "net": None if f is None else p + f - 0.0017, "net_2x_cost": None if f is None else p + f - 0.0034}
            for m, p, f in [("2024-01", 0.10, 0.0), ("2024-02", 0.05, 0.01), ("2024-03", -0.02, 0.0),
                            ("2024-04", 0.3, None), ("2024-05", None, None)]]
    s = le.summarize_events(recs, n_boot=500, seed=0)
    assert s["events"] == 5 and s["measured"] == 4 and s["funded"] == 3 and s["funding_coverage"] == pytest.approx(0.75)
    assert s["mean_net_2x_cost"] == pytest.approx((0.10 + 0.06 - 0.02) / 3 - 0.0034)
    assert 0.0 <= s["p_positive_2x_cost"] <= 1.0 and s["months"] == 3
