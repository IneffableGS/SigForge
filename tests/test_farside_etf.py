from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer1_data.sources.farside_etf import (
    build_etf_payload,
    latest_complete_total_usd,
    parse_farside_html,
    sync_farside_asset,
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


def test_sync_asset_writes_json(tmp_path, monkeypatch):
    html = FIXTURE.read_text(encoding="utf-8")
    monkeypatch.setattr(
        "sigforge.layer1_data.sources.farside_etf.fetch_farside_html",
        lambda asset: html,
    )
    sync_farside_asset("btc", out_dir=tmp_path)
    path = tmp_path / "btc.json"
    assert path.is_file()
    data = json.loads(path.read_text(encoding="utf-8"))
    assert data["etf_flow_24h_usd"] == 90_400_000.0
    assert data["asset"] == "btc"


def test_sync_failure_keeps_last_good(tmp_path, monkeypatch):
    good = {"etf_flow_24h_usd": 1.0, "as_of": "2026-01-01", "asset": "btc", "source": "farside"}
    (tmp_path / "btc.json").write_text(json.dumps(good), encoding="utf-8")

    def boom(asset):
        raise RuntimeError("network")

    monkeypatch.setattr("sigforge.layer1_data.sources.farside_etf.fetch_farside_html", boom)
    with pytest.raises(RuntimeError):
        sync_farside_asset("btc", out_dir=tmp_path)
    assert json.loads((tmp_path / "btc.json").read_text())["etf_flow_24h_usd"] == 1.0


class _Resp:
    def __init__(self, status_code: int, text: str) -> None:
        self.status_code = status_code
        self.text = text


def test_fetch_uses_browser_impersonation(monkeypatch):
    # OI-30: farside.co.uk answers httpx with 403; the page is fetched through
    # curl_cffi with a browser TLS fingerprint.
    from curl_cffi import requests as curl_requests

    from sigforge.layer1_data.sources import farside_etf

    seen = {}

    def fake_get(url, **kwargs):
        seen.update(url=url, **kwargs)
        return _Resp(200, "<html>ok</html>")

    monkeypatch.setattr(curl_requests, "get", fake_get)
    assert farside_etf.fetch_farside_html("hype") == "<html>ok</html>"
    assert seen["url"] == "https://farside.co.uk/hyp/"
    assert seen["impersonate"] == "chrome"


def test_fetch_raises_on_http_error(monkeypatch):
    from curl_cffi import requests as curl_requests

    from sigforge.layer1_data.sources import farside_etf

    monkeypatch.setattr(curl_requests, "get", lambda url, **kw: _Resp(403, "blocked"))
    with pytest.raises(farside_etf.FarsideUnavailable, match="HTTP 403"):
        farside_etf.fetch_farside_html("btc")
