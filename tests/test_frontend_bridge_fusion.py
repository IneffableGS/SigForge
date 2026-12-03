"""Tests for the master-fusion bridge endpoints (real service delegates)."""

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api.frontend_bridge import router


@pytest.fixture
def client(tmp_path):
    app = FastAPI()
    app.include_router(router)

    class SF:
        data_dir = tmp_path

    app.state.sf = SF()
    return TestClient(app)


def test_klines_maps_fapi_rows(client, monkeypatch):
    import sigforge.api.frontend_bridge as bridge

    async def fake_fapi_get(path, params=None):
        assert path == "/fapi/v1/klines"
        return [[1, "100", "110", "90", "105", "12.5"]]

    monkeypatch.setattr(bridge, "_fapi_get", fake_fapi_get)
    res = client.get("/api/binance/klines?symbol=BTCUSDT")
    assert res.status_code == 200
    data = res.json()
    assert data["source"] == "binance-fapi-public"
    assert data["klines"][0]["close"] == 105.0
    assert data["klines"][0]["time"] == 1


def test_kill_switch_requires_confirm(client):
    res = client.post("/api/governance/kill-switch", json={"reason": "ops", "operator": "t", "confirm": "wrong"})
    assert res.status_code == 422
    assert "KILL_SWITCH_REJECTED" in res.json()["detail"]


def test_kill_switch_trigger_and_status_and_reset(client):
    ok = client.post(
        "/api/governance/kill-switch",
        json={"reason": "ops_drill", "operator": "tester", "confirm": "KILL_HALT"},
    )
    assert ok.status_code == 200
    assert ok.json()["ok"] is True
    assert ok.json()["status"]["state"] == "halted"

    status = client.get("/api/governance/kill-switch/status")
    assert status.status_code == 200
    assert status.json()["state"] == "halted"

    reset = client.post(
        "/api/governance/kill-switch/reset",
        json={"reason": "drill_done", "operator": "tester", "confirm": "RESUME_TRADING"},
    )
    assert reset.status_code == 200
    # Real governance precondition: resume requires verified Execution Truth.
    assert reset.json()["ok"] is False
    assert reset.json()["message"] == "truth_not_verified"
    assert reset.json()["status"]["state"] == "halted"


def test_issue_d7_fails_closed_on_unknown_decision(tmp_path):
    """With a real (empty) provenance assembly, an unknown decision id fails closed."""
    app = FastAPI()
    app.include_router(router)

    class SF:
        data_dir = tmp_path

    app.state.sf = SF()
    c = TestClient(app)
    res = c.post(
        "/api/governance/production-execution-authorization/issue",
        json={
            "strategy_decision_id": "sd-1",
            "approved_by": "human",
            "approval_provenance": "hitl",
            "symbol": "BTC/USDT",
            "account_scope": "testnet",
            "maximum_notional": 100,
            "maximum_capital": 50,
            "risk_scope": {"maximum_position": "0.01", "maximum_leverage": 1, "maximum_loss_usdt": "5"},
            "valid_from": "2026-10-20T00:00:00+00:00",
            "valid_until": "2026-10-21T00:00:00+00:00",
        },
    )
    assert res.status_code == 422
    assert "AUTHORIZATION_REJECTED" in res.json()["detail"]


def test_revoke_d7_fails_closed_on_unknown_authorization(tmp_path):
    app = FastAPI()
    app.include_router(router)

    class SF:
        data_dir = tmp_path

    app.state.sf = SF()
    c = TestClient(app)
    res = c.post(
        "/api/governance/production-execution-authorization/revoke",
        json={"authorization_id": "auth-1", "revoked_by": "human", "reason": "ops"},
    )
    assert res.status_code == 422
    assert "AUTHORIZATION_REVOKE_REJECTED" in res.json()["detail"]


def test_cost_model_returns_production_constant(client):
    res = client.get("/api/research/cost-model")
    assert res.status_code == 200
    assert res.json()["production_min_edge_bps"] == 22.0


def test_cost_model_exposes_the_layered_certification_standard(client):
    """The research page renders these values; they must mirror the Python constants (cert-v2)."""
    from sigforge.application import certification_standard as standard
    from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_EDGE_BUFFER_BPS
    from sigforge.layer7_evolution.research.confirmatory_registry import confirmatory_test_count

    body = client.get("/api/research/cost-model").json()
    assert body["conservative_cost_bps"] == PRODUCTION_CONSERVATIVE_TCA_BPS
    assert body["edge_buffer_bps"] == PRODUCTION_EDGE_BUFFER_BPS
    assert body["conservative_cost_bps"] + body["edge_buffer_bps"] == body["production_min_edge_bps"]
    cert = body["certification_standard"]
    assert cert["rules_version"] == standard.RULES_VERSION
    assert cert["criteria"] == list(standard.CRITERIA)
    assert cert["min_samples"] == standard.MIN_SAMPLES
    assert cert["dsr_min"] == standard.DSR_MIN
    assert cert["sharpe_annualized_min"] == standard.SHARPE_ANNUALIZED_MIN
    assert cert["cost_stress_multiplier"] == standard.COST_STRESS_MULTIPLIER
    assert cert["dsr_trials"] == confirmatory_test_count()


def test_cost_model_exposes_the_claim_policy(client):
    """The claim gate description on the research page renders ClaimPolicy, not a copy."""
    from dataclasses import asdict

    from sigforge.layer7_evolution.alpha.claim_policy import ClaimPolicy

    assert client.get("/api/research/cost-model").json()["claim_policy"] == asdict(ClaimPolicy())


def test_cost_model_reports_unknown_trials_when_registry_is_untrusted(client, monkeypatch):
    from sigforge.layer7_evolution.research import confirmatory_registry

    def _untrusted(*_args, **_kwargs):
        raise confirmatory_registry.ConfirmatoryRegistryError("registry unreadable")

    monkeypatch.setattr(confirmatory_registry, "confirmatory_test_count", _untrusted)
    assert client.get("/api/research/cost-model").json()["certification_standard"]["dsr_trials"] is None


def test_not_wired_endpoints_are_explicit_501(client):
    # /api/simulation/four-truths was one of them until the simulation routes were removed (CHG-2026-11-070)
    for path in (
        "/api/infra/jobs",
        "/api/research/walk-forward",
    ):
        res = client.get(path) if path == "/api/infra/jobs" else client.post(path)
        assert res.status_code == 501, path


def test_evaluate_d8_delegates_fail_closed(client):
    res = client.post("/api/governance/production-execution-eligibility/evaluate", json={})
    assert res.status_code == 200
    verdict = res.json()["verdict"]
    # All-false inputs must produce an ineligible verdict (never PASS by default).
    assert verdict["real_trading_eligible"] is False
    assert verdict["blockers"]


def test_deflated_sharpe_endpoint_computes(client):
    import random

    rng = random.Random(3)
    returns = [rng.gauss(0.0003, 0.01) for _ in range(200)]
    res = client.post(
        "/api/research/deflated-sharpe",
        json={"returns": returns, "number_of_trials": 10},
    )
    assert res.status_code == 200
    dsr = res.json()["deflated_sharpe"]
    assert 0.0 <= dsr["deflated_sharpe_ratio"] <= 1.0
    assert dsr["p_value"] == pytest.approx(1.0 - dsr["deflated_sharpe_ratio"])


def test_deflated_sharpe_endpoint_validates(client):
    res = client.post("/api/research/deflated-sharpe", json={"returns": [0.1]})
    assert res.status_code == 422
    assert "DSR_INPUT_INVALID" in res.json()["detail"]


def test_binance_order_stays_fail_closed(client):
    res = client.post("/api/binance/order")
    assert res.status_code == 403
    assert "TRADING_REQUIRES_AUTH" in res.json()["detail"]


def test_observability_metrics_not_wired_returns_null_never_zero(client):
    res = client.get("/api/observability/metrics")
    assert res.status_code == 200
    assert res.json() == {
        "metrics": {"apiRequests": None, "activeSymbols": None, "lastAnalysisMs": None},
        "source": "frontend-bridge:not-wired",
    }
