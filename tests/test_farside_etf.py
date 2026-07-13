from __future__ import annotations

from pathlib import Path

from sigforge.layer1_data.sources.farside_etf import (
    build_etf_payload,
    latest_complete_total_usd,
    parse_farside_html,
)

FIXTURE = Path(__file__).parent / "fixtures" / "farside_btc_sample.html"


def test_parse_skips_dash_row_and_returns_prior_total():
    html = FIXTURE.read_text(encoding="utf-8")
    rows = parse_farside_html(html)
    # fixture: last data row is dashes / incomplete; prior complete Total = 90.4
    as_of, total_m = latest_complete_total_usd(rows)
    assert as_of == "2026-07-10"
    assert total_m == 90.4


def test_millions_to_usd():
    assert abs(90.4 * 1_000_000 - 90_400_000.0) < 1e-6


def test_build_etf_payload_multiplies_millions_to_usd():
    payload = build_etf_payload(
        asset="btc",
        as_of="2026-07-10",
        total_usd_millions=90.4,
        lead_ticker="IBIT",
    )
    assert payload["etf_flow_24h_usd"] == 90_400_000.0
    assert payload["as_of"] == "2026-07-10"
    assert payload["unit_source"] == "usd_millions"
    assert payload["source"] == "farside"
    assert payload["asset"] == "btc"
    assert payload["lead_ticker"] == "IBIT"
    assert payload["total_usd_millions"] == 90.4
    assert "synced_at" in payload
    assert payload["synced_at"].endswith("+00:00") or payload["synced_at"].endswith("Z")
