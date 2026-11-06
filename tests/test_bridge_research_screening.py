"""Research screening view (owner 2026-11-05 "筛选"; CHG-2026-11-021): index membership, preregistered units'
progress, discovery batch results and candidate counts, read-only."""
from __future__ import annotations

import json

from fastapi.testclient import TestClient

from sigforge.api.app import create_app
from sigforge.application.factory import build_paper_app


def _client(tmp_path):
    data_dir = tmp_path / "data"
    sf = build_paper_app(data_dir=data_dir, static_data=True, with_execution=False)
    return TestClient(create_app(sf, api_key="k")), data_dir


def _write(path, body):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(body), encoding="utf-8")


def test_screening_reports_units_batches_and_counts_without_inventing_the_missing_index(tmp_path):
    client, data_dir = _client(tmp_path)
    _write(data_dir / "research" / "single_evaluations" / "status.json", {
        "finished_utc": "2026-11-05T02:40:04+00:00",
        "units": [{"unit_id": "H-FUND-4H", "state": "WAITING", "progress": 58, "required": 360,
                   "projected_completion": "2027-01-06"},
                  {"unit_id": "H-TAKER-4H", "state": "WITHDRAWN", "amendment": "UNIT-WITHDRAWAL-2026-11-04"}]})
    _write(data_dir / "research" / "factor_screen_discovery-b4-1104.json", {
        "generated_at": "2026-11-04T08:00:00+00:00", "batch_id": "DISCOVERY-B4-1104", "number_of_trials": 29,
        "results": [{"factor": "mom_28d", "direction": "long", "status": "SCREENED", "n_periods": 140,
                     "rank_ic_mean": 0.01, "scaled_net_boot_lo_bps": -3.0, "scaled_net_boot_hi_bps": 5.0,
                     "net_turnover_scaled_bps": 1.0, "deflated_sharpe_probability": 0.2, "extra": "dropped"}]})
    body = client.get("/api/research/screening").json()
    assert [u["unit_id"] for u in body["units"]] == ["H-FUND-4H", "H-TAKER-4H"]
    batch = body["discovery"][0]
    assert (batch["batch_id"], batch["number_of_trials"], batch["results"][0]["factor"]) == (
        "DISCOVERY-B4-1104", 29, "mom_28d")
    assert "extra" not in batch["results"][0]
    assert body["index"]["status"] == "UNAVAILABLE" and body["index"]["members"] == []
    assert isinstance(body["confirmatory_tests"], int) and isinstance(body["certified_candidates"], int)
    assert body["research_universe"]["status"] == "NOT_BUILT"


def test_screening_is_a_public_read(tmp_path):
    client, _ = _client(tmp_path)
    assert client.get("/api/research/screening").status_code == 200
