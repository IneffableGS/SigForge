"""/api/jobs routes: persisted universe-scan jobs with offset progress reads.

Offline: fake handlers or a stubbed scan, tmp data dirs, an injected clock.
"""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api import bridge_pipeline
from sigforge.api.auth import install_api_auth
from sigforge.api.bridge_jobs import get_job_service, universe_scan_handler
from sigforge.api.bridge_jobs import router as jobs_router
from sigforge.api.bridge_pipeline import ScanInProgress, run_universe_scan
from sigforge.api.bridge_pipeline import router as pipeline_router
from sigforge.application.jobs import (
    INTERRUPTED_BY_RESTART,
    JOB_DB_NAME,
    JobService,
    JobStore,
)

API_KEY = "test-key"
T0 = datetime(2026, 10, 21, 12, 0, tzinfo=timezone.utc)
SCAN_PATH = "/api/jobs/universe-scan"


def _app(data_dir, *, service: JobService | None = None) -> FastAPI:
    app = FastAPI()
    app.include_router(jobs_router)
    install_api_auth(app, api_key=API_KEY)
    app.state.sf = SimpleNamespace(data_dir=data_dir) if data_dir is not None else SimpleNamespace()
    if service is not None:
        app.dependency_overrides[get_job_service] = lambda: service
    return app


def _service(tmp_path, handler) -> tuple[JobService, JobStore]:
    store = JobStore(tmp_path / JOB_DB_NAME)
    return JobService(store, {"universe-scan": handler}, lambda: T0), store


def _wait_finished(client: TestClient, job_id: str, offset: int = 0) -> dict:
    for _ in range(200):
        body = client.get(f"/api/jobs/{job_id}", params={"offset": offset}).json()
        if body["job"]["status"] in ("completed", "failed"):
            return body
        time.sleep(0.01)
    raise AssertionError(f"job {job_id} did not finish: {body}")


def _authed(app: FastAPI) -> TestClient:
    return TestClient(app, headers={"X-API-Key": API_KEY})


# ---------------------------------------------------------------------- auth


@pytest.mark.parametrize(
    "method,path",
    [
        ("post", SCAN_PATH),
        ("get", "/api/jobs/abc"),
        ("get", "/api/jobs"),
        ("get", "/api/jobs/"),
    ],
)
def test_every_jobs_route_requires_the_key(tmp_path, method, path):
    async def h(params, emit):
        return {}

    service, _ = _service(tmp_path, h)
    with TestClient(_app(tmp_path, service=service)) as client:
        resp = getattr(client, method)(path)
    assert resp.status_code == 401


# --------------------------------------------------------------- submit + read


def test_submit_runs_job_and_exposes_events_and_result(tmp_path):
    seen_params: list[dict] = []

    async def h(params, emit):
        seen_params.append(params)
        emit({"symbol": "BTCUSDT", "ok": True, "done": 1, "total": 2})
        emit({"symbol": "ETHUSDT", "ok": False, "done": 2, "total": 2})
        return {"success": True, "totalScanned": 1}

    service, _ = _service(tmp_path, h)
    with _authed(_app(tmp_path, service=service)) as client:
        resp = client.post(SCAN_PATH, json={"timeframe": "4h", "limit": 500, "timeBudgetSec": 30})
        assert resp.status_code == 202, resp.text
        job = resp.json()["job"]
        assert job["kind"] == "universe-scan"
        assert job["params"] == {
            "timeframe": "4h",
            "targetAccountBalance": bridge_pipeline.DEFAULT_ACCOUNT_BALANCE,
            "limit": bridge_pipeline.SCAN_MAX_LIMIT,
            "timeBudgetSec": 30.0,
        }
        body = _wait_finished(client, job["job_id"])
    assert body["job"]["status"] == "completed"
    assert body["job"]["result"] == {"success": True, "totalScanned": 1}
    assert [e["data"]["symbol"] for e in body["events"]] == ["BTCUSDT", "ETHUSDT"]
    assert [e["seq"] for e in body["events"]] == [0, 1]
    assert body["next_offset"] == 2
    assert seen_params == [job["params"]]


def test_repeated_idempotency_key_returns_same_job(tmp_path):
    calls: list[int] = []

    async def h(params, emit):
        calls.append(1)
        return {}

    service, _ = _service(tmp_path, h)
    with _authed(_app(tmp_path, service=service)) as client:
        first = client.post(SCAN_PATH, json={"idempotency_key": "scan-1"}).json()["job"]
        _wait_finished(client, first["job_id"])
        second = client.post(SCAN_PATH, json={"idempotency_key": "scan-1"})
        assert second.status_code == 202
        assert second.json()["job"]["job_id"] == first["job_id"]
        assert second.json()["job"]["status"] == "completed"
        other = client.post(SCAN_PATH, json={"idempotency_key": "scan-2"}).json()["job"]
        _wait_finished(client, other["job_id"])
    assert other["job_id"] != first["job_id"]
    assert len(calls) == 2


def test_unknown_job_is_404(tmp_path):
    async def h(params, emit):
        return {}

    service, _ = _service(tmp_path, h)
    with _authed(_app(tmp_path, service=service)) as client:
        resp = client.get("/api/jobs/does-not-exist")
    assert resp.status_code == 404
    assert resp.json() == {"detail": "JOB_NOT_FOUND"}


def test_offset_pagination(tmp_path):
    async def h(params, emit):
        for i in range(3):
            emit({"i": i})
        return {}

    service, _ = _service(tmp_path, h)
    with _authed(_app(tmp_path, service=service)) as client:
        job_id = client.post(SCAN_PATH, json={}).json()["job"]["job_id"]
        full = _wait_finished(client, job_id)
        assert [e["data"]["i"] for e in full["events"]] == [0, 1, 2]
        assert full["next_offset"] == 3
        tail = client.get(f"/api/jobs/{job_id}", params={"offset": 2}).json()
        assert [e["seq"] for e in tail["events"]] == [2]
        assert tail["next_offset"] == 3
        past = client.get(f"/api/jobs/{job_id}", params={"offset": 7}).json()
        assert past["events"] == [] and past["next_offset"] == 7
        assert client.get(f"/api/jobs/{job_id}", params={"offset": -1}).status_code == 422


def test_list_recent_jobs(tmp_path):
    async def h(params, emit):
        return {}

    service, _ = _service(tmp_path, h)
    with _authed(_app(tmp_path, service=service)) as client:
        ids = [client.post(SCAN_PATH, json={}).json()["job"]["job_id"] for _ in range(3)]
        for job_id in ids:
            _wait_finished(client, job_id)
        body = client.get("/api/jobs").json()
        assert sorted(j["job_id"] for j in body["jobs"]) == sorted(ids)
        assert len(client.get("/api/jobs", params={"limit": 2}).json()["jobs"]) == 2
        assert client.get("/api/jobs", params={"limit": 0}).status_code == 422


@pytest.mark.parametrize(
    "body",
    [
        {"timeframe": "7m"},
        {"limit": 0},
        {"timeBudgetSec": -1},
        {"targetAccountBalance": 0},
        {"limit": "many"},
        {"unexpected": 1},
    ],
)
def test_submit_rejects_bad_input(tmp_path, body):
    async def h(params, emit):  # pragma: no cover - never reached
        raise AssertionError("handler must not run")

    service, store = _service(tmp_path, h)
    with _authed(_app(tmp_path, service=service)) as client:
        resp = client.post(SCAN_PATH, json=body)
    assert resp.status_code == 422, resp.text
    assert store.list_recent() == []


# ------------------------------------------------- real handler, default service


def test_scan_in_progress_fails_the_job(tmp_path, monkeypatch):
    monkeypatch.setitem(bridge_pipeline._SCAN_STATE, "running", True)
    with _authed(_app(tmp_path)) as client:
        resp = client.post(SCAN_PATH, json={})
        assert resp.status_code == 202, resp.text
        body = _wait_finished(client, resp.json()["job"]["job_id"])
    assert body["job"]["status"] == "failed"
    assert body["job"]["error"] == (
        "ScanInProgress: SCAN_IN_PROGRESS: another universe scan is running"
    )
    assert (tmp_path / JOB_DB_NAME).is_file()


def test_cached_service_scans_on_the_current_runtime(tmp_path, monkeypatch):
    # app.py:_rebuild swaps app.state.sf in-process; the cached job service must
    # not keep scanning on the runtime it was built with.
    from sigforge.api import bridge_jobs

    seen: list[object] = []

    async def fake_scan(sf, **kwargs):
        seen.append(sf)
        return {"success": True}

    monkeypatch.setattr(bridge_jobs, "run_universe_scan", fake_scan)
    app = _app(tmp_path)
    old_sf = app.state.sf
    with _authed(app) as client:
        first = client.post(SCAN_PATH, json={}).json()["job"]["job_id"]
        assert _wait_finished(client, first)["job"]["status"] == "completed"
        new_sf = SimpleNamespace(data_dir=tmp_path)
        app.state.sf = new_sf
        second = client.post(SCAN_PATH, json={}).json()["job"]["job_id"]
        assert _wait_finished(client, second)["job"]["status"] == "completed"
    assert seen[0] is old_sf
    assert seen[1] is new_sf


def test_missing_data_dir_is_501(tmp_path):
    with _authed(_app(None)) as client:
        resp = client.get("/api/jobs")
    assert resp.status_code == 501
    assert resp.json()["detail"].startswith("JOB_STORE_DATA_DIR_MISSING")


def test_startup_recovers_interrupted_jobs(tmp_path):
    store = JobStore(tmp_path / JOB_DB_NAME)
    stale = store.create("universe-scan", {}, None, T0)
    store.mark_running(stale.job_id, T0)
    with _authed(_app(tmp_path)) as client:
        body = client.get(f"/api/jobs/{stale.job_id}").json()
    assert body["job"]["status"] == "failed"
    assert body["job"]["error"] == INTERRUPTED_BY_RESTART


def test_startup_does_not_create_a_job_db(tmp_path):
    with TestClient(_app(tmp_path)):
        pass
    assert not (tmp_path / JOB_DB_NAME).exists()


# --------------------------------------------------------- run_universe_scan


def _stub_scan(monkeypatch, symbols, analyze):
    pairs = [bridge_pipeline.normalize_symbol(s) for s in symbols]
    monkeypatch.setattr(bridge_pipeline, "_universe_pairs", lambda app, limit: pairs[:limit])
    monkeypatch.setattr(bridge_pipeline, "_load_regime_weights", lambda app: {})

    async def fake_one(service, pair, clean, **kwargs):
        return await analyze(clean)

    monkeypatch.setattr(bridge_pipeline, "_analyze_one", fake_one)
    import sigforge.application.factory as factory

    monkeypatch.setattr(factory, "AnalyzeService", lambda app: object())


def test_run_universe_scan_reports_progress_per_symbol(monkeypatch):
    async def analyze(clean):
        if clean == "ETHUSDT":
            raise RuntimeError("no klines")
        if clean == "SOLUSDT":
            await asyncio.sleep(5)
        return {"symbol": clean, "grossEdgeBps": None}

    _stub_scan(monkeypatch, ["BTC/USDT", "ETH/USDT", "SOL/USDT"], analyze)
    progress: list[dict] = []
    result = asyncio.run(
        run_universe_scan(
            SimpleNamespace(),
            timeframe="1h",
            balance=1000.0,
            limit=3,
            budget=0.2,
            on_progress=progress.append,
        )
    )
    assert sorted(progress, key=lambda p: p["done"]) == progress
    assert [p["done"] for p in progress] == [1, 2, 3]
    assert all(p["total"] == 3 for p in progress)
    assert {p["symbol"]: p["ok"] for p in progress} == {
        "BTCUSDT": True,
        "ETHUSDT": False,
        "SOLUSDT": False,
    }
    assert set(progress[0]) == {"symbol", "ok", "done", "total"}
    assert result["timedOut"] is True
    assert [r["symbol"] for r in result["results"]] == ["BTCUSDT"]
    assert set(result) == {
        "success",
        "totalScanned",
        "timestampUtc",
        "results",
        "errors",
        "requestedSymbols",
        "limit",
        "timeframe",
        "timeBudgetSec",
        "timedOut",
        "sortKey",
        "source",
    }
    assert bridge_pipeline._SCAN_STATE["running"] is False


def test_run_universe_scan_raises_when_busy(monkeypatch):
    monkeypatch.setitem(bridge_pipeline._SCAN_STATE, "running", True)
    with pytest.raises(ScanInProgress):
        asyncio.run(
            run_universe_scan(SimpleNamespace(), timeframe="1h", balance=1.0, limit=1, budget=1.0)
        )
    assert bridge_pipeline._SCAN_STATE["running"] is True


def test_universe_scan_handler_passes_parsed_params(monkeypatch):
    async def analyze(clean):
        return {"symbol": clean, "grossEdgeBps": None}

    _stub_scan(monkeypatch, ["BTC/USDT", "ETH/USDT"], analyze)
    events: list[dict] = []
    handler = universe_scan_handler(SimpleNamespace(state=SimpleNamespace(sf=SimpleNamespace())))
    result = asyncio.run(
        handler(
            {"timeframe": "4h", "targetAccountBalance": 5000.0, "limit": 1, "timeBudgetSec": 5.0},
            events.append,
        )
    )
    assert result["timeframe"] == "4h" and result["limit"] == 1
    assert result["requestedSymbols"] == 1
    assert events == [{"symbol": "BTCUSDT", "ok": True, "done": 1, "total": 1}]


def test_analyze_all_busy_keeps_the_429_body(monkeypatch):
    app = FastAPI()
    app.include_router(pipeline_router)
    app.state.sf = SimpleNamespace()
    monkeypatch.setitem(bridge_pipeline._SCAN_STATE, "running", True)
    resp = TestClient(app).get("/api/decision/pipeline/analyze-all")
    assert resp.status_code == 429
    assert resp.content == (
        b'{"success":false,"error":"SCAN_IN_PROGRESS: another universe scan is running"}'
    )
