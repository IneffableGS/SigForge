"""Isolated unit tests for rolling walk-forward StatArb, breakdown exits, trial accounting & authoring."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api.bridge_research_authoring import router as authoring_router
from sigforge.application import research_authoring as ra
from sigforge.application import research_diagnostics_view as rdv
from sigforge.application.exploratory_result_adapter import adapt_exploratory_result
from sigforge.layer7_evolution.research import stat_arb_portfolio_job as sapj
from sigforge.layer7_evolution.research.stat_arb_portfolio import (
    RollingWalkForwardSpec,
    run_rolling_walk_forward_portfolio,
)
from tests.research_fixtures import build_research_store

DAY_MS = 86_400_000


def _make_regime_switching_universe() -> tuple[np.ndarray, dict[str, np.ndarray], dict[str, np.ndarray]]:
    rng = np.random.default_rng(101)
    n = 260
    ts = 1_672_531_200_000 + np.arange(n, dtype=np.int64) * DAY_MS

    # Base random walks
    x1 = 100.0 + np.cumsum(rng.normal(0.0, 0.6, size=n))
    x2 = 80.0 + np.cumsum(rng.normal(0.0, 0.5, size=n))

    # Pair 1 (Y1/X1): tightly cointegrated in [0, 140), then breaks down into diverging trend in [140, 260)
    u1 = np.zeros(n, dtype=np.float64)
    e1 = rng.normal(0.0, 0.25, size=n)
    for t in range(1, n):
        u1[t] = 0.55 * u1[t - 1] + e1[t]
    y1 = np.empty(n, dtype=np.float64)
    y1[:140] = 10.0 + 1.3 * x1[:140] + u1[:140]
    y1[140:] = y1[139] + np.cumsum(rng.normal(1.2, 1.5, size=n - 140))

    # Pair 2 (Y2/X2): persistently cointegrated across full sample with oscillatory mean-reversion
    u2 = np.zeros(n, dtype=np.float64)
    e2 = rng.normal(0.0, 0.35, size=n)
    for t in range(1, n):
        u2[t] = 0.60 * u2[t - 1] + e2[t] + 0.4 * np.sin(t / 5.0)
    y2 = 15.0 + 1.2 * x2 + u2

    # Unrelated noise + reuse anomaly ANTUSDT + zero-volume symbol
    ind = 60.0 + np.cumsum(rng.normal(0.0, 1.0, size=n))
    ant = 5.0 + np.cumsum(rng.normal(0.0, 0.05, size=n))
    prices = {
        "Y1USDT": np.maximum(y1, 5.0),
        "X1USDT": np.maximum(x1, 5.0),
        "Y2USDT": np.maximum(y2, 5.0),
        "X2USDT": np.maximum(x2, 5.0),
        "INDUSDT": np.maximum(ind, 5.0),
        "ANTUSDT": np.maximum(ant, 1.0),
    }
    volumes = {k: np.full(n, 1e7, dtype=np.float64) for k in prices}
    volumes["INDUSDT"][:10] = 0.0  # pre-listing zero volume bars
    return ts, prices, volumes


def test_rolling_walk_forward_breakdown_exit_trial_accounting_and_envelope() -> None:
    ts, prices, volumes = _make_regime_switching_universe()
    funding = {
        sym: [(int(t), 0.0001) for t in ts[::1]]
        for sym in ("Y1USDT", "X1USDT", "Y2USDT", "X2USDT")
    }
    spec = RollingWalkForwardSpec(
        train_window=90,
        test_window=50,
        max_pairs=3,
        max_half_life=30.0,
        zscore_window=15,
        entry_z=1.5,
        exit_z=0.3,
        stop_z=3.0,
        breakdown_adf_window=40,
        breakdown_check_every=3,
        breakdown_significance="5%",
        cooldown_bars=8,
        use_log_prices=False,
        allocation_method="inverse_vol",
        max_weight_per_pair=0.6,
        cost_bps_per_side=8.5,
        n_boot=100,
        seed=0,
    )

    res = run_rolling_walk_forward_portfolio(
        ts,
        prices,
        spec=spec,
        volumes_by_symbol=volumes,
        funding_by_symbol=funding,
        record_id="SA-TEST-01",
    )

    assert res["stat_kind"] == "EXPLORATORY"
    assert res["authorizes_orders"] is False
    assert res["mode"] == "rolling_walk_forward"
    assert res["data_hygiene"]["excluded_reuse_symbols"] == ["ANTUSDT"]
    assert res["data_hygiene"]["excluded_zero_or_null_volume_rows"] == 10
    assert len(res["windows"]) >= 3
    assert res["summary"]["periods"] == len(ts) - 1 - spec.train_window

    # Full candidate trial accounting: DSR & exploration_accounting MUST count ALL candidate pairs screened
    total_screened = sum(w["candidate_pairs_tested"] for w in res["windows"])
    assert total_screened >= 20
    assert res["total_candidate_pairs_screened"] == total_screened
    assert res["exploration_accounting"]["tests_conducted"] == total_screened
    assert res["exploration_accounting"]["exploratory_stat"]["stat_kind"] == "EXPLORATORY"
    dsr_block = res["validation_diagnostics"]["deflated_sharpe"]
    assert dsr_block["number_of_trials"] == total_screened
    assert dsr_block["trial_count_source"] == "MAX_CALLER_AND_SCREENED_PAIRS"
    assert res["pbo_diagnostics"]["reason"] == "ROLLING_CONSTITUENTS_NOT_CONFIGS"
    assert res["pbo_diagnostics"]["pbo"] is None

    # Breakdown / stop exit mechanism & cost stress verified
    exits = res["summary"]["exit_reason_counts"]
    assert (exits["cointegration_breakdown"] + exits["stop_z"] + exits["mean_revert"]) > 0
    if res["summary"]["total_cost"] > 0:
        assert res["summary"]["total_return_2x_cost"] < res["summary"]["total_return"]
    assert res["funding_diagnostics"]["funding_interval_source"] == "inferred"
    assert res["funding_diagnostics"]["schema_mutation"] is False

    # Result adapter envelope compatibility
    env = adapt_exploratory_result(res)
    assert env.engine_id == "stat_arb_portfolio/1"
    assert env.stat_kind == "EXPLORATORY"
    assert env.authorizes_orders is False
    assert env.lineage.quality_report_hash is not None
    assert env.validation_protocol.protocol == "causal_rolling_walk_forward_stat_arb/1"


def test_stat_arb_authoring_lifecycle_and_hardened_diagnostics_screen(tmp_path: Path) -> None:
    rdv.clear_stat_arb_screen_cache()
    build_research_store(tmp_path)
    now = datetime(2023, 7, 12, tzinfo=timezone.utc)

    # 1. Dry-run & submit stat_arb_portfolio through canonical owner-approved one-shot authoring loop
    payload = {
        "name": "Rolling StatArb Fixture",
        "mode": "rolling_walk_forward",
        "start": "2022-01-01",
        "end": "2023-06-30",
        "universe_top_n": 4,
        "train_window": 90,
        "test_window": 60,
        "max_pairs": 3,
        "submitted_by": "researcher",
    }
    report = ra.check("stat_arb_portfolio", tmp_path, payload, now=now)
    assert report["coverage"]["available"] is True
    assert report["estimated_candidate_trials"] >= 6

    rec = ra.submit("stat_arb_portfolio", tmp_path, payload, now=now)
    rid = rec["record_id"]
    assert rid.startswith("SA-")
    assert rec["status"] == ra.PROPOSED

    # Execute run_spec offline and verify ExplorationRecord + result envelope
    result, exp_records = sapj.run_spec(tmp_path, rid, rec["name"], rec["spec"], rec["spec_sha256"])
    assert len(exp_records) == 1
    assert exp_records[0].tests_conducted == result["total_candidate_pairs_screened"]
    assert result["stat_kind"] == "EXPLORATORY"
    assert result["authorizes_orders"] is False

    # 2. Hardened GET /api/research/diagnostics/stat-arb/screen:
    #    - Live bounded scan reports truncation metadata, hygiene, and populates cache
    app = FastAPI()
    app.state.workspace_data_dir = tmp_path
    app.include_router(authoring_router)
    client = TestClient(app)

    r1 = client.get("/api/research/diagnostics/stat-arb/screen?max_pairs=5&min_obs=80&max_symbols=3")
    assert r1.status_code == 200
    b1 = r1.json()
    assert b1["status"] == "SCREENED"
    assert b1["source"] == "live_bounded_scan"
    assert b1["cache_hit"] is False
    assert b1["symbols_scanned"] == 3
    assert b1["universe_scanned_cap"] == 3
    assert b1["universe_truncated"] is True
    assert "top_3_" in b1["truncation_rule"]
    assert "data_hygiene" in b1
    assert "survivorship_bias_warning" in b1

    # Second identical call hits bounded cache without re-running O(N^2) DB scan
    r2 = client.get("/api/research/diagnostics/stat-arb/screen?max_pairs=5&min_obs=80&max_symbols=3")
    assert r2.status_code == 200
    assert r2.json()["cache_hit"] is True

    # 3. Persisted read-only screening artifact takes priority when prefer_persisted=True
    persisted_path = tmp_path / rdv.PERSISTED_SCREEN_RELPATH
    persisted_path.parent.mkdir(parents=True, exist_ok=True)
    persisted_path.write_text(
        json.dumps(
            {
                "status": "SCREENED",
                "symbols_scanned": 10,
                "common_days": 300,
                "total_candidate_pairs_tested": 45,
                "candidates": [{"pair_id": "BTCUSDT/ETHUSDT", "adf_statistic": -4.2}],
            }
        ),
        encoding="utf-8",
    )
    r_pers = client.get("/api/research/diagnostics/stat-arb/screen?prefer_persisted=true")
    assert r_pers.status_code == 200
    bp = r_pers.json()
    assert bp["source"] == "persisted_artifact"
    assert bp["total_candidate_pairs_tested"] == 45
    assert bp["candidates"][0]["pair_id"] == "BTCUSDT/ETHUSDT"
    assert bp["authorizes_orders"] is False

    # Authoring GET endpoint returns stat_arb_portfolio records cleanly
    r_list = client.get("/api/research/stat-arb-portfolios")
    assert r_list.status_code == 200
    assert r_list.json()["kind"] == "stat_arb_portfolio"
    assert len(r_list.json()["records"]) == 1
