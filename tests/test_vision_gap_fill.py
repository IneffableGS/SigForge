"""Days and months Data Vision never published are filled once from the public REST market data
(HG-UNIVERSE-DISCOVERY-1105 item 2, CHG-2026-11-023). 2026-10-28 is absent from every um 1d monthly and daily
file while ``GET /fapi/v1/klines`` serves it; without the fill every 28-day factor drops for 28 days."""
from __future__ import annotations

import json
from datetime import date, datetime, timezone

from sigforge.layer1_data.sources import research_derivatives as rd
from sigforge.layer1_data.sources import vision_download as vd

TODAY = date(2026, 11, 5)


def _ms(day: str) -> int:
    return int(datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp() * 1000)


def test_rest_gap_days_are_the_settled_missing_days_inside_a_symbols_range_not_tried_yet():
    have = {"AUSDT": {"2026-10-26", "2026-10-27", "2026-10-29", "2026-11-02"},
            "BUSDT": {"2026-10-27", "2026-10-29"}, "CUSDT": {"2026-10-27"}}
    tried = {("BUSDT", "2026-10-28")}
    gaps = vd.rest_gap_days(have, tried, today=TODAY)
    # B's gap was already asked for; C has a single day; 2026-11-01 is past the publication lag on 11-05
    assert gaps == {"AUSDT": ["2026-10-28", "2026-10-30", "2026-10-31", "2026-11-01"]}


def test_a_recent_gap_waits_for_the_publication_lag():
    have = {"AUSDT": {"2026-11-02", "2026-11-04"}}
    assert vd.rest_gap_days(have, set(), today=TODAY) == {}  # 11-03 is settled only from 11-06


def test_rest_klines_fill_only_the_missing_days_in_the_data_vision_row_shape():
    body = json.dumps([
        [_ms("2026-10-27"), "80116.00", "81270.60", "79468.30", "80868.50", "102554.645", 0, "8235955438.21820"],
        [_ms("2026-10-28"), "80868.40", "81800.00", "80355.40", "81308.80", "116154.308", 0, "9412443687.93340"],
    ]).encode()
    assert vd.parse_rest_klines_1d(body, "BTCUSDT", {"2026-10-28"}) == [
        ("BTCUSDT", "2026-10-28", 81308.8, 9412443687.9334)]


def test_funding_months_without_a_monthly_file_are_fetched_from_rest_once():
    need = {"AUSDT": ["2026-07", "2026-08", "2026-10", "2026-11"], "BUSDT": ["2026-08"]}
    missing_monthly = {("AUSDT", "2026-07"), ("BUSDT", "2026-08")}
    tried_rest = {("BUSDT", "2026-08")}  # fetched from REST on an earlier run
    stored = {("AUSDT", "2026-08"), ("AUSDT", "2026-10")}
    assert rd.rest_funding_months(need, stored=stored, missing_monthly=missing_monthly, tried_rest=tried_rest,
                                  last_full_month="2026-10") == [("AUSDT", "2026-07"), ("AUSDT", "2026-11")]
