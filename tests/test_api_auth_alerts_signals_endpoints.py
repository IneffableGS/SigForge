from __future__ import annotations

import os
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.alerts.engine import AlertStateStore
from sigforge.application.factory import build_paper_app


@pytest.fixture
def client(tmp_path):
    app = create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True))
    return TestClient(app, headers={"X-API-Key": "test-secret-key"})


def test_api_auth_optional_when_unset(client):
    assert client.get("/health").status_code == 200
    assert client.get("/symbols").status_code == 200


def test_api_auth_required_when_set(tmp_path, monkeypatch):
    monkeypatch.setenv("SIGFORGE_API_KEY", "test-secret")
    app = create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True))
    authed = TestClient(app, headers={"X-API-Key": "test-secret-key"})
    assert authed.get("/symbols").status_code == 401
    assert (
        authed.get("/symbols", headers={"Authorization": "Bearer test-secret"}).status_code
        == 200
    )
    assert authed.get("/health").status_code == 200


def test_alerts_history_endpoint(tmp_path):
    data_dir = tmp_path / "data"
    store = AlertStateStore(data_dir / "alert_state.json")
    store.append_history(
        symbol="BTC/USDT",
        timeframe="1h",
        action="open_long",
        bias="bullish",
        trace_id="t1",
        pushed_at=datetime.now(timezone.utc),
    )
    app = create_app(build_paper_app(data_dir=data_dir, static_data=True))
    client = TestClient(app, headers={"X-API-Key": "test-secret-key"})
    resp = client.get("/alerts/history")
    assert resp.status_code == 200
    body = resp.json()
    assert len(body["history"]) == 1
    assert body["history"][0]["symbol"] == "BTC/USDT"


def test_signals_summary_endpoint(client):
    resp = client.get("/signals/summary")
    assert resp.status_code == 200
    body = resp.json()
    assert "total_evaluated" in body


def test_version_matches_package(client):
    from sigforge import __version__

    resp = client.get("/openapi.json")
    assert resp.status_code == 200
    assert resp.json()["info"]["version"] == __version__
