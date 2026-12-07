"""Unit tests for multi-pair stat-arb anti-leakage/risk-budget and diagnostics read-only APIs."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from sigforge.api.bridge_research_authoring import router as authoring_router
from sigforge.layer7_evolution.research.stat_arb_portfolio import (
    allocate_pair_risk_budget,
    run_multi_pair_portfolio,
)
from tests.research_fixtures import build_research_store

DAY_MS = 86_400_000


def _make_test_client(data_dir: Path) -> TestClient:
    app = FastAPI()
    app.state.workspace_data_dir = data_dir
    app.include_router(authoring_router)
    return TestClient(app)


def test_multi_pair_portfolio_no_oos_selection_leakage_and_case_normalization() -> None:
    rng = np.random.default_rng(77)
    n = 220
    est_win = 80
    ts = 1_672_531_200_000 + np.arange(n, dtype=np.int64) * DAY_MS

    # Adversarial pair: independent diverging trends during warmup [0, 80),
    # then tightly cointegrated ONLY in OOS [80, 220)! Must NOT be selected.
    x_adv = 100.0 + np.cumsum(rng.normal(0.15, 0.8, size=n))
    y_adv = np.empty(n, dtype=np.float64)
    y_adv[:est_win] = 100.0 + np.cumsum(rng.normal(-0.20, 0.9, size=est_win))
    spread_late = np.zeros(n - est_win, dtype=np.float64)
    eps_late = rng.normal(0.0, 0.15, size=n - est_win)
    for i in range(1, n - est_win):
        spread_late[i] = 0.5 * spread_late[i - 1] + eps_late[i]
    y_adv[est_win:] = 1.5 * x_adv[est_win:] + spread_late
    y_adv = np.maximum(y_adv, 10.0)

    res_adv = run_multi_pair_portfolio(
        ts,
        {"latey": y_adv, "latex": x_adv},
        pairs=None,
        base_spec_kwargs={"estimation_window": est_win, "zscore_window": 20, "n_boot": 30},
    )
    assert res_adv["selected_pairs"] == []
    assert res_adv["stat_kind"] == "EXPLORATORY"
    assert res_adv["authorizes_orders"] is False

    # Warmup-cointegrated pair with lowercase keys MUST be selected and executed cleanly
    x_good = 80.0 + np.cumsum(rng.normal(0.0, 0.7, size=n))
    u = np.zeros(n, dtype=np.float64)
    e = rng.normal(0.0, 0.25, size=n)
    for t in range(1, n):
        u[t] = 0.55 * u[t - 1] + e[t]
    y_good = 10.0 + 1.4 * x_good + u

    res_good = run_multi_pair_portfolio(
        ts,
        {"goody": y_good, "goodx": x_good, "latey": y_adv},
        pairs=None,
        max_pairs=3,
        base_spec_kwargs={"estimation_window": est_win, "zscore_window": 20, "n_boot": 30},
    )
    assert "GOODX/GOODY" in res_good["selected_pairs"] or "GOODY/GOODX" in res_good["selected_pairs"]
    assert res_good["stat_kind"] == "EXPLORATORY"
    assert res_good["authorizes_orders"] is False
    assert sum(res_good["pair_weights"].values()) == pytest.approx(1.0, abs=1e-6)


def test_allocate_pair_risk_budget_caps_convergence_and_zero_vol_guards() -> None:
    rng = np.random.default_rng(9)
    n = 40
    # Extreme low-vol pair (1000x smaller vol) + 2 normal pairs + 1 constant zero-vol + 1 too-short
    rets = {
        "P_LOWVOL": (rng.normal(0.0, 1e-5, size=n)).tolist(),
        "P_MED1": (rng.normal(0.0, 1e-2, size=n)).tolist(),
        "P_MED2": (rng.normal(0.0, 2e-2, size=n)).tolist(),
        "P_ZERO": [0.0] * n,
        "P_SHORT": [0.01, -0.01, 0.02],
    }
    w_inv = allocate_pair_risk_budget(rets, method="inverse_vol", max_weight_per_pair=0.45, min_obs=10)
    assert w_inv["P_ZERO"] == 0.0
    assert w_inv["P_SHORT"] == 0.0
    assert w_inv["P_LOWVOL"] == pytest.approx(0.45, abs=1e-6)
    assert all(0.0 <= w <= 0.45 + 1e-6 for w in w_inv.values())
    assert sum(w_inv.values()) == pytest.approx(1.0, abs=1e-6)
    assert w_inv["P_MED1"] > w_inv["P_MED2"] > 0.0

    # Equal-weight & infeasible cap fallback (2 active pairs with cap=0.3 -> effective_cap=0.5)
    w_eq = allocate_pair_risk_budget(
        {"A": rets["P_MED1"], "B": rets["P_MED2"]},
        method="equal_weight",
        max_weight_per_pair=0.3,
        min_obs=10,
    )
    assert w_eq["A"] == pytest.approx(0.5, abs=1e-6)
    assert w_eq["B"] == pytest.approx(0.5, abs=1e-6)

    # All-zero-vol returns all 0.0 without NaN or ZeroDivisionError
    w_zero = allocate_pair_risk_budget({"A": [0.0] * 20, "B": [0.0] * 20}, method="inverse_vol")
    assert w_zero == {"A": 0.0, "B": 0.0}


def test_diagnostics_apis_empty_corrupt_nan_and_valid_fixture(tmp_path: Path) -> None:
    # 1. Empty workspace (missing perp_daily.db & no runs)
    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    c_empty = _make_test_client(empty_dir)

    r_ov = c_empty.get("/api/research/diagnostics/overview")
    assert r_ov.status_code == 200
    body_ov = r_ov.json()
    assert body_ov["stat_kind"] == "EXPLORATORY"
    assert body_ov["authorizes_orders"] is False
    assert body_ov["completed_runs_scanned"] == 0
    assert body_ov["pbo_summary"]["status"] == "NOT_APPLICABLE"

    r_pbo = c_empty.get("/api/research/diagnostics/pbo")
    assert r_pbo.status_code == 200
    assert r_pbo.json()["status"] == "NOT_APPLICABLE"

    r_sc = c_empty.get("/api/research/diagnostics/stat-arb/screen")
    assert r_sc.status_code == 200
    assert r_sc.json()["status"] == "NO_LOCAL_DATA"
    assert r_sc.json()["candidates"] == []

    # 2. Empty SQLite perp_daily.db (missing daily_bars table) -> graceful 200, never 500
    bad_db_dir = tmp_path / "bad_db"
    db_path = bad_db_dir / "research" / "universe100" / "perp_daily.db"
    db_path.parent.mkdir(parents=True)
    sqlite3.connect(db_path).close()
    c_bad = _make_test_client(bad_db_dir)
    r_bad_sc = c_bad.get("/api/research/diagnostics/stat-arb/screen")
    assert r_bad_sc.status_code == 200
    assert r_bad_sc.json()["status"] == "EMPTY_OR_UNREADABLE_STORE"

    # Empty daily_bars table -> INSUFFICIENT_SYMBOLS, never 500
    with sqlite3.connect(db_path) as conn:
        conn.execute("CREATE TABLE daily_bars (symbol TEXT, day TEXT, close REAL)")
    r_empty_tbl = c_bad.get("/api/research/diagnostics/stat-arb/screen")
    assert r_empty_tbl.status_code == 200
    assert r_empty_tbl.json()["status"] == "INSUFFICIENT_SYMBOLS"

    # 3. NaN / Infinity / -Infinity injected into result.json -> strict JSON 200 with null sanitization
    nan_dir = tmp_path / "nan_runs"
    for idx in (1, 2):
        run_d = nan_dir / "research" / "runs" / f"SP-20240101-0{idx}"
        run_d.mkdir(parents=True)
        # Raw JSON containing Python-parseable NaN / Infinity tokens
        raw_json = (
            '{"record_id": "SP-20240101-0' + str(idx) + '", '
            '"kind": "strategy_spec", '
            '"name": "nan run", '
            '"weeks": ['
            '{"day": "2024-01-01", "net": NaN}, '
            '{"day": "2024-01-08", "net": Infinity}, '
            '{"day": "2024-01-15", "net": -Infinity}, '
            '{"day": "2024-01-22", "net": 0.01}'
            '], '
            '"funding_diagnostics": {"status": "PARTIAL_MISSING", "coverage_ratio": NaN, '
            '"total_weight_slots": 4, "missing_slots": 2, "has_silent_zero_fallback": true, '
            '"observed_intervals_hours": [8.0, Infinity]}}'
        )
        (run_d / "result.json").write_text(raw_json, encoding="utf-8")

    # Also add a model_experiment with NaN summary values
    mx_d = nan_dir / "research" / "runs" / "MX-20240101-01"
    mx_d.mkdir(parents=True)
    (mx_d / "result.json").write_text(
        '{"record_id": "MX-20240101-01", "kind": "model_experiment", "name": "nan mx", '
        '"summary": {"weeks": 10, "sharpe_annualized": NaN, "rank_ic_mean": Infinity, "total_return": -Infinity}}',
        encoding="utf-8",
    )

    c_nan = _make_test_client(nan_dir)
    for url in (
        "/api/research/diagnostics/overview",
        "/api/research/diagnostics/pbo",
        "/api/research/diagnostics/pbo?record_ids=SP-20240101-01,SP-20240101-02&n_blocks=4",
    ):
        resp = c_nan.get(url)
        assert resp.status_code == 200
        # Strict JSON parse rejecting NaN/Infinity constants
        def _reject_const(token: str) -> None:
            raise ValueError(f"illegal JSON constant: {token}")

        parsed = json.loads(resp.text, parse_constant=_reject_const)
        assert parsed["authorizes_orders"] is False

    ov_nan = c_nan.get("/api/research/diagnostics/overview").json()
    assert len(ov_nan["funding_diagnostics_runs"]) == 2
    assert ov_nan["funding_diagnostics_runs"][0]["coverage_ratio"] is None
    assert ov_nan["funding_diagnostics_runs"][0]["observed_intervals_hours"] == [8.0, None]

    # 4. Valid synthetic fixture store
    fix_dir = tmp_path / "fixture"
    build_research_store(fix_dir)
    c_fix = _make_test_client(fix_dir)
    r_fix_sc = c_fix.get("/api/research/diagnostics/stat-arb/screen?max_pairs=5&min_obs=80")
    assert r_fix_sc.status_code == 200
    body_fix = r_fix_sc.json()
    assert body_fix["status"] == "SCREENED"
    assert body_fix["symbols_scanned"] >= 2
    assert body_fix["authorizes_orders"] is False
