"""/api/governance/status lists real production authorizations + attempts; production authorization issue takes a structured risk_scope.

The end-to-end case issues a production authorization through the bridge against an isolated, fully
persisted StrategyDecision chain (tests.test_authorized_decision_to_intent._chain): no
real authorization, decision or venue is touched.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from tests.test_authorized_decision_to_intent import SYMBOL, _chain

API_KEY = "k"
AUTH = {"X-API-Key": API_KEY}
RISK_SCOPE = {"maximum_position": "0.05", "maximum_leverage": 3, "maximum_loss_usdt": "5", "protection_required": True}


@pytest.fixture
def sf(tmp_path):
    return build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)


def _client(sf) -> TestClient:
    return TestClient(create_app(sf, api_key=API_KEY))


@pytest.fixture
def chain_client(tmp_path, sf):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path / "chain", now=now)
    sf.production_authorization_store = chain.auth_store
    sf.strategy_decision_store = chain.strategy_store
    sf.canonical_adapter = chain.adapter
    sf.production_attempt_ledger = chain.ledger
    return _client(sf), chain


def _issue_body(chain, **overrides):
    body = {
        "strategy_decision_id": chain.decision.strategy_decision_id,
        "approved_by": "named-human-approver",
        "approval_provenance": "ticket-W2-test",
        "symbol": SYMBOL,
        "account_scope": "FUT-ACCT-W2",
        "maximum_notional": 50,
        "maximum_capital": 100,
        "risk_scope": RISK_SCOPE,
        "valid_from": (chain.now - timedelta(minutes=1)).isoformat(),
        "valid_until": (chain.now + timedelta(minutes=10)).isoformat(),
        "attempt_cap": 1,
    }
    body.update(overrides)
    return body


def test_status_empty_stores_give_empty_lists(sf):
    body = _client(sf).get("/api/governance/status").json()
    assert body["kill_switch_active"] is False
    assert body["source"] == "safety-state-machine"
    assert body["authorizations"] == []
    assert body["attempt_ledger"] == []
    assert body["active_authorizations_count"] == 0
    assert body["d8_status"]["real_trading_eligible"] is False
    assert body["production_eligibility_status"] == body["d8_status"]


def test_status_is_a_public_read(sf):
    with TestClient(create_app(sf, api_key=API_KEY)) as anon:
        assert anon.get("/api/governance/status").status_code == 200


def test_issue_d7_end_to_end_then_status_lists_it_with_master_fields(chain_client):
    client, chain = chain_client
    res = client.post("/api/governance/production-execution-authorization/issue", json=_issue_body(chain), headers=AUTH)
    assert res.status_code == 200, res.text
    issued = res.json()["authorization"]
    assert issued["risk_scope"]["maximum_leverage"] == 3
    assert issued["approved_by"] == "named-human-approver"
    assert len(chain.auth_store.records()) == 1

    status = client.get("/api/governance/status").json()
    [auth] = status["authorizations"]
    assert auth["authorization_id"] == issued["authorization_id"]
    assert auth["state"] == "VALID"
    assert auth["is_revoked"] is False
    assert auth["maximum_notional_usdt"] == 50.0
    assert auth["maximum_capital_usdt"] == 100.0
    assert auth["maximum_leverage"] == 3
    assert auth["maximum_position_pct"] is None
    assert auth["valid_until_utc"] == auth["valid_until"]
    assert auth["account_scope_id"] == "FUT-ACCT-W2"
    assert auth["attempts_consumed"] == 0
    assert status["active_authorizations_count"] == 1


def test_revocation_is_projected_as_latest_record(chain_client):
    client, chain = chain_client
    auth_id = client.post("/api/governance/production-execution-authorization/issue", json=_issue_body(chain), headers=AUTH).json()[
        "authorization"
    ]["authorization_id"]
    revoked = client.post(
        "/api/governance/production-execution-authorization/revoke",
        json={"authorization_id": auth_id, "revoked_by": "named-human-approver", "reason": "w2 test"},
        headers=AUTH,
    )
    assert revoked.status_code == 200
    [auth] = client.get("/api/governance/status").json()["authorizations"]
    assert auth["is_revoked"] is True
    assert auth["status"] == "REVOKED"
    assert auth["state"] == "REVOKED"
    assert auth["record_count"] == 2


def test_attempt_ledger_is_listed_with_master_names(chain_client):
    client, chain = chain_client
    issued = client.post("/api/governance/production-execution-authorization/issue", json=_issue_body(chain), headers=AUTH).json()["authorization"]
    attempt = chain.ledger.reserve(
        authorization_id=issued["authorization_id"],
        strategy_decision_id=issued["strategy_decision_id"],
        attempt_cap=1,
        trade_intent_id="intent-w2",
    )
    chain.ledger.mark(attempt.attempt_id, "ABORTED", reason="w2 test")
    status = client.get("/api/governance/status").json()
    [row] = status["attempt_ledger"]
    assert row["attempt_id"] == attempt.attempt_id
    assert row["status"] == "ABORTED"
    assert row["consumed"] is True
    assert row["trade_intent_id"] == "intent-w2"
    assert row["timestamp_utc"] == row["recorded_at_utc"]
    assert status["authorizations"][0]["attempts_consumed"] == 1


def test_string_risk_scope_is_rejected_with_a_clear_message(chain_client):
    client, chain = chain_client
    res = client.post("/api/governance/production-execution-authorization/issue", json=_issue_body(chain, risk_scope="single_symbol"), headers=AUTH)
    assert res.status_code == 422
    assert "risk_scope must be an object" in res.text
    assert chain.auth_store.records() == ()


@pytest.mark.parametrize("missing", ["maximum_position", "maximum_leverage", "maximum_loss_usdt"])
def test_risk_scope_bounds_are_required(chain_client, missing):
    client, chain = chain_client
    scope = {k: v for k, v in RISK_SCOPE.items() if k != missing}
    res = client.post("/api/governance/production-execution-authorization/issue", json=_issue_body(chain, risk_scope=scope), headers=AUTH)
    assert res.status_code == 422
    assert chain.auth_store.records() == ()


@pytest.mark.parametrize(
    "scope",
    [
        {**RISK_SCOPE, "maximum_leverage": 0},
        {**RISK_SCOPE, "maximum_leverage": 2.5},
        {**RISK_SCOPE, "maximum_position": "0"},
        {**RISK_SCOPE, "maximum_loss_usdt": "-1"},
    ],
)
def test_risk_scope_bounds_are_validated(chain_client, scope):
    client, chain = chain_client
    res = client.post("/api/governance/production-execution-authorization/issue", json=_issue_body(chain, risk_scope=scope), headers=AUTH)
    assert res.status_code == 422


def test_issue_d7_requires_the_api_key(chain_client):
    client, chain = chain_client
    with TestClient(client.app) as anon:
        assert anon.post("/api/governance/production-execution-authorization/issue", json=_issue_body(chain)).status_code == 401
    assert chain.auth_store.records() == ()


def test_inverted_window_is_a_d7_rejection_not_a_server_error(chain_client):
    client, chain = chain_client
    body = _issue_body(chain, valid_until=(chain.now - timedelta(minutes=5)).isoformat())
    res = client.post("/api/governance/production-execution-authorization/issue", json=body, headers=AUTH)
    assert res.status_code == 422
    assert "AUTHORIZATION_REJECTED" in res.json()["detail"]
