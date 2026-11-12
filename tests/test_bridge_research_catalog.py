"""Research-object bridge reads: the main line, factors, the exploration ledger, strategies, model experiments."""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app

ROUTES = ("/api/research/workflow", "/api/research/factors", "/api/research/exploration-ledger",
          "/api/research/strategies", "/api/models/experiments")


def _client(tmp_path):
    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key="k")), data_dir


def _write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")


@pytest.mark.parametrize("route", ROUTES)
def test_every_collection_route_is_a_public_read_that_survives_an_empty_data_dir(tmp_path, route):
    client, _ = _client(tmp_path)
    response = client.get(route)  # no API key
    assert response.status_code == 200 and response.json()["source"]


def test_factors_list_the_library_and_detail_follows_the_entry(tmp_path):
    client, data_dir = _client(tmp_path)
    _write(data_dir / "research" / "factor_screen_discovery-weekly-20261108.json", {
        "batch_id": "DISCOVERY-WEEKLY-20261108", "generated_at": "2026-11-08T02:00:02+00:00", "spec_sha256": "ab" * 32,
        "results": [{"library_entry": "LOWVOL-28D-1W", "factor": "vol_28d", "status": "OK", "n_periods": 304,
                     "net_turnover_scaled_bps": 18.3, "scaled_net_boot_lo_bps": -64.0,
                     "deflated_sharpe_probability": 0.02}]})
    body = client.get("/api/research/factors").json()
    library = json.loads(open("config/research/discovery/factor_library.json", encoding="utf-8").read())
    assert [e["id"] for e in body["entries"]] == [e["id"] for e in library["entries"]]
    lowvol = next(e for e in body["entries"] if e["id"] == "LOWVOL-28D-1W")
    assert lowvol["status"] == "SCREENED" and lowvol["latest_screen"]["net_turnover_scaled_bps"] == 18.3
    assert lowvol["definition"]["formula"]

    detail = client.get("/api/research/factors/LOWVOL-28D-1W").json()
    assert detail["id"] == "LOWVOL-28D-1W" and len(detail["screens"]) == 1
    assert detail["diagnostics"]["status"] == "NOT_AVAILABLE"
    assert {"unit_id": "H-LOWVOL-1W", "via": "declared_factor"} in detail["links"]["units"]
    assert "S5-ML-GBM-1W" in detail["links"]["models"]  # the tracked S5 spec lists vol_28d among its features


def test_unknown_ids_are_404(tmp_path):
    client, _ = _client(tmp_path)
    factor = client.get("/api/research/factors/NOPE")
    strategy = client.get("/api/research/strategies/NOPE")
    assert (factor.status_code, factor.json()["detail"]) == (404, "UNKNOWN_FACTOR_ENTRY")
    assert (strategy.status_code, strategy.json()["detail"]) == (404, "UNKNOWN_STRATEGY")
    assert client.get("/api/research/factors/..%2F..%2Fsecrets").status_code == 404


def test_strategies_never_carry_tiers_or_capital(tmp_path):
    client, data_dir = _client(tmp_path)
    _write(data_dir / "research" / "incubation" / "s4-newperp-fade_holdout.json", {
        "strategy_id": "S4-NEWPERP-FADE", "evaluated_at": "2026-11-05T17:26:08+00:00", "decision": "ENTER_TIER0",
        "summary": {"events": 131, "mean_net": 0.079, "mean_net_2x_cost": 0.077, "p_positive_2x_cost": 0.066}})
    body = client.get("/api/research/strategies").json()
    rows = {r["strategy_id"]: r for r in body["strategies"]}
    s4 = rows["S4-NEWPERP-FADE"]
    assert s4["kind"] == "event" and s4["evidence"]["decision"] == "ENTER_TIER0"
    assert s4["evidence"]["sample"] == {"unit": "event", "n": 131} and s4["scope"]["sleeve_id"] == "S4"
    text = json.dumps(body) + json.dumps(client.get("/api/research/workflow").json())
    assert all(word not in text for word in ('"tier"', "equity_usdt", "stop_usdt", "gross_cap_usdt"))
    detail = client.get("/api/research/strategies/S4-NEWPERP-FADE").json()
    assert detail["spec_fields"]["decision_rule"] and detail["series"] is None


def test_experiments_and_ledger_read_what_the_jobs_wrote(tmp_path):
    client, data_dir = _client(tmp_path)
    ledger = data_dir / "research" / "discovery" / "exploration_ledger.jsonl"
    ledger.parent.mkdir(parents=True)
    ledger.write_text(json.dumps({"unit_id": "S5-ML-GBM-1W", "utc_day": "2026-11-05", "tests_conducted": 1}) + "\n",
                      encoding="utf-8")
    view = client.get("/api/research/exploration-ledger").json()
    assert view["total"] == 1 and view["batches"][0]["kind"] == "strategy" and view["stat_kind"] == "EXPLORATORY"
    experiments = client.get("/api/models/experiments").json()["experiments"]
    s5 = next(e for e in experiments if e["strategy_id"] == "S5-ML-GBM-1W")
    assert [t["trial"] for t in s5["trials"]] == ["S5-RIDGE", "S5-GBM-D3", "S5-GBM-D5"]
    assert all(t["summary"] is None and t["series"] == [] for t in s5["trials"])  # declared, no evidence in this dir
    assert "vol_28d" in s5["feature_factor_ids"] and s5["decision"] is None
