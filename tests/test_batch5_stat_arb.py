"""Tests for Batch 5: Statistical Arbitrage econometrics, dual-leg pair backtest & adapter."""

from __future__ import annotations

from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from sigforge.application.exploratory_result_adapter import (
    adapt_exploratory_result,
    build_exploratory_closure_report,
)
from sigforge.layer7_evolution.research import weekly_research_data as wrd
from sigforge.layer7_evolution.research.cointegration import (
    adf_test,
    compute_spread_zscore,
    engle_granger_test,
    estimate_ols_hedge_ratio,
    estimate_ou_half_life,
    evaluate_rolling_stability,
    johansen_trace_test,
    kpss_test,
)
from sigforge.layer7_evolution.research.stat_arb_backtest import (
    ENGINE,
    KIND,
    PairBacktestSpec,
    run_pair_backtest,
)
from sigforge.layer7_evolution.research.validation_diagnostics import evaluate_multi_config_pbo
from tests.research_fixtures import SYMBOLS, build_research_store

DAY_MS = 86_400_000


def _make_cointegrated_pair(
    n: int = 240, *, seed: int = 7, beta: float = 1.6, alpha: float = 5.0
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    ts = 1_672_531_200_000 + np.arange(n, dtype=np.int64) * DAY_MS
    x = 50.0 + np.cumsum(rng.normal(0.0, 0.4, size=n))
    spread = np.zeros(n, dtype=np.float64)
    eps = rng.normal(0.0, 0.35, size=n)
    for t in range(1, n):
        spread[t] = 0.65 * spread[t - 1] + eps[t]
    y = alpha + beta * x + spread
    # Keep strictly positive
    shift = max(0.0, 20.0 - float(min(np.min(x), np.min(y))))
    return ts, y + shift, x + shift


def test_cointegration_and_ou_econometrics_primitives() -> None:
    rng = np.random.default_rng(42)
    n = 260

    # Stationary AR(1) vs Random Walk
    ar1 = np.zeros(n)
    noise = rng.normal(0.0, 0.5, size=n)
    for t in range(1, n):
        ar1[t] = 0.6 * ar1[t - 1] + noise[t]
    rw = np.cumsum(rng.normal(0.0, 0.5, size=n))

    adf_stat = adf_test(ar1)
    adf_rw = adf_test(rw)
    assert adf_stat.is_stationary_5pct is True
    assert adf_rw.is_stationary_5pct is False

    kpss_stat = kpss_test(ar1)
    kpss_rw = kpss_test(rw)
    assert kpss_stat.is_stationary_5pct is True
    assert kpss_rw.is_stationary_5pct is False

    ou_stat = estimate_ou_half_life(ar1)
    assert ou_stat.is_mean_reverting is True
    assert ou_stat.half_life is not None and 0.5 < ou_stat.half_life < 5.0
    ou_explosive = estimate_ou_half_life(np.cumprod(np.full(60, 1.02)))
    assert ou_explosive.is_mean_reverting is False
    assert ou_explosive.half_life is None

    # Cointegrated pair vs independent random walks
    _, py, px = _make_cointegrated_pair(n=240, seed=11, beta=1.5)
    ols = estimate_ols_hedge_ratio(py, px)
    assert ols.beta == pytest.approx(1.5, abs=0.15)
    eg = engle_granger_test(py, px)
    assert eg.is_cointegrated_5pct is True
    joh = johansen_trace_test(np.column_stack([py, px]))
    assert joh.cointegration_rank_5pct >= 1
    assert joh.first_cointegrating_vector is not None
    assert joh.first_cointegrating_vector[0] == pytest.approx(1.0)

    rw1 = 100.0 + np.cumsum(rng.normal(0.0, 1.0, size=n))
    rw2 = 100.0 + np.cumsum(rng.normal(0.0, 1.0, size=n))
    eg_ind = engle_granger_test(rw1, rw2)
    joh_ind = johansen_trace_test(np.column_stack([rw1, rw2]))
    assert eg_ind.is_cointegrated_5pct is False
    assert joh_ind.cointegration_rank_5pct == 0

    # Causal Z-score invariance
    z_full = compute_spread_zscore(py, px, hedge_ratio=ols.beta, intercept=ols.alpha, window=20)
    py_mut = py.copy()
    py_mut[120:] *= 1.8
    z_mut = compute_spread_zscore(py_mut, px, hedge_ratio=ols.beta, intercept=ols.alpha, window=20)
    assert z_full.zscore[:120] == z_mut.zscore[:120]
    assert all(v is None for v in z_full.zscore[:19])

    # Rolling stability: stable pair vs regime-break pair
    roll_ok = evaluate_rolling_stability(py, px, window=80, step=40)
    assert roll_ok.windows_evaluated >= 3
    assert roll_ok.status == "STABLE"

    py_break = py.copy()
    py_break[120:] = 20.0 + np.cumsum(rng.normal(0.5, 2.0, size=py_break.size - 120))
    roll_bad = evaluate_rolling_stability(py_break, px, window=80, step=40)
    assert roll_bad.status == "UNSTABLE"


def test_stat_arb_pair_backtest_causality_funding_and_closure() -> None:
    ts, py, px = _make_cointegrated_pair(n=220, seed=7)
    spec = PairBacktestSpec(
        symbol_y="PAIRY",
        symbol_x="PAIRX",
        estimation_window=60,
        zscore_window=20,
        entry_z=1.5,
        exit_z=0.3,
        stop_z=4.0,
        cost_bps_per_side=8.5,
        block_size=4,
        n_boot=100,
        seed=0,
    )

    # Causality check: mutate prices from index 150 onward
    res1 = run_pair_backtest(ts, py, px, spec, record_id="SA-001", name="synth pair")
    py_fut = py.copy()
    px_fut = px.copy()
    py_fut[150:] *= 1.5
    px_fut[150:] *= 0.7
    res_mut = run_pair_backtest(ts, py_fut, px_fut, spec, record_id="SA-001", name="synth pair")

    # Warmup starts at 59 -> bar t=149 realizes t=149->150, so strictly <=148 (89 periods) unaffected by bar 150+
    assert res1["periods"][:89] == res_mut["periods"][:89]
    assert res1["authorizes_orders"] is False
    assert res1["stat_kind"] == "EXPLORATORY"
    assert res1["kind"] == KIND
    assert res1["spec"]["engine"] == ENGINE
    assert res1["summary"]["trades"] >= 2
    assert res1["summary"]["total_return_2x_cost"] < res1["summary"]["total_return"]

    for p in res1["periods"]:
        if p["state"] != 0:
            assert p["gross_exposure"] == pytest.approx(1.0)
        else:
            assert p["gross_exposure"] == 0.0

    # Dual-leg funding diagnostics: COMPLETE vs PARTIAL_MISSING vs NOT_MODELED
    assert res1["funding_diagnostics"]["status"] == "NOT_MODELED"
    h8 = 8 * 3_600_000
    fy = [
        (int(t) + off, 0.0001)
        for t in ts
        for off in (0, h8, 2 * h8)
    ]
    fx = [
        (int(t) + off, -0.0001)
        for t in ts
        for off in (0, h8, 2 * h8)
    ]
    res_funded = run_pair_backtest(ts, py, px, spec, funding_y=fy, funding_x=fx, record_id="SA-002")
    assert res_funded["funding_diagnostics"]["status"] == "COMPLETE"
    assert res_funded["funding_diagnostics"]["observed_intervals_hours"] == [8.0]
    assert res_funded["funding_diagnostics"]["has_silent_zero_fallback"] is False
    assert res_funded["summary"]["total_funding"] != 0.0

    res_partial = run_pair_backtest(ts, py, px, spec, funding_y=fy, funding_x=[], record_id="SA-003")
    assert res_partial["funding_diagnostics"]["status"] == "PARTIAL_MISSING"
    assert res_partial["funding_diagnostics"]["has_silent_zero_fallback"] is True
    assert res_partial["funding_diagnostics"]["missing_symbols_sample"] == ["PAIRX"]

    # Deterministic replay + ExploratoryResultEnvelope + Closure Report
    res_funded_replay = run_pair_backtest(ts, py, px, spec, funding_y=fy, funding_x=fx, record_id="SA-002")
    env1 = adapt_exploratory_result(res_funded)
    env2 = adapt_exploratory_result(res_funded_replay)
    assert env1.engine_id == ENGINE
    assert env1.authorizes_orders is False
    assert env1.stat_kind == "EXPLORATORY"
    assert env1.lineage.quality_report_hash is not None
    assert env1.validation_protocol.bootstrap_used is True
    assert env1.validation_protocol.dsr_evaluated is False
    assert res_funded["validation_diagnostics"]["deflated_sharpe"]["number_of_trials"] is None

    closure = build_exploratory_closure_report(env1, replay_envelope=env2)
    assert closure["authorizes_orders"] is False
    assert closure["deterministic_replay_match"] is True
    assert closure["metrics_complete"] is True
    assert closure["cost_binding_summary"]["engine_id"] == ENGINE

    # Multi-config CSCV PBO across 4 entry/exit configs
    runs_map = {}
    for idx, (ez, xz) in enumerate(((1.2, 0.2), (1.5, 0.3), (1.8, 0.4), (2.2, 0.5)), start=1):
        cfg_spec = PairBacktestSpec(
            symbol_y="PAIRY",
            symbol_x="PAIRX",
            estimation_window=60,
            zscore_window=20,
            entry_z=ez,
            exit_z=xz,
            n_boot=25,
        )
        r = run_pair_backtest(ts, py, px, cfg_spec, number_of_trials=4)
        assert r["validation_diagnostics"]["deflated_sharpe"]["number_of_trials"] == 4
        runs_map[f"cfg_{idx}"] = [float(p["net"]) for p in r["periods"]]
    pbo = evaluate_multi_config_pbo(runs_map, n_blocks=8)
    # The 2.2 configuration has six all-zero blocks. Some IS/OOS
    # partitions have no dispersion, so its Sharpe is undefined.
    assert pbo["status"] == "NOT_EVALUABLE"
    assert pbo["reason"] == "UNDEFINED_SPLIT_SHARPE"
    assert pbo["pbo"] is None
    pbo = evaluate_multi_config_pbo({k: runs_map[k] for k in ("cfg_1", "cfg_2", "cfg_3")}, n_blocks=8)
    assert pbo["status"] == "EVALUATED"
    assert 0.0 <= pbo["pbo"] <= 1.0
    assert pbo["authorizes_orders"] is False


def test_stat_arb_fixture_backed_store_end_to_end(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    build_research_store(data_dir)
    closes = wrd.load_closes(data_dir)
    funding = wrd.load_funding(data_dir)
    sym_y, sym_x = SYMBOLS[0], SYMBOLS[1]
    common_days = sorted(set(closes[sym_y]) & set(closes[sym_x]))
    ts_ms = [
        int(datetime.combine(date.fromisoformat(d), datetime.min.time(), tzinfo=timezone.utc).timestamp() * 1000)
        for d in common_days
    ]
    py = [closes[sym_y][d] for d in common_days]
    px = [closes[sym_x][d] for d in common_days]

    spec = PairBacktestSpec(
        symbol_y=sym_y,
        symbol_x=sym_x,
        estimation_window=60,
        zscore_window=20,
        entry_z=1.2,
        exit_z=0.3,
        n_boot=50,
    )
    store_paths = {
        "perp_daily": data_dir / "research" / "universe100" / "perp_daily.db",
        "derivatives": data_dir / "research" / "universe100" / "derivatives.db",
    }
    res = run_pair_backtest(
        ts_ms,
        py,
        px,
        spec,
        funding_y=funding.get(sym_y, ()),
        funding_x=funding.get(sym_x, ()),
        record_id="SA-FIXTURE-01",
    )
    env = adapt_exploratory_result(res, store_paths=store_paths)
    report = build_exploratory_closure_report(env, replay_envelope=env)
    assert env.authorizes_orders is False
    assert env.lineage.store_file_hashes is not None
    assert env.lineage.quality_report_hash is not None
    assert env.credibility.reproducibility == "VERIFIED"
    assert report["deterministic_replay_match"] is True
