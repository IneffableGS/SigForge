"""/api/lifecycle/* bridge: read-only views over real lifecycle stores; writes stay 501. The decay and drift
views were removed 2026-11-11 (CHG-2026-11-066)."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from sigforge.api import bridge_lifecycle
from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, DraftStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import restore_from_ledger
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

API_KEY = "k"
AUTH = {"X-API-Key": API_KEY}


@pytest.fixture
def sf(tmp_path):
    return build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)


@pytest.fixture
def client(sf):
    return TestClient(create_app(sf, api_key=API_KEY))


@pytest.mark.parametrize("method, path", [("GET", "/api/lifecycle/decay"), ("POST", "/api/lifecycle/decay-record"),
                                          ("GET", "/api/lifecycle/drift")])
def test_the_decay_and_model_lifecycle_routes_are_gone(client, method, path):
    # owner 2026-11-11: the decay and model-lifecycle panels had no data; removed with their routes (CHG-2026-11-066)
    assert client.request(method, path, headers=AUTH).status_code == 404


def _ledger_rows(path) -> int:
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]


def test_knowledge_base_empty_without_ledger(client):
    body = client.get("/api/lifecycle/knowledge-base").json()
    assert body["knowledge"] == []
    assert body["source"] == "alpha-lifecycle-ledger:absent"


def test_knowledge_base_lists_falsified_hypotheses_without_writing(client, sf):
    path = sf.data_dir / "alpha_lifecycle.db"
    ledger = LifecycleLedger(path)
    registry = restore_from_ledger(ledger)
    registry.update_status("H01", "killed", reason_primary="IC_BELOW_RANGE", evidence="oos ic -0.03 over 240 samples")
    ledger.close()
    before = _ledger_rows(path)

    body = client.get("/api/lifecycle/knowledge-base").json()
    [entry] = body["knowledge"]
    assert entry["hypothesis_id"] == "H01"
    assert entry["factor_name"] == "funding_zscore"
    assert entry["failure_category"] == "IC_BELOW_RANGE"
    assert entry["rejection_root_cause"] == "oos ic -0.03 over 240 samples"
    assert entry["forbidden_parameter_space"] is None
    assert "IC_BELOW_RANGE" in body["deaths_by_reason"]
    assert any(s["source"] == "funding_zscore" and s["killed_count"] == 1 for s in body["sources_exhausted"])
    assert _ledger_rows(path) == before


def test_recommendations_are_pending_drafts(client, sf):
    assert client.get("/api/lifecycle/recommendations").json()["recommendations"] == []
    DraftStore(sf.data_dir / "alpha_drafts.json").save(
        DraftHypothesis(
            draft_id="DR-W2-1",
            source="funding_zscore",
            expected_direction="long",
            effective_regime="trending",
            falsifiable_ic_range=(-0.01, 0.01),
            invalidation_condition="IC negative for 200 samples",
            name="Funding reversion in trends",
            rationale="conditioning on trend regime",
            extends_prior="H01",
        )
    )
    body = client.get("/api/lifecycle/recommendations").json()
    [rec] = body["recommendations"]
    assert rec["recommendation_id"] == "DR-W2-1"
    assert rec["approval_status"] == "PENDING_HUMAN_APPROVAL"
    assert rec["requires_human_approval"] is True
    assert rec["parent_hypothesis_id"] == "H01"
    assert rec["target_regime"] == "trending"
    assert rec["expected_improvement"] is None
    assert body["source"] == "alpha-draft-store"


@pytest.mark.parametrize("path", ["/api/lifecycle/recommendations/approve"])
def test_lifecycle_writes_stay_not_wired(client, path):
    with TestClient(client.app) as anon:
        assert anon.post(path, json={}).status_code == 401
    res = client.post(path, json={"hypothesis_id": "H01", "realized_net_edge_bps": 30}, headers=AUTH)
    assert res.status_code == 501
    assert res.json()["detail"].startswith("NOT_WIRED")
