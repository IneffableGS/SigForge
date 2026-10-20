"""/api/lifecycle/p3/* bridge: read-only views over real lifecycle stores; writes stay 501."""

from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from sigforge.api import bridge_lifecycle
from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.layer2_forecast.lifecycle import EVENT_SUSPENDED, ModelLifecycleRegistry
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, DraftStore
from sigforge.layer7_evolution.alpha.hypothesis_registry import restore_from_ledger
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger

API_KEY = "k"
AUTH = {"X-API-Key": API_KEY}
MASTER_TRACKER_FIELDS = {
    "hypothesis_id",
    "strategy_identity",
    "symbol",
    "baseline_net_edge_bps",
    "current_realized_edge_bps",
    "decay_rate_pct",
    "half_life_days",
    "decay_status",
    "consecutive_sub_threshold_observations",
    "max_tolerated_sub_threshold",
    "last_evaluated_at_utc",
}


@pytest.fixture
def sf(tmp_path):
    return build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)


@pytest.fixture
def client(sf):
    return TestClient(create_app(sf, api_key=API_KEY))


class _Monitor:
    def __init__(self, snapshots):
        self._snapshots = snapshots

    def snapshot(self, symbol, regime=""):
        return {
            "symbol": symbol,
            "regime": regime or "all",
            "metric": "ic",
            "window_days": 30,
            "min_samples": 10,
            **self._snapshots.get((symbol, regime), {"decay": 0.0, "ic": None, "hit_rate": None, "sample_count": 0}),
        }


def test_decay_empty_runtime_has_no_trackers(client):
    body = client.get("/api/lifecycle/p3/decay").json()
    assert body["decay_trackers"] == []
    assert body["source"] == "alpha-decay-monitor"
    assert body["snapshot"]["sample_count"] == 0
    assert body["symbol"] == "BTC/USDT"


def test_decay_requested_symbol_without_samples_is_insufficient(client):
    [tracker] = client.get("/api/lifecycle/p3/decay?symbol=ETH/USDT").json()["decay_trackers"]
    assert MASTER_TRACKER_FIELDS <= set(tracker)
    assert tracker["decay_status"] == "INSUFFICIENT"
    assert tracker["baseline_net_edge_bps"] is None
    assert tracker["current_realized_edge_bps"] is None
    assert tracker["consecutive_sub_threshold_observations"] is None


def test_decay_trackers_follow_live_alpha_pairs_and_halt_threshold(client, sf, monkeypatch):
    sf.alpha_decay_monitor = _Monitor(
        {
            ("SOL/USDT", "trending"): {"decay": -0.2, "ic": -0.2, "hit_rate": 0.4, "sample_count": 25},
            ("BTC/USDT", ""): {"decay": 0.1, "ic": 0.1, "hit_rate": 0.55, "sample_count": 40},
        }
    )
    monkeypatch.setattr(
        bridge_lifecycle, "_live_alpha_pairs", lambda _sf, _w: [("SOL/USDT", "trending"), ("BTC/USDT", "")]
    )
    trackers = {t["tracker_id"]: t for t in client.get("/api/lifecycle/p3/decay").json()["decay_trackers"]}
    assert trackers["SOL/USDT|trending"]["decay_status"] == "DECAYING"
    assert trackers["SOL/USDT|trending"]["halt_threshold"] == sf.settings.alpha.decay_halt_threshold
    assert trackers["BTC/USDT|all"]["decay_status"] == "HEALTHY"
    assert trackers["BTC/USDT|all"]["ic"] == 0.1


def test_decay_without_monitor_reports_not_wired(client, sf):
    sf.alpha_decay_monitor = None
    body = client.get("/api/lifecycle/p3/decay").json()
    assert body["decay_trackers"] == []
    assert body["source"] == "alpha-decay-monitor:not-wired"


def test_drift_has_no_fabricated_metrics(client):
    body = client.get("/api/lifecycle/p3/drift").json()
    assert body["drift_metrics"] == []
    assert body["drift_monitor"]["available"] is False
    assert body["model_lifecycle"] == []


def test_drift_lists_real_model_lifecycle_state(client, sf):
    registry = ModelLifecycleRegistry(sf.data_dir / "model_governance" / "model_lifecycle.db")
    registry.init(operator="ops")
    registry.record_event("ml-direction-BTC-h6", EVENT_SUSPENDED, reason="drift review", operator="ops")
    [model] = client.get("/api/lifecycle/p3/drift").json()["model_lifecycle"]
    assert model["model_id"] == "ml-direction-BTC-h6"
    assert model["lifecycle_state"] == "suspended"
    assert model["health"] is None


def _ledger_rows(path) -> int:
    with sqlite3.connect(path) as conn:
        return conn.execute("SELECT COUNT(*) FROM lifecycle_events").fetchone()[0]


def test_knowledge_base_empty_without_ledger(client):
    body = client.get("/api/lifecycle/p3/knowledge-base").json()
    assert body["knowledge"] == []
    assert body["source"] == "alpha-lifecycle-ledger:absent"


def test_knowledge_base_lists_falsified_hypotheses_without_writing(client, sf):
    path = sf.data_dir / "alpha_lifecycle.db"
    ledger = LifecycleLedger(path)
    registry = restore_from_ledger(ledger)
    registry.update_status("H01", "killed", reason_primary="IC_BELOW_RANGE", evidence="oos ic -0.03 over 240 samples")
    ledger.close()
    before = _ledger_rows(path)

    body = client.get("/api/lifecycle/p3/knowledge-base").json()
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
    assert client.get("/api/lifecycle/p3/recommendations").json()["recommendations"] == []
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
    body = client.get("/api/lifecycle/p3/recommendations").json()
    [rec] = body["recommendations"]
    assert rec["recommendation_id"] == "DR-W2-1"
    assert rec["approval_status"] == "PENDING_HUMAN_APPROVAL"
    assert rec["requires_human_approval"] is True
    assert rec["parent_hypothesis_id"] == "H01"
    assert rec["target_regime"] == "trending"
    assert rec["expected_improvement"] is None
    assert body["source"] == "alpha-draft-store"


@pytest.mark.parametrize("path", ["/api/lifecycle/p3/decay-record", "/api/lifecycle/p3/recommendations/approve"])
def test_lifecycle_writes_stay_not_wired(client, path):
    with TestClient(client.app) as anon:
        assert anon.post(path, json={}).status_code == 401
    res = client.post(path, json={"hypothesis_id": "H01", "realized_net_edge_bps": 30}, headers=AUTH)
    assert res.status_code == 501
    assert res.json()["detail"].startswith("NOT_WIRED")
