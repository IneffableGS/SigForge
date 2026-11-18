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

    # OI-36 sync jobs: status.json with finished_utc and an errors list
    (tmp_path / "deribit").mkdir()
    (tmp_path / "deribit" / "status.json").write_text(
        json.dumps({"finished_utc": (NOW - timedelta(hours=1)).isoformat(), "errors": []}), encoding="utf-8")
    (tmp_path / "announcements").mkdir()
    (tmp_path / "announcements" / "status.json").write_text(
        json.dumps({"finished_utc": (NOW - timedelta(minutes=20)).isoformat(), "errors": ["catalog 48: x"]}),
        encoding="utf-8")
    rows = {r["source_id"]: r for r in local_collectors(tmp_path, now=NOW)}
    assert rows["deribit_dvol"]["status"] == STATUS_OK
    assert rows["binance_announcements"]["status"] == STATUS_DEGRADED
    assert rows["binance_vision"]["status"] == STATUS_UNKNOWN  # no status file yet


def test_local_collectors_single_evaluations(tmp_path: Path) -> None:
    # 07 DP-1: a lock mismatch or a failing frozen script must be visible, not just logged.
    (tmp_path / "research" / "single_evaluations").mkdir(parents=True)
    status = tmp_path / "research" / "single_evaluations" / "status.json"
    status.write_text(json.dumps({"finished_utc": (NOW - timedelta(hours=2)).isoformat(), "errors": []}),
                      encoding="utf-8")
    rows = {r["source_id"]: r for r in local_collectors(tmp_path, now=NOW)}
    assert rows["single_evaluations"]["status"] == STATUS_OK
    status.write_text(json.dumps({"finished_utc": (NOW - timedelta(hours=2)).isoformat(),
                                  "errors": ["h_xrev_evaluate.py: lock mismatch: x"]}), encoding="utf-8")
    rows = {r["source_id"]: r for r in local_collectors(tmp_path, now=NOW)}
    assert rows["single_evaluations"]["status"] == STATUS_DEGRADED


def test_local_collectors_factor_panels(tmp_path: Path) -> None:
    # A partial panel run exits 2 and still looked "ok" to the task check (2026-11-03, 4h NetworkError).
    def status(**extra) -> None:
        payload = {"run_at": (NOW - timedelta(hours=1)).isoformat(),
                   "timeframes": {"4h": {"timeframe": "4h", "ok": True}, "1h": {"timeframe": "1h", "ok": True}},
                   "deriv_4h": {"rows": 10, "timestamps": 1}, "flow_1h": {"rows": 5, "timestamps": 1},
                   "freshness": {"4h": {"stale": False}, "1h": {"stale": False}}}
        payload.update(extra)
        (tmp_path / "panels_v2").mkdir(exist_ok=True)
        (tmp_path / "panels_v2" / "status.json").write_text(json.dumps(payload), encoding="utf-8")

    def row() -> dict:
        return {r["source_id"]: r for r in local_collectors(tmp_path, now=NOW)}["factor_panels_v2"]

    status()
    assert row()["status"] == STATUS_OK and row()["detail"] == "all panels ok"
    status(timeframes={"4h": {"timeframe": "4h", "ok": False, "error": "NetworkError: x"}})
    assert row()["status"] == STATUS_DEGRADED and row()["detail"] == "failed: 4h"
    status(freshness={"4h": {"stale": True}, "1h": {"stale": False}}, flow_1h={"error": "OSError: y"})
    assert row()["status"] == STATUS_DEGRADED and row()["detail"] == "failed: flow_1h; stale: 4h"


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


def test_api_route_reads_the_workspace_probes_not_the_trading_runtime_dir(tmp_path: Path) -> None:
    """``serve-trading`` runs on ``--data-dir data/soak_demo``; the probe script writes the workspace ``data/``."""
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_paper_app

    sf = build_paper_app(data_dir=tmp_path / "runtime", static_data=True)
    workspace = tmp_path / "workspace"
    SourceHealthStore(workspace / DB_PATH).append(
        [{**_sample("binance_futures", 0, True), "probed_at": datetime.now(timezone.utc).isoformat()}]
    )
    app = create_app(sf, api_key="k")
    app.state.workspace_data_dir = workspace
    with TestClient(app) as client:
        rows = {r["source_id"]: r for r in client.get("/api/data-sources/health").json()["sources"]}
    assert rows["binance_futures"]["status"] == STATUS_OK
    assert not (tmp_path / "runtime" / DB_PATH).exists()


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


def test_redact_drops_query_strings_and_secrets() -> None:
    from sigforge.layer1_data.source_health import redact

    msg = "Client error '403' for url 'https://api.stlouisfed.org/fred/series?series_id=CPI&api_key=abc123'"
    out = redact(msg)
    assert "abc123" not in out and "series_id" not in out
    assert "https://api.stlouisfed.org/fred/series?<redacted>" in out
    assert redact("token=xyz failed") == "token=<redacted> failed"
    assert redact(None) is None


def test_hub_observer_records_real_fetches(tmp_path: Path) -> None:
    from sigforge.layer1_data.hub import MarketDataHub
    from sigforge.layer1_data.models import DataKind, DataQuery
    from sigforge.layer1_data.source_health import attach_fetch_observer

    class Ok:
        source_id = "ok_src"
        data_kind = DataKind.MACRO

        async def fetch(self, query):
            return {"status": "available"}

    class Degraded:
        source_id = "stack_src"
        data_kind = DataKind.DEFI

        async def fetch(self, query):
            return {"status": "fetch_failed", "errors": ["url 'https://x.example/a?api_key=SECRET'"]}

    class Boom:
        source_id = "boom_src"
        data_kind = DataKind.ONCHAIN

        async def fetch(self, query):
            raise RuntimeError("down")

    hub = MarketDataHub()
    for src in (Ok(), Degraded(), Boom()):
        hub.register(src)
    attach_fetch_observer(hub, tmp_path)

    async def run() -> None:
        for kind in (DataKind.MACRO, DataKind.DEFI, DataKind.ONCHAIN):
            await hub._fetch_or_empty(DataQuery(symbol="BTC/USDT", kind=kind))

    asyncio.run(run())
    rows = {r["source_id"]: r for r in SourceHealthStore(tmp_path / DB_PATH).observed_since(NOW - timedelta(days=3650))}
    assert rows["ok_src"]["ok"] == 1 and rows["ok_src"]["latency_ms"] is not None
    assert rows["stack_src"]["ok"] == 0 and "SECRET" not in rows["stack_src"]["error"]
    assert rows["boom_src"]["ok"] == 0 and rows["boom_src"]["error"] == "RuntimeError: down"

    report = health_report(tmp_path, [KEY_T])
    observed = {r["source_id"]: r for r in report["observed"]}
    assert observed["ok_src"]["status"] == STATUS_OK
    assert observed["boom_src"]["status"] == STATUS_DOWN


def test_hub_without_observer_writes_nothing(tmp_path: Path) -> None:
    from sigforge.application.factory import build_paper_app

    build_paper_app(data_dir=tmp_path, static_data=True)
    assert not (tmp_path / DB_PATH).exists()


def test_report_includes_stream_gap_summary(tmp_path: Path) -> None:
    (tmp_path / "market_streams").mkdir()
    (tmp_path / "market_streams" / "gap_report.json").write_text(json.dumps({
        "generated_at": "2026-10-25T08:00:00+00:00",
        "symbols": [
            {"symbol": "BTCUSDT", "gaps": 3, "trade_gaps_filled": 3, "missing_minutes": 10.0,
             "coverage_pct": 99.0, "longest_gap_minutes": 6.0},
            {"symbol": "ETHUSDT", "gaps": 1, "trade_gaps_filled": 0, "missing_minutes": 2.5,
             "coverage_pct": 99.8, "longest_gap_minutes": 2.5},
        ],
    }), encoding="utf-8")
    gaps = health_report(tmp_path, [JSON_T], now=NOW)["stream_gaps"]
    assert gaps["gaps"] == 4 and gaps["trade_gaps_filled"] == 3 and gaps["missing_minutes"] == 12.5
    assert gaps["min_coverage_pct"] == 99.0 and gaps["quotes_recoverable"] is False
    assert health_report(tmp_path / "none", [JSON_T], now=NOW)["stream_gaps"] is None
    rows = {r["source_id"]: r for r in health_report(tmp_path, default_targets(), now=NOW)["sources"]}
    assert rows["fred"]["observed_via"] == "enhanced_macro"


def test_status_transitions_only_for_failures_and_recoveries() -> None:
    from sigforge.layer1_data.source_health import status_transitions

    def report(**statuses):
        return {"generated_at": NOW.isoformat(),
                "sources": [{"source_id": k, "name": k, "category": "market", "status": v} for k, v in statuses.items()]}

    prev = report(a="OK", b="DOWN", c="OK", d="UNKNOWN", e="DEGRADED")
    cur = report(a="DOWN", b="OK", c="UNKNOWN", d="OK", e="DOWN", f="DOWN")
    moves = {t["source_id"]: (t["from"], t["to"]) for t in status_transitions(prev, cur)}
    assert moves == {"a": ("OK", "DOWN"), "b": ("DOWN", "OK"), "e": ("DEGRADED", "DOWN")}
    assert status_transitions(None, cur) == []


def test_status_transitions_alert_on_the_factor_panels_only_among_local_rows() -> None:
    # HG-EVOLVE-1103 D3: the panels back preregistered units; other local collectors stay UI-only.
    from sigforge.layer1_data.source_health import status_transitions

    def report(panels: str, streams: str, detail: str):
        return {"generated_at": NOW.isoformat(), "sources": [], "local": [
            {"source_id": "factor_panels_v2", "name": "Universe v2 factor panels", "category": "local",
             "status": panels, "detail": detail},
            {"source_id": "market_streams", "name": "Binance stream collector", "category": "local",
             "status": streams, "detail": streams.lower()}]}

    down = status_transitions(report("OK", "OK", "all panels ok"), report("DEGRADED", "DEGRADED", "failed: 4h"))
    assert [(t["source_id"], t["from"], t["to"], t["last_error"]) for t in down] == [
        ("factor_panels_v2", "OK", "DEGRADED", "failed: 4h")]
    up = status_transitions(report("DEGRADED", "OK", "failed: 4h"), report("OK", "OK", "all panels ok"))
    assert [(t["source_id"], t["to"]) for t in up] == [("factor_panels_v2", "OK")]


def test_health_event_goes_through_the_notification_contract() -> None:
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "probe_source_health", Path(__file__).resolve().parents[1] / "scripts" / "ops" / "probe_source_health.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    event = module.build_health_event({"source_id": "farside_btc", "name": "Farside", "category": "flows",
                                       "from": "OK", "to": "DOWN", "at": NOW.isoformat()})
    assert event.event_type == "data.source_health" and event.state == "down"
    assert event.source == "scheduled" and event.severity_hint is None  # the policy decides priority

    from sigforge.notifications.policy import NotificationPolicy

    # HG-NOTIFY-DIGEST-1104: recorded as P3 and summarized in the daily report, never mailed one by one.
    assert NotificationPolicy().evaluate(event, previous_state=None).human_priority == "P3"
    with_evidence = module.build_health_event(
        {"source_id": "farside_btc", "name": "Farside", "category": "flows", "from": "OK", "to": "DOWN",
         "at": NOW.isoformat()}, evidence_ref="source_health:latest.json@x")
    decision = NotificationPolicy().evaluate(with_evidence, previous_state=None)
    assert decision.human_priority == "P3" and not decision.deliver


def test_transitions_are_recorded_but_not_emailed(tmp_path: Path, monkeypatch) -> None:
    import importlib.util

    from sigforge.notifications.adapters import email as email_mod

    sent = []

    class FakeServer:
        def send_message(self, msg):
            sent.append(msg)
            return {}

        def quit(self):
            pass

    monkeypatch.setattr(email_mod, "_connect", lambda settings: FakeServer())
    monkeypatch.setenv("SIGFORGE_NOTIFY_MAX_ATTEMPTS", "1")
    (tmp_path / "notifications").mkdir()
    (tmp_path / "notifications" / "config.json").write_text(json.dumps({"smtp": {
        "enabled": True, "host": "smtp.qq.com", "port": 465, "secure": True, "auth_user": "me@qq.com",
        "auth_pass": "code", "sender_address": "other@example.org", "recipient_emails": ["me@qq.com"]}}),
        encoding="utf-8")
    spec = importlib.util.spec_from_file_location(
        "probe_source_health", Path(__file__).resolve().parents[1] / "scripts" / "ops" / "probe_source_health.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    outcomes = module._dispatch(tmp_path, [{"source_id": "farside_btc", "name": "Farside", "category": "flows",
                                           "from": "OK", "to": "DOWN", "at": NOW.isoformat()}])
    assert outcomes[0]["delivered"] is False and outcomes[0]["human_priority"] == "P3"
    assert sent == []  # the daily report carries it (HG-NOTIFY-DIGEST-1104)


def test_digest_reaches_the_snapshot_and_the_report_line(tmp_path: Path) -> None:
    from sigforge.layer1_data.hub import MarketDataHub
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer1_data.source_health import attach_fetch_observer, health_digest
    from sigforge.layer1_data.sources.ohlcv import StaticOHLCVSource
    from sigforge.layer4_decision.reports.builder import _format_source_health_line

    (tmp_path / "source_health").mkdir()
    (tmp_path / "source_health" / "latest.json").write_text(json.dumps({
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "counts": {"OK": 1, "DOWN": 1},
        "sources": [{"source_id": "farside_btc", "name": "Farside", "status": "DOWN", "last_error": "http_403"},
                    {"source_id": "binance_futures", "name": "Binance", "status": "OK"}],
        "local": [],
    }), encoding="utf-8")
    digest = health_digest(tmp_path)
    assert digest["stale"] is False and [f["source_id"] for f in digest["failing"]] == ["farside_btc"]
    assert health_digest(tmp_path / "none") is None

    bars = [{"timestamp": 1_700_000_000_000 + i * 3_600_000, "open": 1, "high": 1, "low": 1,
             "close": 1, "volume": 1} for i in range(5)]
    hub = MarketDataHub()
    hub.register(StaticOHLCVSource(bars))
    attach_fetch_observer(hub, tmp_path)
    snap = asyncio.run(hub.get_snapshot(SnapshotQuery(symbol="BTC/USDT", timeframe="1h"), publish=False))
    assert snap.metadata["source_health"]["failing"][0]["name"] == "Farside"

    line = _format_source_health_line({**snap.metadata, "sources": {"news": {"error": "timeout"}}})
    assert line == "本次取数失败/降级: news · 外部源探测: Farside(DOWN)"
    assert _format_source_health_line({}) is None


def test_keyed_probes_place_the_key_and_never_store_it() -> None:
    from sigforge.layer1_data.source_health import ProbeTarget

    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.host == "q.example":
            return httpx.Response(200, text='{"status": "0", "message": "NOTOK"}')
        return httpx.Response(200, text="{}")

    secret = "S3CRET-KEY-123"
    query = ProbeTarget("q", "Q", "onchain", "https://q.example/api", auth="key_required", key_field="q_key",
                        key_in="query:apikey", params=(("module", "x"),), ok_field=("status", "1"))
    bearer = ProbeTarget("b", "B", "onchain", "https://b.example/v1", auth="key_required", key_field="b_key",
                         key_in="bearer")
    header = ProbeTarget("h", "H", "flows", "https://h.example/v1", auth="key_required", key_field="h_key",
                         key_in="header:api_key")
    missing = ProbeTarget("m", "M", "news", "https://m.example/v1", auth="key_required", key_field="m_key",
                          key_in="query:t")

    async def run() -> list[dict]:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await probe_targets([query, bearer, header, missing], client=client,
                                       keys={"q_key": secret, "b_key": secret, "h_key": secret, "m_key": ""})

    results = {r["source_id"]: r for r in asyncio.run(run())}
    assert set(results) == {"q", "b", "h"}  # no key -> not probed
    by_host = {r.url.host: r for r in seen}
    assert by_host["q.example"].url.params["apikey"] == secret and by_host["q.example"].url.params["module"] == "x"
    assert by_host["b.example"].headers["Authorization"] == f"Bearer {secret}"
    assert by_host["h.example"].headers["api_key"] == secret
    assert results["q"]["ok"] is False and results["q"]["error"] == "status_not_1"  # 200 but NOTOK
    assert results["b"]["ok"] and results["h"]["ok"]
    assert secret not in json.dumps(list(results.values()))

    rows = {r["source_id"]: r for r in summarize([missing, query], list(results.values()), now=datetime.now(timezone.utc))}
    assert rows["m"]["status"] == STATUS_NOT_PROBED and "not configured" in rows["m"]["reason"]
    assert rows["q"]["status"] == STATUS_DOWN


def test_keyed_targets_follow_the_configured_providers():
    from types import SimpleNamespace

    from sigforge.layer1_data.source_health import configured_targets, default_targets

    def settings(onchain, santiment=True):
        return SimpleNamespace(
            data_providers=SimpleNamespace(
                fred_enabled=True, santiment=SimpleNamespace(enabled=santiment),
                liquidation_feed=SimpleNamespace(enabled=True, coinalyze_enabled=True),
                onchain=SimpleNamespace(providers=onchain)),
            social=SimpleNamespace(cryptopanic_enabled=True))

    all_ids = {t.source_id for t in default_targets()}
    kept = {t.source_id for t in configured_targets(default_targets(), settings(["derived", "etherscan"]))}
    assert "cryptoquant" in all_ids and "cryptoquant" not in kept
    assert {"etherscan", "fred", "coinalyze", "santiment", "binance_futures"} <= kept
    assert "santiment" not in {t.source_id for t in configured_targets(default_targets(), settings([], santiment=False))}


def test_local_collectors_crypto_index(tmp_path: Path) -> None:
    # CHG-2026-11-013: every collector depends on the index contract of the current month,
    # so a stalled or failing daily build has to show up (and alert) before a month rollover.
    from sigforge.layer1_data.source_health import ALERTING_LOCAL

    (tmp_path / "research" / "crypto_index").mkdir(parents=True)
    status = tmp_path / "research" / "crypto_index" / "status.json"
    status.write_text(json.dumps({"finished_utc": (NOW - timedelta(hours=3)).isoformat(), "errors": []}),
                      encoding="utf-8")
    rows = {r["source_id"]: r for r in local_collectors(tmp_path, now=NOW)}
    assert rows["crypto_index"]["status"] == STATUS_OK
    status.write_text(json.dumps({"finished_utc": (NOW - timedelta(hours=30)).isoformat(), "errors": []}),
                      encoding="utf-8")
    assert {r["source_id"]: r for r in local_collectors(tmp_path, now=NOW)}["crypto_index"]["reason"] == \
        "status file is stale"
    assert "crypto_index" in ALERTING_LOCAL


def test_probe_one_retries_transient_transport_error_only() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            raise httpx.ConnectError("transient proxy EOF", request=request)
        return httpx.Response(200, json={"ok": True})

    async def run() -> dict:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await probe_targets([JSON_T], client=client, retries=2)

    out = asyncio.run(run())
    assert calls == 3
    assert out[0]["ok"] is True


def test_api_route_respects_configured_targets(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from sigforge.api.app import create_app
    from sigforge.application.factory import build_paper_app

    sf = build_paper_app(data_dir=tmp_path, static_data=True)
    sf.settings.social.cryptopanic_enabled = False
    with TestClient(create_app(sf, api_key="k")) as client:
        ids = {r["source_id"] for r in client.get("/api/data-sources/health").json()["sources"]}
    assert "cryptoquant" not in ids
    assert "cryptopanic" not in ids
