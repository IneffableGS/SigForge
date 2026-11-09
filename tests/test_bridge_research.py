"""/api/research/* bridge: read-only views over the real research stores."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.decision_store import DecisionStore
from sigforge.application.factory import build_paper_app
from sigforge.application.research_evidence_builder import build_research_evidence
from sigforge.application.research_evidence_store import ResearchEvidenceStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import restore_from_ledger
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from tests.test_evidence_qual_slice import TS, _save_result
from tests.test_hg13_research_run_store import _run, _sequence
from tests.test_authorized_decision_to_intent import _chain

API_KEY = "k"
MASTER_DATASET_FIELDS = {"dataset_id", "symbol", "timeframe", "fingerprint", "start_time_utc", "end_time_utc", "row_count", "pit_compliant"}
MASTER_RUN_FIELDS = {"run_id", "dataset_id", "timestamp_utc", "config_fingerprint", "train_window", "val_window", "oos_window", "is_oos_disjoint", "code_version"}
MASTER_EVIDENCE_FIELDS = {"evidence_id", "hypothesis_id", "run_id", "factor_name", "measurement_source", "sample_n", "ic_mean", "ic_ir", "hit_rate", "rolling_ic_stability"}


@pytest.fixture
def sf(tmp_path):
    return build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)


@pytest.fixture
def client(sf):
    return TestClient(create_app(sf, api_key=API_KEY))


def test_empty_stores_give_empty_lists_and_null_certification(client):
    assert client.get("/api/research/datasets").json()["datasets"] == []
    assert client.get("/api/research/runs").json()["runs"] == []
    assert client.get("/api/research/evidence").json()["evidence"] == []
    cert = client.get("/api/research/certification").json()
    assert cert["certification"] is None
    assert cert["certified_candidate"] is None
    pre = client.get("/api/research/pre-registered").json()
    assert pre["hypotheses"] == [] and pre["source"] == "alpha-lifecycle-ledger:absent"
    chain = client.get("/api/research/evidence-chain/H01").json()
    assert chain["evidence_chain"] is None


def test_runs_and_datasets_come_from_the_research_run_store(client, sf):
    sequence = _sequence()
    run = _run(sequence=sequence, produced_at="2026-01-02T00:00:00.000000Z")
    ResearchRunStore.from_root(sf.data_dir / "canonical" / "research_runs").save_run(run, sequence)

    [row] = client.get("/api/research/runs").json()["runs"]
    assert MASTER_RUN_FIELDS <= set(row)
    assert row["run_id"] == run.research_run_id
    assert row["dataset_id"] == run.dataset_identity.dataset_identity_fingerprint
    assert row["train_window"] is None and row["is_oos_disjoint"] is None

    [ds] = client.get("/api/research/datasets").json()["datasets"]
    assert MASTER_DATASET_FIELDS <= set(ds)
    assert ds["fingerprint"] == run.dataset_identity.dataset_sha256
    assert ds["dataset_ref"] == "binance-usdm-1h"
    assert ds["pit_compliant"] is None
    assert ds["row_count"] is None  # identity declares no rows


def test_evidence_comes_from_the_research_evidence_store(client, sf, tmp_path):
    result_store, result_id = _save_result(tmp_path)
    evidence = build_research_evidence(
        result_id, result_store=result_store, producer_identity="evidence-producer", produced_at_utc=TS
    )
    ResearchEvidenceStore.from_root(sf.data_dir / "canonical" / "research_evidence").save(evidence)

    [row] = client.get("/api/research/evidence").json()["evidence"]
    assert MASTER_EVIDENCE_FIELDS <= set(row)
    assert row["evidence_id"] == evidence.research_evidence_id
    assert row["hypothesis_id"] == "hyp-1"
    assert row["measurement_source"] == "measured"
    assert row["rolling_ic_stability"] is None
    assert client.get("/api/research/evidence?hypothesis_id=other").json()["evidence"] == []


def test_certification_projects_a_canonical_decision(client, sf, tmp_path):
    chain = _chain(tmp_path / "chain", now=datetime.now(timezone.utc).replace(microsecond=0))
    root = sf.data_dir / "canonical" / "certification_decisions"
    DecisionStore.from_root(root).write(chain.certification, root / "c1" / "certification_decision.json")

    body = client.get("/api/research/certification").json()
    cert = body["certification"]
    assert cert["status"] == "CERTIFIED"
    assert cert["certification_id"] == chain.certification.decision_id
    assert cert["candidate_id"] == chain.certification.candidate_id
    assert cert["min_production_edge_bps"] == 22.0
    assert cert["certified_by"] is None and cert["cost_model_applied"] is None
    assert body["certified_candidate"] == chain.certification.candidate_id
    assert len(body["decisions"]) == 1


def test_tampered_decision_is_invisible(client, sf, tmp_path):
    chain = _chain(tmp_path / "chain", now=datetime.now(timezone.utc).replace(microsecond=0))
    target = sf.data_dir / "canonical" / "certification_decisions" / "c1" / "certification_decision.json"
    target.parent.mkdir(parents=True)
    target.write_text(chain.certification.model_dump_json().replace("CERTIFIED", "NOT_CERTIFIED", 1), encoding="utf-8")
    assert client.get("/api/research/certification").json()["certification"] is None


def _ledger_with_h01_validating(path):
    ledger = LifecycleLedger(path)
    registry = restore_from_ledger(ledger)
    registry.update_status("H01", "validating", reason_primary="GATE_PASSED", evidence="queued")
    ledger.close()


def _rows(path) -> int:
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]


def test_pre_registered_restores_from_the_ledger_without_writing(client, sf):
    path = sf.data_dir / "alpha_lifecycle.db"
    _ledger_with_h01_validating(path)
    before = _rows(path)
    body = client.get("/api/research/pre-registered").json()
    ids = {h["hypothesis_id"] for h in body["hypotheses"]}
    assert ids == {"H01", "H02", "H03", "H04", "H05"}
    h01 = next(h for h in body["hypotheses"] if h["hypothesis_id"] == "H01")
    assert h01["status"] == "validating"
    assert h01["pre_registered_at_utc"]
    assert h01["max_allowable_tuning_trials"] is None
    assert _rows(path) == before


def test_pre_registered_only_lists_hypotheses_the_ledger_holds(client, sf):
    path = sf.data_dir / "alpha_lifecycle.db"
    LifecycleLedger(path).close()  # empty ledger file
    body = client.get("/api/research/pre-registered").json()
    assert body["hypotheses"] == []
    assert _rows(path) == 0


def test_evidence_chain_uses_ledger_events(client, sf):
    _ledger_with_h01_validating(sf.data_dir / "alpha_lifecycle.db")
    body = client.get("/api/research/evidence-chain/H01").json()
    chain = body["evidence_chain"]
    assert [e["to_status"] for e in chain["lifecycle_events"]] == ["backlog", "validating"]
    assert chain["current_status"] == "validating"
    assert chain["chain_integrity_signature"] is None
    assert chain["regime_stratification"] is None
    assert client.get("/api/research/evidence-chain/HR-C1").json()["evidence_chain"] is None


# Core quant literature library (CHG-2026-11-014): public read-only GETs, a prior not evidence.

def test_literature_list_is_public_and_carries_the_disclaimer(sf):
    public = TestClient(create_app(sf, api_key=API_KEY))  # no key header: GET under /api is public
    body = public.get("/api/research/literature").json()
    assert body["summary"]["papers"] == len(body["papers"]) == 32
    assert body["summary"]["claims_verified"] == 0
    assert "not evidence" in body["disclaimer"]
    paper = next(p for p in body["papers"] if p["paper_id"] == "liu-tsyvinski-wu-2022")
    assert paper["doi"] == "10.1111/jofi.13119" and paper["claims_verified"] is False


def test_literature_detail_and_unknown_id(client):
    detail = client.get("/api/research/literature/corsi-2009").json()
    assert detail["paper"]["paper_id"] == "corsi-2009" and detail["paper"]["note_text"] is None
    assert client.get("/api/research/literature/no-such-paper").json()["paper"] is None


def test_research_reads_the_workspace_not_the_trading_runtime_dir(sf, tmp_path):
    """``serve-trading`` keeps its runtime stores in ``--data-dir`` (the service: ``data/soak_demo``) and
    records the workspace (``--workspace-data-dir``, default ``data``) where the research jobs write; the
    research pages read the workspace, like ``/api/research/screening`` already does."""
    workspace = tmp_path / "workspace"
    app = create_app(sf, api_key=API_KEY)
    app.state.workspace_data_dir = workspace
    client = TestClient(app)

    sequence = _sequence()
    run = _run(sequence=sequence, produced_at="2026-01-02T00:00:00.000000Z")
    ResearchRunStore.from_root(workspace / "research_runs").save_run(run, sequence)
    result_store, result_id = _save_result(tmp_path)
    evidence = build_research_evidence(
        result_id, result_store=result_store, producer_identity="evidence-producer", produced_at_utc=TS
    )
    ResearchEvidenceStore.from_root(workspace / "research_evidence").save(evidence)
    _ledger_with_h01_validating(workspace / "alpha_lifecycle.db")

    assert [r["run_id"] for r in client.get("/api/research/runs").json()["runs"]] == [run.research_run_id]
    assert len(client.get("/api/research/datasets").json()["datasets"]) == 1
    rows = client.get("/api/research/evidence").json()["evidence"]
    assert [r["evidence_id"] for r in rows] == [evidence.research_evidence_id]
    hypotheses = client.get("/api/research/pre-registered").json()["hypotheses"]
    assert "H01" in {h["hypothesis_id"] for h in hypotheses}
    assert client.get("/api/research/evidence-chain/H01").json()["evidence_chain"]["current_status"] == "validating"
    assert not (sf.data_dir / "alpha_lifecycle.db").exists()  # the runtime dir is neither read nor written


# The current research programme: confirmatory tests (the DSR trial count) and the data usage registry,
# read from the tracked registries under docs/ (they are the same for every data dir).


def test_confirmatory_tests_list_the_registry_with_holdout_results(client):
    import json
    from pathlib import Path

    from sigforge.layer7_evolution.research.confirmatory_registry import confirmatory_test_count

    body = client.get("/api/research/confirmatory-tests").json()
    assert body["source"] == "docs/registries/confirmatory_tests.json"
    assert body["count"] == len(body["tests"]) == confirmatory_test_count()
    assert body["not_counted"] and {"unit_id", "reason"} <= set(body["not_counted"][0])
    by_id = {t["unit_id"]: t for t in body["tests"]}
    assert by_id["H-XSEC-4H"]["holdout"] is None  # no two-stage holdout for that unit
    taker = by_id["HO-TAKER-4H"]["holdout"]
    stored = json.loads(
        (Path(__file__).resolve().parents[1] / "docs/research/2026-11-04-holdout-batch-2-holdout-result.json")
        .read_text(encoding="utf-8")
    )["units"]["HO-TAKER-4H"]
    assert taker["segments"] == stored["segments"] and taker["n_periods"] == stored["n_periods"]
    assert taker["net_ci_low_bps"] == stored["net_ci_low_bps"] and taker["verdict"] == stored["verdict"]
    assert taker["result_ref"] == "docs/research/2026-11-04-holdout-batch-2-holdout-result.json"
    # batch 1 keeps its segments inside the unit spec
    assert by_id["HO-FUNDING-7D"]["holdout"]["segments"] == [["2020-09-01", "2025-09-30"]]


def test_confirmatory_tests_fail_closed_to_an_empty_list(client, monkeypatch):
    from sigforge.layer7_evolution.research import confirmatory_registry

    def _untrusted(*_args, **_kwargs):
        raise confirmatory_registry.ConfirmatoryRegistryError("registry unreadable")

    monkeypatch.setattr(confirmatory_registry, "load_confirmatory_tests", _untrusted)
    body = client.get("/api/research/confirmatory-tests").json()
    assert body["tests"] == [] and body["source"] == "confirmatory-registry:error"


def test_data_usage_lists_the_registry(client):
    from sigforge.layer7_evolution.research.data_usage import load_data_usage

    body = client.get("/api/research/data-usage").json()
    assert body["source"] == "docs/registries/data_usage.json"
    assert [e["id"] for e in body["entries"]] == [e["id"] for e in load_data_usage()]
    assert {"id", "family", "symbols", "start", "end", "used_by", "evidence_ref"} <= set(body["entries"][0])


# /api/health governance block: read from its sources, never a hard-coded "NONE".


def test_health_reports_no_certified_candidate_when_none_exists(client):
    from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS

    governance = client.get("/api/health").json()["governance"]
    assert governance["certified_candidate"] is None
    assert governance["certified_candidate_source"] == "certification-decision-store"
    assert governance["real_trading_eligible"] is False  # status view: eligibility is decided per intent
    assert governance["production_min_edge_bps"] == PRODUCTION_MIN_EDGE_BPS


def test_health_reports_the_certified_candidate_from_the_decision_store(client, sf, tmp_path):
    chain = _chain(tmp_path / "chain", now=datetime.now(timezone.utc).replace(microsecond=0))
    root = sf.data_dir / "canonical" / "certification_decisions"
    DecisionStore.from_root(root).write(chain.certification, root / "c1" / "certification_decision.json")

    governance = client.get("/api/health").json()["governance"]
    assert governance["certified_candidate"] == chain.certification.candidate_id
    assert governance["real_trading_eligible"] is False


# Research dataset records: the data integrity records the research jobs write under the workspace
# (data/research/*/integrity.json, data/binance_vision/status.json), summarized as recorded.


def test_dataset_records_summarize_the_workspace_integrity_records(sf, tmp_path):
    import json

    workspace = tmp_path / "workspace"
    holdout = workspace / "research" / "holdout"
    holdout.mkdir(parents=True)
    (holdout / "integrity.json").write_text(json.dumps({
        "started_utc": "2026-11-04T12:22:38+00:00",
        "steps": {
            "klines": {"symbols": 913, "missing": [], "errors": []},
            "index": {"months": 61, "fingerprint": "2b52", "underfilled": []},
            "funding": {"files": 1166, "missing": [["X", "2022-01-01"]], "errors": []},
        },
        "coverage": {"needed_days": 0},
        "member_bar_gaps": [{"symbol": "LUNAUSDT"}],
        "finished_utc": "2026-11-04T12:24:33+00:00",
    }), encoding="utf-8")
    (holdout / "vision.db").write_bytes(b"x" * 10)
    vision = workspace / "binance_vision"
    vision.mkdir(parents=True)
    (vision / "status.json").write_text(json.dumps({"saved": 70, "errors": [], "finished_utc": "2026-11-09T03:14:01+00:00"}), encoding="utf-8")
    (workspace / "research" / "broken").mkdir(parents=True)
    (workspace / "research" / "broken" / "integrity.json").write_text("{not json", encoding="utf-8")

    app = create_app(sf, api_key=API_KEY)
    app.state.workspace_data_dir = workspace
    body = TestClient(app).get("/api/research/dataset-records").json()

    by_record = {r["record"]: r for r in body["records"]}
    assert set(by_record) == {"research/holdout/integrity.json", "binance_vision/status.json", "research/broken/integrity.json"}
    holdout_record = by_record["research/holdout/integrity.json"]
    assert holdout_record["dataset"] == "holdout"
    assert holdout_record["finished_utc"] == "2026-11-04T12:24:33+00:00"
    steps = {s["step"]: s for s in holdout_record["steps"]}
    assert steps["klines"] == {"step": "klines", "symbols": 913, "missing_count": 0, "errors_count": 0}
    assert steps["index"]["fingerprint"] == "2b52" and steps["index"]["underfilled_count"] == 0
    assert steps["funding"]["missing_count"] == 1
    assert holdout_record["summary"] == {"coverage.needed_days": 0, "member_bar_gaps_count": 1}
    assert holdout_record["databases"] == [{"file": "vision.db", "bytes": 10}]
    assert by_record["binance_vision/status.json"]["summary"] == {"saved": 70, "errors_count": 0}
    assert by_record["research/broken/integrity.json"]["error"] == "unreadable"
    assert body["source"] == "workspace-dataset-records"


def test_dataset_records_without_a_workspace_are_empty(sf, tmp_path):
    app = create_app(sf, api_key=API_KEY)
    app.state.workspace_data_dir = tmp_path / "missing"
    body = TestClient(app).get("/api/research/dataset-records").json()
    assert body["records"] == [] and body["count"] == 0
