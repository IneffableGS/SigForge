"""/api/simulation/* bridge: master contract on the real production simulation chain.

The chain must only ever execute on FakeExchange and its evidence must stay
inside ``<data_dir>/simulation_runs``.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from sigforge.api import bridge_simulation
from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.application.production_simulation import chain as sim_chain
from sigforge.layer5_execution.exchange.fake import FakeExchange

API_KEY = "k"
AUTH = {"X-API-Key": API_KEY}
MASTER_RUN_FIELDS = {
    "success",
    "stage_reached",
    "intent",
    "c07_passed",
    "c08_passed",
    "execution_truth",
    "economic_sample",
    "research_intent",
    "rejection_reasons",
}
MASTER_LEDGER_STATE_FIELDS = {
    "wal_file_path",
    "total_records_count",
    "last_sequence_num",
    "last_wal_checksum",
    "reconciliation_balanced",
    "unresolved_discrepancies_count",
    "last_crash_recovery_utc",
    "recovered_intents_count",
}
MASTER_WAL_RECORD_FIELDS = {
    "record_id",
    "status",
    "wal_sequence_num",
    "wal_checksum",
    "authorization_id",
    "intent_id",
    "symbol",
    "side",
    "order_type",
    "requested_qty",
    "requested_price",
    "executed_qty",
    "executed_price",
    "fee_bps",
    "fee_usdt",
    "slippage_bps",
    "slippage_usdt",
    "funding_drift_bps",
    "gross_pnl_bps",
    "gross_pnl_usdt",
    "net_pnl_bps",
    "net_pnl_usdt",
    "recorded_at_utc",
}


def _body(**overrides):
    """The body shape the ported master UI sends (no runtimeReady/provenanceValid)."""
    body = {
        "symbol": "BTCUSDT",
        "side": "BUY",
        "requestedPrice": 100000,
        "requestedQty": 0.0015,
        "leverage": 3,
        "authorizationId": "AUTH-D7-TEST",
        "hitlConfirmed": True,
        "intentDigest": "digest-abc",
        "decision": {
            "decision_id": "DEC-TEST-1",
            "symbol": "BTCUSDT",
            "direction": "LONG",
            "side": "BUY",
            "conviction": None,
            "expected_edge_bps": None,
            "timeframe": "1h",
            "generated_at_utc": "2026-10-20T00:00:00+00:00",
            "source": "council",
        },
    }
    body.update(overrides)
    return body


@pytest.fixture
def ctx(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    exchanges: list[object] = []
    original = sim_chain.build_advisory_paper_pipeline

    def spy(**kwargs):
        pipeline, exchange = original(**kwargs)
        exchanges.append(exchange)
        return pipeline, exchange

    monkeypatch.setattr(sim_chain, "build_advisory_paper_pipeline", spy)
    client = TestClient(create_app(sf, api_key=API_KEY))
    return SimpleNamespace(client=client, data_dir=data_dir, exchanges=exchanges)


@pytest.mark.parametrize("path", ["/api/simulation/run", "/api/simulation/execute"])
def test_simulation_writes_require_key(ctx, path):
    assert ctx.client.post(path, json=_body()).status_code == 401
    assert ctx.client.post(path, json=_body(), headers={"X-API-Key": "wrong"}).status_code == 401
    assert not (ctx.data_dir / "simulation_runs").exists()
    assert ctx.exchanges == []


def test_empty_store_reads_are_public_and_empty(ctx):
    state = ctx.client.get("/api/simulation/ledger-state")
    assert state.status_code == 200
    body = state.json()
    assert MASTER_LEDGER_STATE_FIELDS <= set(body["state"])
    assert body["state"]["total_records_count"] == 0
    assert body["state"]["last_wal_checksum"] is None
    assert body["trading_authority"] is False
    records = ctx.client.get("/api/simulation/wal-records")
    assert records.status_code == 200
    assert records.json()["records"] == []


def test_run_persists_fake_exchange_evidence_and_lists_it(ctx):
    resp = ctx.client.post("/api/simulation/run", json=_body(), headers=AUTH)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert MASTER_RUN_FIELDS <= set(body)
    assert body["success"] is True
    assert body["stage_reached"] == "EXECUTED"
    assert body["verdict"] == "SIMULATION_PASS"
    assert body["authority"] == "ENGINEERING_EVIDENCE_ONLY"
    assert body["trading_authority"] is False
    assert "never trading authority" in body["disclaimer"]
    assert body["production_state_unchanged"] is True
    # The chain does not evaluate production authorization/intent gate / execution authority and fabricates no economics.
    assert body["c07_passed"] is None and body["c08_passed"] is None
    # semantic names carry the same (unevaluated) value as the master aliases
    assert body["intent_gate_passed"] is None and body["execution_authority_passed"] is None
    assert body["authorization_consumed"] is False
    assert body["economic_sample"] is None and body["research_intent"] is None
    assert body["rejection_reasons"] == []
    assert body["intent"]["authorization_id"] == "AUTH-D7-TEST"
    assert body["intent"]["strategy_decision_id"] == "DEC-TEST-1"
    assert body["intent"]["status"] == "APPROVED"
    assert body["intent"]["requested_price"] == 100000
    assert body["intent"]["requested_leverage"] == 3
    assert body["intent"]["leverage"] == 1  # the chain's own simulation-scoped intent
    assert body["intent"]["intent_digest"] == "digest-abc"
    assert body["readiness"]["runtime_ready"] is True
    assert body["readiness"]["kill_switch_active"] is False
    assert body["readiness"]["provenance_valid"] is None
    assert body["detail"] is None

    truth = body["execution_truth"]
    assert truth["venue"] == "FakeExchange"
    assert truth["execution_environment"] == "FAKE_EXCHANGE_SIMULATION"
    assert truth["avg_fill_price"] == pytest.approx(100000.0)
    assert truth["filled_qty"] == pytest.approx(0.0015)
    assert truth["realized_slippage_bps"] is None
    assert truth["total_slippage_usdt"] is None
    assert truth["total_fee_usdt"] is None  # FakeExchange reports no fee

    # FakeExchange only.
    assert len(ctx.exchanges) == 1
    assert isinstance(ctx.exchanges[0], FakeExchange)

    # Persisted inside the app's data dir, append-only evidence.
    run_dir = ctx.data_dir / "simulation_runs" / body["simulation_run_id"]
    run_json = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    assert json.loads((run_dir / "verdict.json").read_text(encoding="utf-8"))["verdict"] == (
        "SIMULATION_PASS"
    )

    state = ctx.client.get("/api/simulation/ledger-state").json()["state"]
    assert state["total_records_count"] == 1
    assert state["last_sequence_num"] == 1
    assert state["last_wal_checksum"] == run_json["evidence_fingerprint"]
    assert state["reconciliation_balanced"] is True
    assert state["verdict_counts"] == {"SIMULATION_PASS": 1}

    records = ctx.client.get("/api/simulation/wal-records").json()["records"]
    assert len(records) == 1
    record = records[0]
    assert MASTER_WAL_RECORD_FIELDS <= set(record)
    assert record["record_id"] == body["simulation_run_id"]
    assert record["status"] == "SIMULATION_PASS"
    assert record["wal_sequence_num"] == 1
    assert record["authorization_id"] == "AUTH-D7-TEST"
    assert record["symbol"] == "BTCUSDT"
    assert record["side"] == "BUY"
    assert record["executed_price"] == pytest.approx(100000.0)
    assert record["venue"] == "FakeExchange"
    assert record["net_pnl_bps"] is None and record["slippage_bps"] is None


def test_execute_alias_reports_risk_denial(ctx):
    ok = ctx.client.post("/api/simulation/execute", json=_body(), headers=AUTH)
    assert ok.json()["success"] is True
    denied = ctx.client.post(
        "/api/simulation/execute", json=_body(scenario="risk_deny"), headers=AUTH
    ).json()
    assert denied["success"] is False
    assert denied["verdict"] == "SIMULATION_FAIL"
    assert denied["stage_reached"] == "RISK_DENY"
    assert denied["execution_truth"] is None
    assert denied["rejection_reasons"] and denied["rejection_reasons"][0].startswith("RISK DENY")
    assert denied["intent"]["status"] == "REJECTED"

    state = ctx.client.get("/api/simulation/ledger-state").json()["state"]
    assert state["total_records_count"] == 2
    assert state["verdict_counts"] == {"SIMULATION_PASS": 1, "SIMULATION_FAIL": 1}
    records = ctx.client.get("/api/simulation/wal-records?limit=1").json()["records"]
    assert [r["wal_sequence_num"] for r in records] == [2]
    assert records[0]["executed_qty"] is None
    assert all(isinstance(ex, FakeExchange) for ex in ctx.exchanges)


def test_reconciliation_failure_marks_ledger_unbalanced(ctx):
    resp = ctx.client.post(
        "/api/simulation/run", json=_body(scenario="reconciliation_fail"), headers=AUTH
    ).json()
    assert resp["stage_reached"] == "RECONCILIATION_FAIL"
    assert resp["execution_truth"]["venue"] == "FakeExchange"
    state = ctx.client.get("/api/simulation/ledger-state").json()["state"]
    assert state["reconciliation_balanced"] is False
    assert state["unresolved_discrepancies_count"] == 1


def test_hitl_not_confirmed_fails_closed_without_running(ctx):
    resp = ctx.client.post("/api/simulation/run", json=_body(hitlConfirmed=False), headers=AUTH)
    assert resp.status_code == 200
    body = resp.json()
    assert body["success"] is False
    assert body["stage_reached"] == "HITL_NOT_CONFIRMED"
    assert body["simulation_run_id"] is None
    assert ctx.exchanges == []
    assert not (ctx.data_dir / "simulation_runs").exists()


@pytest.mark.parametrize(
    "overrides,code",
    [
        ({"symbol": "ETHUSDT"}, "SIMULATION_SYMBOL_UNSUPPORTED"),
        ({"leverage": 0}, "INVALID_LEVERAGE"),
        ({"requestedPrice": None}, "REQUESTED_PRICE_REQUIRED"),
        ({"requestedQty": -1}, "REQUESTED_QTY_REQUIRED"),
        ({"scenario": "moon"}, "UNKNOWN_SCENARIO"),
    ],
)
def test_invalid_simulation_input_is_explicit(ctx, overrides, code):
    resp = ctx.client.post("/api/simulation/run", json=_body(**overrides), headers=AUTH)
    assert resp.status_code == 422
    body = resp.json()
    assert body["success"] is False
    assert body["stage_reached"] == "INPUT_REJECTED"
    assert body["rejection_reasons"][0].startswith(code)
    assert body["detail"].startswith(code)
    assert ctx.exchanges == []


@pytest.mark.parametrize(
    "overrides,stage",
    [
        ({"runtimeReady": False}, "RUNTIME_NOT_READY"),
        ({"provenanceValid": False}, "PROVENANCE_INVALID"),
        ({"hitlConfirmed": None}, "HITL_NOT_CONFIRMED"),
    ],
)
def test_explicit_negative_flags_fail_closed(ctx, overrides, stage):
    body = ctx.client.post("/api/simulation/run", json=_body(**overrides), headers=AUTH).json()
    assert body["success"] is False
    assert body["stage_reached"] == stage
    assert ctx.exchanges == []


def test_active_kill_switch_blocks_simulation(ctx):
    halted = ctx.client.post(
        "/api/governance/kill-switch",
        json={"reason": "drill", "operator": "tester", "confirm": "KILL_HALT"},
        headers=AUTH,
    )
    assert halted.status_code == 200
    body = ctx.client.post("/api/simulation/run", json=_body(), headers=AUTH).json()
    assert body["success"] is False
    assert body["stage_reached"] == "RUNTIME_NOT_READY"
    assert body["rejection_reasons"][0].startswith("KILL_SWITCH_ACTIVE")
    assert ctx.exchanges == []
    assert not (ctx.data_dir / "simulation_runs").exists()


def test_non_fake_venue_evidence_fails_closed():
    class _Run:
        run_id = "sim-x"

        def stages(self):
            return [{"stage": "EXECUTION", "status": "PASS"}]

        def stage_snapshot(self, stage):
            if stage == "EXECUTION":
                return {"payload": {"venue": "BinanceExchange", "fill_price": "1"}}
            return {}

    with pytest.raises(RuntimeError, match="SIMULATION_VENUE_NOT_FAKE"):
        bridge_simulation._execution_truth(_Run(), symbol="BTCUSDT", side="long", intent_id=None)
