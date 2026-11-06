"""Research universe derivatives (HG-UNIVERSE-DISCOVERY-1105 item 2): which files the members need, and the
daily aggregation of the 5-minute Data Vision metrics."""
from __future__ import annotations

from datetime import date

import pytest

from sigforge.layer1_data.sources import research_derivatives as rd

MEMBERS = {"2026-09": ["AAAUSDT", "BBBUSDT"], "2026-10": ["BBBUSDT", "CCCUSDT"]}


def test_funding_months_cover_every_member_month_and_the_month_before():
    assert rd.funding_months(MEMBERS) == {
        "AAAUSDT": ["2026-08", "2026-09"],
        "BBBUSDT": ["2026-08", "2026-09", "2026-10"],
        "CCCUSDT": ["2026-09", "2026-10"],
    }


def test_metrics_days_are_member_days_inside_the_window_that_are_not_stored_yet():
    days = rd.metrics_days(MEMBERS, start=date(2026, 9, 29), end=date(2026, 10, 2),
                           have={("BBBUSDT", "2026-10-01")})
    assert days == [("AAAUSDT", "2026-09-29"), ("AAAUSDT", "2026-09-30"), ("BBBUSDT", "2026-09-29"),
                    ("BBBUSDT", "2026-09-30"), ("BBBUSDT", "2026-10-02"), ("CCCUSDT", "2026-10-01"),
                    ("CCCUSDT", "2026-10-02")]


def test_a_day_of_five_minute_metrics_becomes_one_daily_row():
    # (symbol, ts_ms, oi, oi_value, toptrader_count_ratio, toptrader_sum_ratio, count_ls_ratio, taker_ratio)
    rows = [("BBBUSDT", 1, 100.0, 1000.0, 1.2, 1.1, 0.9, 1.0),
            ("BBBUSDT", 2, 110.0, 1100.0, 1.4, 1.3, 1.1, None),
            ("BBBUSDT", 3, None, None, None, None, None, 2.0)]  # a missing OI print is never a zero
    row = rd.aggregate_metrics_day(rows, "2026-10-01")
    assert row[:2] == ("BBBUSDT", "2026-10-01") and row[-1] == 3
    assert row[2:7] == pytest.approx((1100.0, 1050.0, 1.2, 1.0, 1.5))  # top-trader position ratio is column 5


def test_an_empty_day_gives_no_row():
    assert rd.aggregate_metrics_day([], "2026-10-01") is None


def test_month_bounds_are_utc_milliseconds_half_open():
    assert rd.month_bounds_ms("2026-10") == (1790812800000, 1793491200000)
    assert rd.month_bounds_ms("2026-12")[1] == 1798761600000  # 2027-01-01


def test_rest_funding_rows_keep_the_symbol_time_and_rate():
    body = b'[{"symbol":"BBBUSDT","fundingTime":1790812800001,"fundingRate":"0.00010000","markPrice":"1.0"},' \
           b'{"symbol":"BBBUSDT","fundingTime":1790841600000,"fundingRate":"","markPrice":"1.0"}]'
    assert rd.parse_rest_funding(body, "BBBUSDT") == [("BBBUSDT", 1790812800001, 0.0001)]


def test_a_missing_file_counts_as_settled_only_after_the_publication_lag():
    today = date(2026, 11, 5)
    assert rd.is_settled("2026-11-02", today) and not rd.is_settled("2026-11-03", today)
    assert rd.is_settled("2026-09", today) and not rd.is_settled("2026-10", date(2026, 11, 2))
