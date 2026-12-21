"""Authoring boundaries and the paired execution adapter on synthetic data only."""
from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal

import pytest

from sigforge.application import cs_mapt_pair_job as job
from sigforge.application import research_authoring as ra
from sigforge.application.research_records import RecordError
from sigforge.contracts.funding_semantics import FundingIndex
from sigforge.indicators.series import DAY_MS, MINUTE_MS
from sigforge.layer2_factor.causal_derivatives import minute_cvd
from sigforge.layer7_evolution.research import paired_replay
from sigforge.layer7_evolution.research.dual_alpha_netting import allocate_settled_funding, joint_virtual_budget
from sigforge.layer7_evolution.research.historical_precision import audit_universe_historical_precision
from sigforge.layer7_evolution.research.paired_momentum import CASES, PairedDecision
from sigforge.layer7_evolution.research.planned_risk import Exposure, RiskBudget
from sigforge.layer7_evolution.research.shared_events import OrderTerms
from sigforge.layer7_evolution.research.target_instructions import TargetInstruction
from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH
from tests import test_shared_events as fixture


def test_mode_gate_and_pair_reservation_is_single_attempt(tmp_path):
    for mode in ("L1", "L2", "L3"):
        with pytest.raises(RecordError) as exc:
            ra.check(job.KIND, tmp_path, {"name": "fixture", "mode": mode})
        assert exc.value.code == ("PAIR_OWNER_MANIFEST_REQUIRED" if mode == "L3" else "PAIR_MODE_NOT_ADMITTED")
    assert not list(tmp_path.iterdir())
    record = {"record_id": "CP-20261221-01", "spec_sha256": "a" * 64}
    job.reserve(tmp_path, record, datetime.now(timezone.utc))
    line = (tmp_path / DEFAULT_LEDGER_RELPATH).read_text(encoding="utf8").splitlines()
    assert len(line) == 1
    assert json.loads(line[0])["tests_conducted"] == 5
    with pytest.raises(RecordError, match="claimed"):
        job.reserve(tmp_path, record, datetime.now(timezone.utc))
    with pytest.raises(RecordError, match="cannot be retried"):
        ra.retry(job.KIND, tmp_path, record["record_id"], confirm=record["record_id"], approved_by="fixture")


def test_paired_replay_runs_real_event_account_and_closes_each_arm(monkeypatch):
    m = MINUTE_MS
    start = 20_000 * DAY_MS
    end = start + 2*DAY_MS
    first, last = start + m, start + DAY_MS + m
    monkeypatch.setattr(fixture, "T", start-3*m)
    data = fixture.sample(n=2883, step=m, slots=(31, 1443, 2883))
    ts = data["timestamps_ms"]
    precision = audit_universe_historical_precision(
        data["spec"].symbols, window_start_ms=int(ts[0]), window_end_ms=end, registry=data["precision_registry"])
    execution = replace(data["execution"], terms={})
    spec = replace(data["spec"], liquidate_at_end=False)

    def decision(*_args, decision_ms, **_kwargs):
        instructions = {}
        for case in CASES:
            weight = (.02 if case.startswith("A00") else -.02) if decision_ms == first else 0.
            instructions[case] = (TargetInstruction(decision_ms, fixture.A, weight,
                                   OrderTerms(decision_ms, 1., signal_id=case, book="CS")),)
        return PairedDecision(decision_ms, "b"*64, (fixture.A,), instructions)

    monkeypatch.setattr(paired_replay, "prepare_pair_decision", decision)
    result = paired_replay.replay_segment(
        ts, data["panels"], {}, [], {first: [fixture.A], last: [fixture.A]}, spec, execution, precision,
        {s: FundingIndex(rows) for s, rows in data["funding_rates"].items()},
        data["settlement_calendar"], start=start, end=end, final_open=first,
    )
    assert not result["authorizes_orders"]
    for case, book in result["arms"].items():
        assert len(book["fills"]) == 2
        assert book["fills"][0]["fill_ts_ms"] == first + int(case[-1])*m
        assert book["fills"][-1]["post_position_qty"] == 0
        assert book["net_pnl"] == pytest.approx(sum(a["net_pnl"] for a in book["attribution"].values()))
        assert [p["ts_ms"] for p in book["daily_equity"]] == [start, start + DAY_MS, end]


def test_minute_cvd_and_external_funding_conservation():
    delta, cvd = minute_cvd([0, MINUTE_MS, 2*MINUTE_MS], [10, 0, 5], [6, 0, 1])
    assert delta.tolist() == [2, 0, -3] and cvd.tolist() == [2, 2, -1]
    with pytest.raises(ValueError, match="GAPPED"):
        minute_cvd([0, 2*MINUTE_MS], [10, 5], [6, 1])
    assert allocate_settled_funding(Decimal("-1.25"), virtual_steps={"CS": 10, "INTRA": -4}, actual_steps=6) == {
        "CS": Decimal("-1.25"), "INTRA": Decimal(0),
    }
    with pytest.raises(ValueError, match="WITHOUT_EXTERNAL_POSITION"):
        allocate_settled_funding(Decimal(1), virtual_steps={"CS": 4, "INTRA": -4}, actual_steps=0)

def test_joint_budget_keeps_virtual_risk_after_external_netting():
    budget = RiskBudget(.1, .02, split_sleeves=True)
    a = Exposure("CS", "AUSDT", 2., 100., 1., .001, None)
    b = Exposure("INTRA", "AUSDT", -2., 100., 1., .001, None)
    assert joint_virtual_budget([a, b], [], account_quantities={}, budget=budget,
                                equity=10_000, free_cash=10_000) is None
    assert joint_virtual_budget([a, b], [], account_quantities={"AUSDT": Decimal(1)}, budget=budget,
                                equity=10_000, free_cash=10_000) == "UNRECONCILED_VIRTUAL_EXPOSURE"
    assert joint_virtual_budget([a, b], [], account_quantities={}, budget=budget,
                                equity=100, free_cash=10_000) == "BATCH_LIMIT"

def test_pair_http_uses_workbench_and_refuses_unapproved_data(tmp_path, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from sigforge.api import bridge_research_authoring as bridge
    from sigforge.api.auth import install_api_auth

    app = FastAPI()
    monkeypatch.setattr(bridge, "_data", lambda _request: tmp_path)
    install_api_auth(app, api_key="fixture-key")
    app.include_router(bridge.router)
    client = TestClient(app)
    url = "/api/research/cs-mapt/pairs"
    status = client.get(url)
    assert status.status_code == 200
    assert status.json()["form"]["reason"] == "PAIR_OWNER_MANIFEST_REQUIRED"
    proposal = {"name": "fixture", "submitted_by": "fixture", "dry_run": True, "mode": "L3"}
    assert client.post(url, json=proposal).status_code == 401
    denied = client.post(url, json=proposal, headers={"X-API-Key": "fixture-key"})
    assert denied.status_code == 409
    assert denied.json()["detail"]["code"] == "PAIR_OWNER_MANIFEST_REQUIRED"
    assert not list(tmp_path.iterdir())


def test_joint_claim_is_durable_before_queue_handoff(tmp_path, monkeypatch):
    from sigforge.application.research_records import CS_MAPT_PAIRS

    now = datetime.now(timezone.utc)
    spec = {"mode": "L3", "fixture": True}
    digest = ra.spec_sha256(spec)
    record_id = "CP-20261221-01"
    record = {"record_id": record_id, "status": ra.PROPOSED, "spec": spec, "spec_sha256": digest}
    CS_MAPT_PAIRS.write(tmp_path, {"pairs": [record]}, now)

    def check(_data, _root, rec, owner, supplied):
        assert owner == "fixture" and supplied == rec["spec_sha256"]

    monkeypatch.setattr(job, "confirm_spec", check)

    def spawn(workspace, kind, target, **_):
        assert kind == job.KIND and target == record_id
        assert (workspace / job.CLAIM / "claim.json").is_file()
        consumed = json.loads((workspace / DEFAULT_LEDGER_RELPATH).read_text(encoding="utf8"))
        assert consumed["tests_conducted"] == 5
        raise RecordError(500, "RUN_START", "synthetic launch failure")

    with pytest.raises(RecordError, match="synthetic launch failure"):
        ra.approve(job.KIND, tmp_path, record_id, confirm=record_id, approved_by="fixture",
                   spec_confirmation=digest, now=now, start=spawn)
    saved = CS_MAPT_PAIRS.find(CS_MAPT_PAIRS.read(tmp_path), record_id)
    assert saved["status"] == ra.APPROVED
    with pytest.raises(RecordError, match="cannot be retried"):
        ra.retry(job.KIND, tmp_path, record_id, confirm=record_id, approved_by="fixture")

def test_historical_cost_preflight_validates_contiguous_effective_intervals():
    a = {"from_ms": 10, "until_ms": 20, "available_ms": 9, "source_sha256": "c" * 64, "taker_bps": 4}
    b = {**a, "from_ms": 20, "until_ms": 30}
    assert job._constant_terms([a, b], 11, 27, ("taker_bps",)) == {"taker_bps": 4}
    with pytest.raises(ValueError, match="TIME_VARYING_TERMS"):
        job._constant_terms([a, {**b, "taker_bps": 5}], 11, 27, ("taker_bps",))
    with pytest.raises(ValueError, match="GAP_OR_OVERLAP"):
        job._constant_terms([a, {**b, "available_ms": 21}], 11, 27, ("taker_bps",))
