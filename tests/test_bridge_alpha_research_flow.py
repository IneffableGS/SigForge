"""The alpha research flow over the bridge, against real stores in a tmp workspace.

* GET  /api/research/pre-registered carries each hypothesis's lifecycle events and its latest
  `sf alpha validate` record (EvaluationLedger kind=alpha_validation), read-only.
* POST /api/lifecycle/drafts is the REST twin of `sf alpha draft`: contract + killed-hypothesis
  memory check, then a PENDING DraftStore entry; approval stays `sf alpha approve` (CLI).
* GET  /api/audit/log pages the persisted event bus / decision ledger, read-only, key-protected.
"""

from __future__ import annotations

import asyncio
import sqlite3

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.core.events.base import Event
from sigforge.layer7_evolution.alpha.draft import DraftStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import restore_from_ledger
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    read_validation_evidence,
    record_validation_evidence,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.event_store import SQLiteEventStore

API_KEY = "k"
AUTH = {"X-API-Key": API_KEY}


@pytest.fixture
def sf(tmp_path):
    return build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)


@pytest.fixture
def client(sf):
    return TestClient(create_app(sf, api_key=API_KEY), headers=AUTH)


def _kill_h01(sf) -> None:
    ledger = LifecycleLedger(sf.data_dir / "alpha_lifecycle.db")
    registry = restore_from_ledger(ledger)
    registry.update_status("H01", "validating", reason_primary="SAMPLE_INSUFFICIENT", evidence="queued")
    registry.update_status("H01", "killed", reason_primary="IC_BELOW_RANGE", evidence="gate verdict=killed")
    ledger.close()


def _evidence(hypothesis_id: str, ic: float, ts: str) -> ValidationEvidence:
    return ValidationEvidence(
        hypothesis_id=hypothesis_id,
        ic_mean=ic,
        ic_ir=ic * 3,
        sample_n=210,
        verdict_status="killed",
        judgment="falsified",
        ic_method="cross_sectional_pearson",
        factor_id="funding_zscore",
        normalized_ic_mean=ic,
        normalized_ic_ir=ic * 3,
        falsifiable_ic_range=(-0.02, 0.02),
        failed_checks=["falsifiable_ic_range", "ic_mean"],
        ic_series=[ic] * 210,
        timestamp=ts,
        declared_regime="all",
        measured_regime="all",
        measurement_source="measured",
        window_returns=[0.001] * 210,
        horizon="4h",
    )


# --- pre-registered: validation evidence + events ------------------------------------


def test_read_validation_evidence_is_read_only_and_tolerates_missing_files(tmp_path):
    assert read_validation_evidence(tmp_path / "absent.db") == {}
    assert not (tmp_path / "absent.db").exists()
    sqlite3.connect(tmp_path / "other.db").close()  # a file without evaluation_entries
    assert read_validation_evidence(tmp_path / "other.db") == {}


def test_pre_registered_carries_latest_validation_and_events(client, sf):
    _kill_h01(sf)
    eval_path = sf.data_dir / "sigforge_evaluation.db"
    ledger = EvaluationLedger(eval_path)
    record_validation_evidence(ledger, _evidence("H01", 0.004, "2026-09-20T02:00:00+00:00"))
    record_validation_evidence(ledger, _evidence("H01", 0.0135, "2026-09-20T02:33:36+00:00"))
    before = eval_path.read_bytes()

    body = client.get("/api/research/pre-registered").json()
    h01 = next(h for h in body["hypotheses"] if h["hypothesis_id"] == "H01")
    assert [e["to_status"] for e in h01["lifecycle_events"]] == ["backlog", "validating", "killed"]
    assert h01["lifecycle_events"][-1]["reason_primary"] == "IC_BELOW_RANGE"
    assert h01["validation_count"] == 2
    v = h01["validation"]
    assert v["ic_mean"] == 0.0135 and v["sample_n"] == 210 and v["verdict_status"] == "killed"
    assert v["failed_checks"] == ["falsifiable_ic_range", "ic_mean"]
    assert v["falsifiable_ic_range"] == [-0.02, 0.02]
    assert v["ic_series_n"] == 210 and v["window_returns_n"] == 210
    assert "ic_series" not in v and "window_returns" not in v
    h02 = next(h for h in body["hypotheses"] if h["hypothesis_id"] == "H02")
    assert h02["validation"] is None and h02["validation_count"] == 0
    assert body["validation_source"].startswith("evaluation-ledger:")
    assert eval_path.read_bytes() == before


def test_knowledge_base_takes_the_death_ic_from_the_latest_validation(client, sf):
    _kill_h01(sf)
    eval_path = sf.data_dir / "sigforge_evaluation.db"
    record_validation_evidence(EvaluationLedger(eval_path), _evidence("H01", 0.0135, "2026-09-20T02:33:36+00:00"))
    before = eval_path.read_bytes()
    [entry] = client.get("/api/lifecycle/knowledge-base").json()["knowledge"]
    assert entry["hypothesis_id"] == "H01"
    assert entry["ic_mean"] == 0.0135 and entry["normalized_ic_mean"] == 0.0135
    assert entry["measured_regime"] == "all"
    assert eval_path.read_bytes() == before


def test_pre_registered_without_an_evaluation_ledger_creates_none(client, sf):
    _kill_h01(sf)
    eval_path = sf.data_dir / "sigforge_evaluation.db"
    if eval_path.exists():  # the paper app may own one; it must not gain rows from a GET
        before = eval_path.read_bytes()
        client.get("/api/research/pre-registered")
        assert eval_path.read_bytes() == before
    else:
        client.get("/api/research/pre-registered")
        assert not eval_path.exists()


# --- drafts ---------------------------------------------------------------------------

DRAFT = {
    "source": "funding_zscore",
    "expected_direction": "short",
    "effective_regime": "trending",
    "falsifiable_ic_range": [-0.01, 0.01],
    "invalidation_condition": "IC inside [-0.01, 0.01] over 200 samples",
    "name": "Funding extremes in trends",
    "rationale": "crowded funding mean-reverts faster in trends",
    "author_of_record": "owner",
    "symbol": "BTC/USDT",
}


def test_draft_needs_the_key(sf):
    anon = TestClient(create_app(sf, api_key=API_KEY))
    assert anon.post("/api/lifecycle/drafts", json=DRAFT).status_code == 401


def test_draft_dry_run_checks_without_saving(client, sf):
    body = client.post("/api/lifecycle/drafts", json={**DRAFT, "dry_run": True}).json()
    assert body["saved"] is False and body["dry_run"] is True and body["blocked_by"] == []
    assert body["contract"] == {"ok": True, "failed": []}
    assert body["memory"]["collides"] is False
    assert not (sf.data_dir / "alpha_drafts.json").exists()


def test_draft_saves_pending_and_shows_in_recommendations(client, sf):
    body = client.post("/api/lifecycle/drafts", json=DRAFT).json()
    assert body["saved"] is True and body["draft_id"].startswith("DR-")
    assert any(step.startswith(f"sf alpha approve {body['draft_id']}") for step in body["next_steps"])
    [stored] = DraftStore(sf.data_dir / "alpha_drafts.json").all()
    assert stored.draft_id == body["draft_id"]
    assert stored.review_state.value == "pending"
    assert stored.falsifiable_ic_range == (-0.01, 0.01)
    [rec] = client.get("/api/lifecycle/recommendations").json()["recommendations"]
    assert rec["recommendation_id"] == body["draft_id"]
    assert rec["approval_status"] == "PENDING_HUMAN_APPROVAL"


def test_incomplete_or_anonymous_draft_is_not_saved(client, sf):
    body = client.post("/api/lifecycle/drafts", json={**DRAFT, "effective_regime": "sideways",
                                                      "invalidation_condition": " ", "author_of_record": ""}).json()
    assert body["saved"] is False
    assert set(body["contract"]["failed"]) == {"effective_regime", "invalidation_condition"}
    assert body["blocked_by"] == ["contract", "author_of_record"]
    assert not (sf.data_dir / "alpha_drafts.json").exists()


def test_repeat_of_a_killed_hypothesis_is_blocked_unless_it_extends_it(client, sf):
    _kill_h01(sf)  # H01 = funding_zscore / trending, killed
    ledger_before = (sf.data_dir / "alpha_lifecycle.db").read_bytes()
    blocked = client.post("/api/lifecycle/drafts", json=DRAFT).json()
    assert blocked["saved"] is False and blocked["blocked_by"] == ["memory"]
    assert blocked["memory"]["killed_hypothesis_ids"] == ["H01"]
    extended = client.post("/api/lifecycle/drafts", json={**DRAFT, "extends_prior": "H01"}).json()
    assert extended["saved"] is True and extended["memory"]["reason_primary"] == "EXTENDS_PRIOR"
    assert (sf.data_dir / "alpha_lifecycle.db").read_bytes() == ledger_before


# --- audit log ------------------------------------------------------------------------


def test_audit_log_needs_the_key(sf):
    anon = TestClient(create_app(sf, api_key=API_KEY))
    assert anon.get("/api/audit/log").status_code == 401


def test_audit_log_pages_the_decision_ledger_newest_first(client, sf):
    ledger = DecisionLedger(sf.data_dir / "sigforge_decision_ledger.db")
    for i in range(5):
        ledger.append(correlation_id=f"c{i}", stage="ALPHA_GATE" if i % 2 else "TRADE_INTENT",
                      payload={"allowed": False, "i": i, "blob": "x" * 3000})
    body = client.get("/api/audit/log?stream=decisions&limit=2&offset=1").json()
    assert body["total"] == 5 and body["kinds"] == {"TRADE_INTENT": 3, "ALPHA_GATE": 2}
    assert [r["correlation_id"] for r in body["items"]] == ["c3", "c2"]
    first = body["items"][0]
    assert first["payload_chars"] > len(first["payload_preview"]) == 2000
    assert body["integrity"].startswith("append-only by convention")
    gates = client.get("/api/audit/log?stream=decisions&kind=ALPHA_GATE").json()
    assert gates["total"] == 2 and {r["kind"] for r in gates["items"]} == {"ALPHA_GATE"}


def test_audit_log_reads_the_event_store(client, sf):
    store = SQLiteEventStore(sf.data_dir / "sigforge_events.db")
    asyncio.run(store.append(Event(event_type="forecast", trace_id="t1", source="layer2_forecast.engine",
                                   payload={"symbol": "BTC/USDT"})))
    body = client.get("/api/audit/log?stream=events").json()
    assert body["total"] >= 1
    item = next(r for r in body["items"] if r["kind"] == "forecast")
    assert item["origin"] == "layer2_forecast.engine" and "BTC/USDT" in item["payload_preview"]


def test_audit_log_missing_store_is_empty_and_not_created(client, sf):
    path = sf.data_dir / "sigforge_decision_ledger.db"
    if path.exists():
        path.unlink()
    body = client.get("/api/audit/log?stream=decisions").json()
    assert body["items"] == [] and body["total"] == 0 and body["source"].endswith(":absent")
    assert not path.exists()
    assert client.get("/api/audit/log?limit=500").status_code == 422
