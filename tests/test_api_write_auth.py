"""The /api bridge is public for reads only; every write needs the API key."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app

API_KEY = "write-auth-key"
# Wrong confirm token: an authorized call is rejected by the kill switch (422)
# without changing any state.
RESET_BODY = {"confirm": "NOT_THE_TOKEN", "reason": "test", "operator": "test"}

WRITE_ROUTES = [
    ("/api/governance/kill-switch", RESET_BODY),
    ("/api/governance/kill-switch/reset", RESET_BODY),
    ("/api/governance/production-execution-authorization/issue", {}),
    ("/api/governance/production-execution-authorization/revoke", {}),
    ("/api/research/deflated-sharpe", {}),
    ("/api/binance/order", {}),
]


@pytest.fixture
def app(tmp_path):
    return create_app(build_paper_app(data_dir=tmp_path / "data", static_data=True), api_key=API_KEY)


@pytest.mark.parametrize("path,body", WRITE_ROUTES)
def test_api_write_without_key_is_unauthorized(app, path, body):
    resp = TestClient(app).post(path, json=body)
    assert resp.status_code == 401


@pytest.mark.parametrize("path,body", WRITE_ROUTES)
def test_api_write_with_wrong_key_is_unauthorized(app, path, body):
    resp = TestClient(app, headers={"X-API-Key": "wrong"}).post(path, json=body)
    assert resp.status_code == 401


def test_api_write_with_key_reaches_handler(app):
    resp = TestClient(app, headers={"X-API-Key": API_KEY}).post(
        "/api/governance/kill-switch/reset", json=RESET_BODY
    )
    assert resp.status_code == 422
    assert "KILL_SWITCH_RESUME_REJECTED" in resp.json()["detail"]


def test_api_write_accepts_bearer_token(app):
    resp = TestClient(app, headers={"Authorization": f"Bearer {API_KEY}"}).post(
        "/api/governance/kill-switch/reset", json=RESET_BODY
    )
    assert resp.status_code == 422


@pytest.mark.parametrize("path", ["/api/health", "/api/governance/kill-switch/status"])
def test_api_reads_stay_public(app, path):
    assert TestClient(app).get(path).status_code == 200
