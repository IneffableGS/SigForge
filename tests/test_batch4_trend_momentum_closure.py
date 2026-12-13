"""Tests for Batch 4: Trend & Momentum offline closure & deterministic replay verification."""

from __future__ import annotations

import json
from pathlib import Path

import numpy as np

from sigforge.application import research_authoring as ra
from sigforge.application import research_runs as runs
from sigforge.application.exploratory_result_adapter import (
    adapt_exploratory_result,
    adapt_weekly_result,
    build_exploratory_closure_report,
)
from sigforge.indicators import MINUTE_MS, OHLCVSeries
from sigforge.layer7_evolution.research import intraday_backtest_job as ibj
from sigforge.layer7_evolution.research import model_experiment_job as mxj
from sigforge.layer7_evolution.research import weekly_backtest_job as wbj
from tests.research_fixtures import NOW, SYMBOLS, build_research_store


def test_weekly_trend_sign_offline_closure_and_deterministic_replay(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    build_research_store(data_dir)
    spec = {
        "engine": wbj.ENGINE,
        "universe": "u100",
        "signal": None,
        "rule": {"kind": "trend_sign", "lookbacks_days": [7, 28]},
        "start": "2021-11-01",
        "end": "2023-06-26",
        "cost_bps_per_side": 8.5,
        "statistics": {"block_weeks": 4, "n_boot": 50, "seed": 0},
        "data_family": "price",
    }

    res1, _ = wbj.run_spec(data_dir, "SP-20230712-01", "trend 1", spec, "a" * 64, now=NOW)
    res2, _ = wbj.run_spec(data_dir, "SP-20230712-01", "trend 1", spec, "a" * 64, now=NOW)
    assert res1["funding_diagnostics"]["schema_mutation"] is False
    assert res1["funding_diagnostics"]["status"] in {"COMPLETE", "PARTIAL_MISSING"}

    store_paths = {
        "perp_daily": data_dir / "research" / "universe100" / "perp_daily.db",
        "derivatives": data_dir / "research" / "universe100" / "derivatives.db",
    }
    env1 = adapt_exploratory_result(res1, store_paths=store_paths)
    env2 = adapt_exploratory_result(res2, store_paths=store_paths)
    assert env1.authorizes_orders is False
    assert env1.lineage.quality_report_hash is not None
    assert env1.validation_protocol.dsr_evaluated is False
    assert "DSR diagnostic evaluated" not in env1.credibility.notes["statistical_validity"]

    report = build_exploratory_closure_report(env1, replay_envelope=env2)
    assert report["authorizes_orders"] is False
    assert report["stat_kind"] == "EXPLORATORY"
    assert report["metrics_complete"] is True
    assert report["deterministic_replay_match"] is True
    assert report["funding_diagnostics"] == res1["funding_diagnostics"]
    assert report["lineage_completeness"]["slots"]["quality_report_hash"] is True
    assert report["lineage_completeness"]["slots"]["store_file_hashes"] is True
    assert report["cost_binding_summary"]["engine_id"] == "weekly_backtest/1"


def test_intraday_momentum_offline_closure_and_deterministic_replay(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    build_research_store(data_dir)
    n_bars = 80
    tf_min = 360
    t0 = 1_704_067_200_000
    ts = t0 + np.arange(n_bars, dtype=np.int64) * tf_min * MINUTE_MS
    cycle = np.sin(np.arange(n_bars) / 2.5) * 4.5 + np.cos(np.arange(n_bars) / 4.0) * 1.5
    closes = 100.0 + cycle
    series = OHLCVSeries(
        ts=ts,
        open=(closes - 0.15).astype(np.float64),
        high=(closes + 0.6).astype(np.float64),
        low=(closes - 0.6).astype(np.float64),
        close=closes.astype(np.float64),
        volume=np.full(n_bars, 500.0, dtype=np.float64),
        timeframe_minutes=tf_min,
    )
    spec = {
        "engine": "intraday_backtest/1",
        "strategy_id": "ma_crossover_intraday",
        "symbol": SYMBOLS[0],
        "bar_source": "1m",
        "exec_timeframe_minutes": tf_min,
        "start": "2024-01-01",
        "end": "2024-01-21",
        "params": {"fast_length": 3, "slow_length": 8},
        "instrument": {"commission_bps": 4.0, "slippage_bps": 2.0, "funding_bps_per_8h": 1.0},
        "risk": {"initial_equity": 10_000.0, "risk_per_trade": 100.0, "max_daily_loss": 1_000.0},
    }

    res1, _, _ = ibj.run_spec(data_dir, "IS-20240121-01", "intraday mom 1", spec, "b" * 64, now=NOW, series_override=series)
    res2, _, _ = ibj.run_spec(data_dir, "IS-20240121-01", "intraday mom 1", spec, "b" * 64, now=NOW, series_override=series)

    env1 = adapt_exploratory_result(res1)
    env2 = adapt_exploratory_result(res2)
    assert env1.authorizes_orders is False
    assert env1.validation_protocol.dsr_evaluated is False

    report = build_exploratory_closure_report(env1, replay_envelope=env2)
    assert report["authorizes_orders"] is False
    assert report["metrics_complete"] is True
    assert report["deterministic_replay_match"] is True
    assert report["lineage_completeness"]["slots"]["query_spec_hash"] is True
    assert report["lineage_completeness"]["slots"]["semantic_output_hash"] is True
    assert report["lineage_completeness"]["slots"]["source_identity"] is True
    assert report["lineage_completeness"]["slots"]["logical_dataset_hash"] is False
    assert report["cost_binding_summary"]["engine_id"] == "intraday_backtest/1"


def test_multi_config_trend_pbo_and_model_funding_diagnostics(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    build_research_store(data_dir)
    base_spec = {
        "engine": wbj.ENGINE,
        "universe": "u100",
        "signal": None,
        "rule": {"kind": "trend_sign", "lookbacks_days": [7]},
        "start": "2021-11-01",
        "end": "2023-06-26",
        "cost_bps_per_side": 8.5,
        "statistics": {"block_weeks": 4, "n_boot": 50, "seed": 0},
        "data_family": "price",
    }
    lookbacks_list = ([7], [14], [28], [7, 28])
    record_ids: list[str] = []
    for idx, lbs in enumerate(lookbacks_list, start=1):
        rid = f"SP-20230712-0{idx}"
        spec = {**base_spec, "rule": {"kind": "trend_sign", "lookbacks_days": lbs}}
        res, _ = wbj.run_spec(data_dir, rid, f"trend {idx}", spec, ra.spec_sha256(spec), now=NOW)
        d = runs.run_dir(data_dir, rid)
        d.mkdir(parents=True, exist_ok=True)
        (d / "result.json").write_text(json.dumps(res), encoding="utf-8")
        record_ids.append(rid)

    pbo = ra.evaluate_pbo_for_records(data_dir, record_ids, n_blocks=8)
    assert pbo["status"] == "EVALUATED"
    assert pbo["n_configs"] == 4
    assert 0.0 <= pbo["pbo"] <= 1.0
    assert pbo["authorizes_orders"] is False

    # Model experiment also carries funding_diagnostics and quality_report_hash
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
    m_res, _, _ = mxj.run_spec(data_dir, "MX-20230712-01", "mx 1", m_spec, "9" * 64, now=NOW)
    assert "funding_diagnostics" in m_res
    m_env = adapt_weekly_result(m_res)
    assert m_env.lineage.quality_report_hash is not None
    assert m_env.credibility.data_integrity == "PARTIAL"
