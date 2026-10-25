"""Data-source health matrix: probes, store, summaries, local collectors, API."""

from __future__ import annotations

import asyncio
import json
from datetime import datetime, timedelta, timezone
from pathlib import Path

import httpx

from sigforge.layer1_data.source_health import (
    DB_PATH,
    STATUS_DEGRADED,
    STATUS_DOWN,
    STATUS_NOT_PROBED,
    STATUS_OK,
    STATUS_UNKNOWN,
    ProbeTarget,
    SourceHealthStore,
    default_targets,
    health_report,
    local_collectors,
    news_targets,
    probe_targets,
    summarize,
)

NOW = datetime(2026, 10, 25, 8, 0, tzinfo=timezone.utc)
JSON_T = ProbeTarget("j", "JSON API", "market", "https://j.example/ping")
RSS_T = ProbeTarget("r", "Feed", "news", "https://r.example/rss", expect="rss", user_agent="UA-rss")
KEY_T = ProbeTarget("k", "Keyed", "macro", "https://k.example/api", auth="key_required")


def _sample(source_id: str, minutes_ago: float, ok: bool, latency: float = 100.0) -> dict:
    return {
        "source_id": source_id,
        "probed_at": (NOW - timedelta(minutes=minutes_ago)).isoformat(),
        "ok": ok,
        "http_status": 200 if ok else 403,
        "latency_ms": latency,
        "error": None if ok else "http_403",
    }


def test_probe_targets_checks_payload_and_skips_keyed_sources() -> None:
    seen: list[tuple[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append((str(request.url), request.headers["User-Agent"]))
        if request.url.host == "j.example":
            return httpx.Response(200, text="{}")
        return httpx.Response(200, text="<html>not a feed</html>")

    async def run() -> list[dict]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await probe_targets([JSON_T, RSS_T, KEY_T], client=client)

    results = {r["source_id"]: r for r in asyncio.run(run())}
    assert set(results) == {"j", "r"}  # the keyed source is never requested
    assert results["j"]["ok"] is True and results["j"]["error"] is None
    assert results["r"]["ok"] is False and results["r"]["error"] == "not_a_feed"
    assert ("https://r.example/rss", "UA-rss") in seen  # the real source's User-Agent


def test_probe_records_http_errors_and_transport_failures() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "j.example":
            return httpx.Response(451, text="{}")
        raise httpx.ConnectTimeout("timeout", request=request)

    async def run() -> list[dict]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await probe_targets([JSON_T, RSS_T], client=client)

    results = {r["source_id"]: r for r in asyncio.run(run())}
    assert results["j"] == {**results["j"], "ok": False, "http_status": 451, "error": "http_451"}
    assert results["r"]["ok"] is False and results["r"]["http_status"] is None
    assert results["r"]["error"] == "ConnectTimeout"


def test_summarize_statuses() -> None:
    a = ProbeTarget("a", "A", "market", "https://a.example")
    b = ProbeTarget("b", "B", "market", "https://b.example")
    c = ProbeTarget("c", "C", "market", "https://c.example")
    d = ProbeTarget("d", "D", "market", "https://d.example")
    e = ProbeTarget("e", "E", "market", "https://e.example")
    samples = [
        *(_sample("a", m, True, latency=float(m)) for m in (90, 60, 30)),
        _sample("b", 60, True), _sample("b", 30, False),
        _sample("c", 60, False), _sample("c", 30, False),
        _sample("d", 300, True),  # newest probe older than the stale limit
    ]
    rows = {r["source_id"]: r for r in summarize([a, b, c, d, e, KEY_T], samples, now=NOW)}
    assert rows["a"]["status"] == STATUS_OK
    assert rows["a"]["availability_pct"] == 100.0 and rows["a"]["p50_ms"] == 60.0
    assert rows["b"]["status"] == STATUS_DEGRADED and rows["b"]["last_error"] == "http_403"
    assert rows["c"]["status"] == STATUS_DOWN and rows["c"]["last_ok_at"] is None
    assert rows["d"]["status"] == STATUS_UNKNOWN and rows["d"]["reason"] == "newest probe is stale"
    assert rows["e"]["status"] == STATUS_UNKNOWN and rows["e"]["samples"] == 0
    assert rows["k"]["status"] == STATUS_NOT_PROBED and rows["k"]["availability_pct"] is None


def test_store_round_trip_and_prune(tmp_path: Path) -> None:
    store = SourceHealthStore(tmp_path / DB_PATH)
    assert store.since(NOW - timedelta(days=1)) == []  # no file yet, nothing created
    assert not (tmp_path / DB_PATH).exists()
    store.append([_sample("a", 60 * 24 * 40, True), _sample("a", 30, True)])
    assert store.prune(now=NOW) == 1
    rows = store.since(NOW - timedelta(days=1))
    assert [r["source_id"] for r in rows] == ["a"] and rows[0]["ok"] == 1


def test_local_collectors(tmp_path: Path) -> None:
    (tmp_path / "market_streams").mkdir()
    (tmp_path / "market_streams" / "heartbeat.json").write_text(
        json.dumps({"utc": (NOW - timedelta(seconds=30)).isoformat(), "health": "healthy"}), encoding="utf-8"
    )
    (tmp_path / "derivatives_accumulation_status.json").write_text(
        json.dumps({"finished_utc": (NOW - timedelta(hours=20)).isoformat(), "exit_code": 0}), encoding="utf-8"
    )
    rows = {r["source_id"]: r for r in local_collectors(tmp_path, now=NOW)}
    assert rows["market_streams"]["status"] == STATUS_OK and rows["market_streams"]["age_s"] == 30
    assert rows["derivatives_accumulation"]["status"] == STATUS_UNKNOWN

    missing = {r["source_id"]: r for r in local_collectors(tmp_path / "nowhere", now=NOW)}
    assert {r["status"] for r in missing.values()} == {STATUS_UNKNOWN}


def test_default_targets_cover_feeds_and_keyed_sources() -> None:
    targets = default_targets(["https://www.coindesk.com/arc/outboundfeeds/rss/"])
    ids = {t.source_id for t in targets}
    assert "rss:coindesk.com" in ids and "binance_futures" in ids
    assert {t.source_id for t in targets if not t.probed} >= {"fred", "santiment", "coinalyze"}
    assert news_targets(["not a url"]) == []


def test_health_report_on_empty_data_dir(tmp_path: Path) -> None:
    report = health_report(tmp_path, [JSON_T, KEY_T], now=NOW)
    assert report["newest_probe_at"] is None
    assert report["counts"] == {STATUS_UNKNOWN: 1, STATUS_NOT_PROBED: 1}
    assert report["authority"] == "OBSERVATION_ONLY"


def test_api_route_reads_stored_probes(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_paper_app

    sf = build_paper_app(data_dir=tmp_path, static_data=True)
    SourceHealthStore(tmp_path / DB_PATH).append(
        [{**_sample("binance_futures", 0, True), "probed_at": datetime.now(timezone.utc).isoformat()}]
    )
    with TestClient(create_app(sf, api_key="k")) as client:
        resp = client.get("/api/data-sources/health")
    assert resp.status_code == 200
    rows = {r["source_id"]: r for r in resp.json()["sources"]}
    assert rows["binance_futures"]["status"] == STATUS_OK
    assert rows["fred"]["status"] == STATUS_NOT_PROBED


def test_farside_target_uses_the_farside_fetcher(monkeypatch) -> None:
    from sigforge.layer1_data import source_health

    calls = []

    def fake_page(url, *, timeout):
        calls.append(url)
        return 200, "<html>table</html>"

    monkeypatch.setattr(source_health, "fetch_farside_page", fake_page)
    target = next(t for t in default_targets() if t.source_id == "farside_btc")

    def handler(request: httpx.Request) -> httpx.Response:
        raise AssertionError("farside must not go through the shared httpx client")

    async def run() -> list[dict]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await probe_targets([target], client=client)

    [result] = asyncio.run(run())
    assert result["ok"] is True and calls == ["https://farside.co.uk/btc/"]
