"""Bridge endpoints the React frontend polls: real state, never fail-open."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api.bridge_governance import router as governance_router
from sigforge.api.frontend_bridge import router


def _client(data_dir) -> TestClient:
    app = FastAPI()
    app.include_router(router)
    app.include_router(governance_router)

    class SF:
        pass

    sf = SF()
    if data_dir is not None:
        sf.data_dir = data_dir
    app.state.sf = sf
    return TestClient(app)


def test_governance_status_reports_real_kill_switch(tmp_path):
    client = _client(tmp_path)
    before = client.get("/api/governance/status").json()
    assert before["kill_switch_active"] is False
    assert before["source"] == "safety-state-machine"

    halted = client.post(
        "/api/governance/kill-switch",
        json={"reason": "ops_drill", "operator": "tester", "confirm": "KILL_HALT"},
    )
    assert halted.status_code == 200

    after = client.get("/api/governance/status").json()
    assert after["kill_switch_active"] is True
    assert after["kill_switch"]["state"] == "halted"


def test_governance_status_is_unknown_when_state_unreadable():
    body = _client(None).get("/api/governance/status").json()
    assert body["kill_switch_active"] is None
    assert body["source"] == "frontend-bridge:error"


@pytest.mark.parametrize(
    "method,path",
    [
        ("get", "/api/models/benchmark/results"),
        ("post", "/api/models/benchmark/run"),
    ],
)
def test_frontend_called_endpoints_fail_explicitly(tmp_path, method, path):
    resp = getattr(_client(tmp_path), method)(path)
    assert resp.status_code == 501
    assert resp.json()["detail"].startswith("NOT_WIRED")
