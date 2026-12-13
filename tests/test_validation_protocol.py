"""Tests for Batch 3 validation protocol: shared bootstrap, DSR/PBO diagnostics, and authoring wiring."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.application.exploratory_result_adapter import adapt_exploratory_result
from sigforge.indicators import MINUTE_MS, OHLCVSeries
from sigforge.layer7_evolution.research import deep_sequence_job as dsj
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj
from sigforge.layer7_evolution.research import model_experiment_job as mxj
from sigforge.layer7_evolution.research import weekly_backtest_job as wbj
from sigforge.layer7_evolution.research.bootstrap import (
    circular_block_bootstrap,
    cluster_bootstrap,
    moving_block_bootstrap,
)
from sigforge.layer7_evolution.research.validation_diagnostics import (
    compute_dsr_diagnostic,
    compute_pbo_diagnostic,
    evaluate_multi_config_pbo,
    trial_count_from_ledger,
)
from tests.research_fixtures import NOW, SYMBOLS, build_research_store


def test_shared_bootstrap_primitives_are_deterministic_and_bounded() -> None:
    series = [0.01, -0.005, 0.015, 0.004, -0.002, 0.009, 0.011, -0.003, 0.007, 0.002]
    mb1 = moving_block_bootstrap(series, block_size=3, n_boot=300, seed=42)
    mb2 = moving_block_bootstrap(series, block_size=3, n_boot=300, seed=42)
    assert mb1 == mb2
    assert mb1.method == "moving_block"
    assert mb1.status == "EVALUATED"
    assert mb1.ci_low is not None and mb1.ci_high is not None
    assert mb1.ci_low <= mb1.mean <= mb1.ci_high

    cb = circular_block_bootstrap(series, block_size=3, n_boot=300, seed=42)
    assert cb.method == "circular_block"
    assert cb.status == "EVALUATED"
    assert cb.ci_low <= cb.mean <= cb.ci_high

    cl = cluster_bootstrap(series, ["A", "A", "B", "B", "C", "C", "D", "D", "E", "E"], n_boot=300, seed=7)
    assert cl.method == "cluster"
    assert cl.status == "EVALUATED"

    short = moving_block_bootstrap([0.01, 0.02], block_size=4, n_boot=100, seed=0)
    assert short.status == "INSUFFICIENT_SAMPLES"
    assert short.ci_low is None


def test_dsr_and_pbo_diagnostics_and_ledger_trial_count(tmp_path: Path) -> None:
    # Missing or malformed history cannot establish N=1.
    assert trial_count_from_ledger(tmp_path, kind="strategy_spec", record_id="current") is None
    ledger = tmp_path / "research" / "discovery" / "exploration_ledger.jsonl"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    ledger.write_text("not-json", encoding="utf-8")
    assert trial_count_from_ledger(tmp_path, kind="strategy_spec", record_id="current") is None

    dsr_ok = compute_dsr_diagnostic([0.01, -0.005, 0.02, 0.012, -0.004, 0.015, 0.008], number_of_trials=5)
    assert dsr_ok["status"] == "EVALUATED"
    assert dsr_ok["diagnostic_only"] is True
    assert dsr_ok["authorizes_orders"] is False

    dsr_bad = compute_dsr_diagnostic([0.01, 0.01, 0.01], number_of_trials=2)
    assert dsr_bad["status"] == "NOT_EVALUABLE"
    assert dsr_bad["deflated_sharpe_ratio"] is None

    single_pbo = compute_pbo_diagnostic([[0.01], [0.02], [-0.01]])
    assert single_pbo["status"] == "NOT_APPLICABLE"

    rng = np.random.default_rng(123)
    runs_map = {
        f"cfg_{i}": rng.normal(0.001 * i, 0.02, size=32).tolist()
        for i in range(4)
    }
    pbo_diag = evaluate_multi_config_pbo(runs_map, n_blocks=8)
    assert pbo_diag["status"] == "EVALUATED"
    assert 0.0 <= pbo_diag["pbo"] <= 1.0
    assert pbo_diag["n_configs"] == 4
    assert pbo_diag["aligned_periods"] == 32


def test_authoring_jobs_emit_validation_diagnostics_and_pbo_for_records(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    build_research_store(data_dir)

    from sigforge.layer7_evolution.research.exploration_accounting import ExplorationRecord, append_exploration
    from sigforge.layer7_evolution.research.validation_diagnostics import DEFAULT_LEDGER_RELPATH

    for kind in ("strategy_spec", "model_experiment", "deep_sequence", "intraday_spec"):
        prior = ExplorationRecord(kind, kind, "2021-01-01", "prior", "FAILED", 2, {"kind": kind})
        append_exploration(prior, data_dir / DEFAULT_LEDGER_RELPATH)

    # 1. weekly_backtest_job
    w_spec = {
        "engine": wbj.ENGINE,
        "universe": "u100",
        "signal": {"source": "panel_factor", "factor": "ret_28d"},
        "rule": {"kind": "quantile_long_short", "direction": "long", "quantile": 0.2},
        "start": "2021-11-01",
        "end": "2023-06-26",
        "cost_bps_per_side": 8.5,
        "statistics": {"block_weeks": 4, "n_boot": 50, "seed": 0},
        "data_family": "price",
    }
    w_res1, _ = wbj.run_spec(data_dir, "SP-20230712-01", "weekly 1", w_spec, ra.spec_sha256(w_spec), now=NOW)
    assert w_res1["validation_diagnostics"]["diagnostic_only"] is True
    assert w_res1["validation_diagnostics"]["deflated_sharpe"]["status"] == "EVALUATED"
    assert w_res1["validation_diagnostics"]["deflated_sharpe"]["number_of_trials"] == 3
    assert w_res1["validation_diagnostics"]["pbo"]["status"] == "NOT_APPLICABLE"

    env_w = adapt_exploratory_result(w_res1)
    assert env_w.validation_protocol.dsr_evaluated is True
    assert env_w.validation_protocol.pbo_evaluated is False
    assert "PBO evaluated" not in env_w.credibility.notes["statistical_validity"]
    legacy = {**w_res1, "summary": {**w_res1["summary"], "deflated_sharpe_probability": 0.99}}
    legacy.pop("validation_diagnostics")
    assert not adapt_exploratory_result(legacy).validation_protocol.dsr_evaluated

    # Persist two weekly runs and evaluate PBO via research_authoring.evaluate_pbo_for_records
    w_spec2 = {**w_spec, "rule": {"kind": "quantile_long_short", "direction": "short", "quantile": 0.2}}
    w_res2, _ = wbj.run_spec(data_dir, "SP-20230712-02", "weekly 2", w_spec2, ra.spec_sha256(w_spec2), now=NOW)
    for rid, res in (("SP-20230712-01", w_res1), ("SP-20230712-02", w_res2)):
        d = runs.run_dir(data_dir, rid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "result.json").write_text(json.dumps(res), encoding="utf-8")

    pbo_records = ra.evaluate_pbo_for_records(data_dir, ["SP-20230712-01", "SP-20230712-02"], n_blocks=8)
    assert pbo_records["status"] == "EVALUATED"
    assert pbo_records["n_configs"] == 2
    assert pbo_records["aligned_periods"] == len(w_res1["weeks"])

    # 2. model_experiment_job
    m_spec = {
        "protocol": mxj.PROTOCOL,
        "universe": "u100",
        "features": {"panel": ["ret_28d"], "funding": [], "from_closes": ["ret_84d"]},
        "model": {"family": "ridge", "alpha": 10.0},
        "seed": 0,
        "walk_forward": {
            "first_training_week": "2021-10-04",
            "oos_start": "2023-01-02",
            "oos_end": "2023-06-26",
            "retrain_every_weeks": 4,
        },
        "book": {
            "rule": {"kind": "count_long_short", "direction": "long", "per_leg": 10},
            "cost_bps_per_side": 8.5,
        },
        "statistics": {"block_weeks": 4, "n_boot": 50, "seed": 0},
    }
    m_res, _, _ = mxj.run_spec(data_dir, "MX-20230712-01", "mx 1", m_spec, "3" * 64, now=NOW)
    assert m_res["validation_diagnostics"]["purge_gap"] == 7
    assert m_res["validation_diagnostics"]["deflated_sharpe"]["status"] == "EVALUATED"

    # 3. intraday_backtest_job (using synthetic series_override)
    n_bars = 40
    tf_min = 360
    t0 = 1_704_067_200_000
    ts = t0 + np.arange(n_bars, dtype=np.int64) * tf_min * MINUTE_MS
    closes = 100.0 + np.cumsum(np.array([0.8, -0.5, 1.0, -0.4] * (n_bars // 4)))
    series = OHLCVSeries(
        ts=ts,
        open=(closes - 0.2).astype(np.float64),
        high=(closes + 0.6).astype(np.float64),
        low=(closes - 0.6).astype(np.float64),
        close=closes.astype(np.float64),
        volume=np.full(n_bars, 500.0, dtype=np.float64),
        timeframe_minutes=tf_min,
    )
    i_spec = {
        "engine": "intraday_backtest/1",
        "strategy_id": "ma_crossover_intraday",
        "symbol": SYMBOLS[0],
        "bar_source": "1m",
        "exec_timeframe_minutes": tf_min,
        "start": "2024-01-01",
        "end": "2024-01-12",
        "params": {"fast_length": 5, "slow_length": 15},
        "instrument": {"commission_bps": 4.0, "slippage_bps": 2.0, "funding_bps_per_8h": 0.0},
        "risk": {"initial_equity": 10_000.0, "risk_per_trade": 100.0, "max_daily_loss": 1_000.0},
    }
    i_res, _, _ = ibj.run_spec(data_dir, "IS-20240112-01", "intraday 1", i_spec, "4" * 64, now=NOW, series_override=series)
    assert "validation_diagnostics" in i_res
    assert i_res["validation_diagnostics"]["diagnostic_only"] is True

    # 4. deep_sequence_job
    n_seq = 280
    ts_seq = t0 + np.arange(n_seq, dtype=np.int64) * 60 * MINUTE_MS
    rng = np.random.default_rng(5)
    c_seq = 100.0 * np.cumprod(1.0 + 0.004 * np.sin(np.arange(n_seq) / 5.0) + rng.normal(0.0, 0.003, n_seq))
    s_seq = OHLCVSeries(
        ts=ts_seq,
        open=c_seq * 0.999,
        high=c_seq * 1.003,
        low=c_seq * 0.997,
        close=c_seq,
        volume=np.full(n_seq, 1000.0, dtype=np.float64),
        timeframe_minutes=60,
    )
    d_spec = {
        "engine": dsj.ENGINE,
        "protocol": dsj.PROTOCOL,
        "symbol": "ETHUSDT",
        "timeframe_minutes": 60,
        "bar_source": "1h",
        "start": "2024-01-01",
        "end": "2024-01-13",
        "architecture": "gru",
        "seq_len": 16,
        "horizon_bars": 3,
        "hidden_dim": 32,
        "num_layers": 1,
        "n_folds": 3,
        "epochs": 8,
        "dropout": 0.1,
        "lr": 0.001,
        "seed": 3,
        "cost_bps_per_side": 4.0,
    }
    d_res, _, _ = dsj.run_spec(
        data_dir,
        "DS-20240113-01",
        "ds 1",
        d_spec,
        "5" * 64,
        now=datetime(2024, 1, 14, tzinfo=timezone.utc),
        series_override=s_seq,
    )
    assert d_res["validation_diagnostics"]["purge_gap"] == 5
    assert d_res["validation_diagnostics"]["deflated_sharpe"]["status"] == "EVALUATED"
    env_d = adapt_exploratory_result(d_res)
    assert env_d.validation_protocol.dsr_evaluated is True
