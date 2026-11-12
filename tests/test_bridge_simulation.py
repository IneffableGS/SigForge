"""The controlled simulation page and the ``/api/simulation`` routes were removed 2026-11-11 (owner: "评估…这一页
是否有存在的必要。若没有必要，可以自行删除"; CHG-2026-11-070).

The page fronted the single-trade production chain, which has no persisted decision to authorize on this
machine; its sandbox only knew BTCUSDT on a fake exchange and evaluated no admission gate. The human gate
itself stays: issuing and revoking a production execution authorization, and the per-intent eligibility
evaluation, are still served (and have CLI commands). The production simulation chain stays as the
regression harness of the production path (``tests/test_production_simulation_chain.py``).
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app

KEY = {"X-API-Key": "k"}
REMOVED = [
    ("POST", "/api/simulation/run"),
    ("POST", "/api/simulation/execute"),
    ("GET", "/api/simulation/ledger-state"),
    ("GET", "/api/simulation/wal-records"),
    ("GET", "/api/simulation/execution-truths"),
    ("GET", "/api/simulation/economic-samples"),
    ("GET", "/api/simulation/research-intents"),
    ("GET", "/api/simulation/four-truths"),
    ("GET", "/api/simulation/research-feedback"),
    ("POST", "/api/simulation/recover"),
    ("POST", "/api/simulation/reconcile"),
]
KEPT = [
    "/api/governance/production-execution-authorization/issue",
    "/api/governance/production-execution-authorization/revoke",
    "/api/governance/production-execution-eligibility/evaluate",
]


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    return create_app(build_paper_app(data_dir=tmp_path_factory.mktemp("sim") / "data", static_data=True), api_key="k")


@pytest.mark.parametrize("method, path", REMOVED)
def test_the_simulation_routes_are_gone(app, method, path):
    with TestClient(app, headers=KEY) as client:
        assert client.request(method, path, json={}).status_code == 404


def test_no_simulation_route_is_left_in_the_schema(app):
    assert not [p for p in app.openapi()["paths"] if p.startswith("/api/simulation")]


@pytest.mark.parametrize("path", KEPT)
def test_the_human_gate_of_the_production_chain_is_still_served(app, path):
    assert "post" in app.openapi()["paths"][path]
    with TestClient(app) as client:
        assert client.post(path, json={}).status_code == 401  # a write: the API key is required
    with TestClient(app, headers=KEY) as client:
        response = client.post(path, json={})
    if path.endswith("/evaluate"):  # an empty intent is evaluated and is not eligible (fail-closed)
        assert response.status_code == 200 and response.json()["verdict"]["real_trading_eligible"] is False
    else:  # reached, and an empty body is refused
        assert response.status_code == 422


def test_the_production_simulation_chain_stays_importable():
    from sigforge.application.production_simulation.chain import run_simulation

    assert callable(run_simulation)
