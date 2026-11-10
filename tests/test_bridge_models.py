"""/api/models and /api/models/evaluations: the runtime forecast registry and the workspace evaluations.

Also: the lifecycle knowledge base and drafts read the research workspace, not the trading runtime's
own data dir (the serve-trading service runs on data/soak_demo; the workspace is data/).
"""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from sigforge.api import bridge_models
from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer7_evolution.alpha.draft import DraftHypothesis, DraftStore

API_KEY = "k"


@pytest.fixture
def sf(tmp_path):
    return build_paper_app(data_dir=tmp_path / "data", static_data=True, with_execution=False)


@pytest.fixture
def client(sf):
    return TestClient(create_app(sf, api_key=API_KEY))


# --- registry -----------------------------------------------------------------------


def test_engine_describe_is_a_read_only_view():
    engine = ForecastEngine()
    engine.configure_ensemble(min_models=2, research_only_models=["kronos-small"])
    engine.set_direction_qualified_models(["structural"])
    engine.set_model_weights({"heuristic": 0.5})
    view = engine.describe()
    assert view == {"registered": [], "research_only": ["kronos-small"], "direction_qualified": ["structural"],
                    "weights": {"heuristic": 0.5}, "min_models": 2}
    view["weights"]["heuristic"] = 9.0
    assert engine.describe()["weights"] == {"heuristic": 0.5}


def test_models_lists_configured_vs_registered_with_roles_and_freeze(client, sf):
    body = client.get("/api/models").json()
    configured = list(sf.settings.forecast.models)
    assert body["configured"] == configured
    assert [m["model_id"] for m in body["models"]] == configured
    registered = set(body["registered"])
    assert registered == set(sf.forecast_engine.describe()["registered"])
    for m in body["models"]:
        assert m["registered"] == (m["model_id"] in registered or m["status"] == "registered")
        assert m["frozen"] == (m["model_id"] in bridge_models.FROZEN_MODEL_IDS)
        if not m["registered"]:
            assert m["role"] is None and m["direction_qualified"] is None
    by_id = {m["model_id"]: m for m in body["models"]}
    if "heuristic" in by_id:
        assert by_id["heuristic"]["frozen"] is False
    if "ml-direction" in by_id:
        assert by_id["ml-direction"]["frozen"] is True
    assert body["freeze"] == {"record": bridge_models.FREEZE_RECORD, "deadline": "2027-01-31"}


def test_models_without_settings_is_empty_not_invented():
    class Bare:
        settings = None
        forecast_engine = None

    body = bridge_models.model_registry(Bare())
    assert body["models"] == [] and body["source"] == "forecast-engine:no-settings"


# --- evaluations ------------------------------------------------------------------------


def _write(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload), encoding="utf-8")


DIRECTION_ROW = {
    "symbol": "BTC/USDT", "horizon": 6, "oos_points": 333, "first_oos_ms": 1764201600000, "last_oos_ms": 1792954800000,
    "model_accuracy": 0.4985, "model_accuracy_wilson95": [0.44, 0.55], "always_up_accuracy": 0.51,
    "momentum_accuracy": 0.5, "majority_accuracy": 0.52, "best_baseline": "majority", "brier_model_raw": 0.2639,
    "brier_climatology": 0.2485, "brier_prequential_calibrated": 0.2479, "mcnemar_p_two_sided": 0.124,
    "trainer_reported_accuracy": 0.9,
}


def test_evaluations_copy_the_workspace_reports(tmp_path):
    research = tmp_path / "research"
    _write(research / "l2_eval_20261026_calibrated" / "report.json", {
        "generated_at_utc": "2026-10-25T20:20:04+00:00",
        "params": {"days": 365, "backend": "lightgbm", "feature_set": "ohlcv", "calibrate": False, "interval": "1h"},
        "datasets": {"BTC/USDT": {"bars": 8759, "first_ms": 1, "last_ms": 2}},
        "results": [DIRECTION_ROW],
    })
    _write(research / "l2_eval_20261024" / "BTCUSDT_h12.json", {
        "generated_at_utc": "2026-10-24T00:00:00+00:00", "params": {"days": 180, "feature_set": "ohlcv"},
        "datasets": {"BTC/USDT": {"bars": 4300}}, "results": [{**DIRECTION_ROW, "horizon": 12}],
    })
    _write(research / "vol_model_eval_20261026.json", {
        "generated_at": "2026-10-25T17:31:47+00:00", "kind": "research evaluation", "model": "HAR-RV",
        "summary": {"symbols": 2, "har_beats_naive_qlike": 2}, "per_symbol": {"ADA/USDT": {}, "BTC/USDT": {}},
    })
    _write(research / "l2_xs_ranker_scan_20261026.json", {
        "generated_at": "2026-10-26T01:58:35+00:00", "governed": False, "cost_bps_per_period_full_turnover": 34.0,
        "quantile": 0.3, "panels": [{"timeframe": "4h", "factors": ["ret_24h"], "oos_from": "2026-02-23",
                                     "ranker": {"gross_bps": -3.42}, "baseline_reversal": {"gross_bps": 1.0},
                                     "coefficients": [1, 2]}],
    })
    _write(research / "latency_20261025" / "latency_baseline_full.json", [{
        "run": 1, "rc": 0, "wall_s": 281.1,
        "stages": [[80.5, "L2 预测 horizon=12 …"], [165.3, "L2 完成 · trend=down · conf=54% · [heuristic=ok, kronos-small=ok]"]],
    }])

    body = bridge_models.model_evaluations(tmp_path)
    newest, older = body["direction"]
    assert newest["id"] == "l2_eval_20261026_calibrated"
    assert newest["params"]["backend"] == "lightgbm" and newest["params"]["days"] == 365
    [row] = newest["results"]
    assert row["brier_model_raw"] == 0.2639 and row["brier_climatology"] == 0.2485
    assert row["feature_set"] == "ohlcv"  # from the report params when the row carries none
    assert "trainer_reported_accuracy" not in row
    assert older["id"] == "l2_eval_20261024" and older["results"][0]["horizon"] == 12
    assert body["volatility"]["symbols"] == ["ADA/USDT", "BTC/USDT"]
    assert body["ranker"]["panels"][0]["ranker"] == {"gross_bps": -3.42}
    assert "coefficients" not in body["ranker"]["panels"][0]
    assert body["skill"] is None
    [lat] = body["latency"]
    assert lat["runs"] == [{"run": 1, "rc": 0, "wall_s": 281.1, "l2_s": 84.8, "model_health": "heuristic=ok, kronos-small=ok"}]


def test_evaluations_without_research_dir_are_empty(tmp_path):
    body = bridge_models.model_evaluations(tmp_path)
    assert body["direction"] == [] and body["latency"] == [] and body["volatility"] is None


def test_evaluations_route_reads_the_workspace(client, sf, tmp_path):
    workspace = tmp_path / "workspace"
    _write(workspace / "research" / "vol_model_eval_20261026.json", {"generated_at": "x", "summary": {"symbols": 1}})
    client.app.state.workspace_data_dir = workspace
    body = client.get("/api/models/evaluations").json()
    assert body["volatility"]["summary"] == {"symbols": 1}


# --- lifecycle reads the workspace -----------------------------------------------------------


def test_recommendations_read_the_workspace_drafts(client, sf, tmp_path):
    workspace = tmp_path / "workspace"
    workspace.mkdir()
    DraftStore(workspace / "alpha_drafts.json").save(
        DraftHypothesis(
            draft_id="DR-WS-1",
            source="funding_zscore",
            expected_direction="long",
            effective_regime="trending",
            falsifiable_ic_range=(-0.01, 0.01),
            invalidation_condition="IC negative for 200 samples",
            name="Workspace draft",
        )
    )
    assert client.get("/api/lifecycle/recommendations").json()["recommendations"] == []
    client.app.state.workspace_data_dir = workspace
    [rec] = client.get("/api/lifecycle/recommendations").json()["recommendations"]
    assert rec["recommendation_id"] == "DR-WS-1"
