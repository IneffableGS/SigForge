"""Tests for Batch 6: Non-frozen Financial AI unified benchmark, freeze guard & deep sequence lineage."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pytest

from sigforge.application.exploratory_result_adapter import (
    adapt_exploratory_result,
    build_exploratory_closure_report,
)
from sigforge.indicators import MINUTE_MS, OHLCVSeries
from sigforge.layer7_evolution.research import deep_sequence_job as dsj
from sigforge.layer7_evolution.research import model_experiment_job as mxj
from sigforge.layer7_evolution.research.ai_model_benchmark import (
    FREEZE_POLICY_ID,
    FROZEN_MODEL_FAMILIES,
    NON_FROZEN_AI_FAMILIES,
    TASK_RETURN_ALPHA,
    TASK_RISK_VOLATILITY,
    assert_non_frozen_model_family,
    compare_non_frozen_models,
    evaluate_har_rv_benchmark,
)
from tests.research_fixtures import NOW, build_research_store


def _make_seq_series(n: int = 280, *, seed: int = 5) -> OHLCVSeries:
    t0 = 1_704_067_200_000
    ts = t0 + np.arange(n, dtype=np.int64) * 60 * MINUTE_MS
    rng = np.random.default_rng(seed)
    c = 100.0 * np.cumprod(1.0 + 0.004 * np.sin(np.arange(n) / 5.0) + rng.normal(0.0, 0.003, n))
    return OHLCVSeries(
        ts=ts,
        open=c * 0.999,
        high=c * 1.003,
        low=c * 0.997,
        close=c,
        volume=np.full(n, 1000.0, dtype=np.float64),
        timeframe_minutes=60,
    )


def _make_deep_spec() -> dict:
    return {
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


def _make_clustered_vol_1h_closes(n: int = 4800, *, seed: int = 99) -> np.ndarray:
    rng = np.random.default_rng(seed)
    log_r = np.zeros(n, dtype=np.float64)
    var = 1e-4
    for i in range(n):
        var = 1e-5 + 0.12 * (log_r[i - 1] ** 2 if i > 0 else 1e-4) + 0.82 * var
        log_r[i] = rng.normal(0.0, np.sqrt(var))
    return 100.0 * np.exp(np.cumsum(log_r))


def test_evidence_freeze_enforcement_blocks_frozen_models() -> None:
    for ok_fam in NON_FROZEN_AI_FAMILIES:
        assert assert_non_frozen_model_family(ok_fam) == ok_fam

    for frozen in FROZEN_MODEL_FAMILIES:
        with pytest.raises(ValueError, match="EVIDENCE_FREEZE_MODEL_PROHIBITED"):
            assert_non_frozen_model_family(frozen)
        with pytest.raises(ValueError, match="EVIDENCE_FREEZE_MODEL_PROHIBITED"):
            compare_non_frozen_models([{"family": frozen, "name": f"bad_{frozen}"}])

    with pytest.raises(ValueError, match="UNSUPPORTED_AI_MODEL_FAMILY"):
        assert_non_frozen_model_family("unknown_model")


def test_deep_sequence_input_lineage_baselines_and_adapter_closure(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    s1 = _make_seq_series(280, seed=5)
    spec = _make_deep_spec()
    now_dt = datetime(2024, 1, 14, tzinfo=timezone.utc)

    r1, _, _ = dsj.run_spec(data_dir, "DS-20240113-01", "ds 1", spec, "a" * 64, now=now_dt, series_override=s1)
    r2, _, _ = dsj.run_spec(data_dir, "DS-20240113-01", "ds 1", spec, "a" * 64, now=now_dt, series_override=s1)

    assert r1["input_lineage"]["logical_dataset_hash"] == r2["input_lineage"]["logical_dataset_hash"]
    assert r1["input_lineage"]["bars"] == 280
    assert set(r1["baseline_comparison"].keys()) >= {
        "always_long",
        "trailing_sign",
        "zero_flat",
        "excess_sharpe_vs_always_long",
        "excess_sharpe_vs_trailing_sign",
        "beats_always_long",
        "beats_trailing_sign",
    }

    # Perturbing one close changes logical_dataset_hash
    c_mod = s1.close.copy()
    c_mod[10] *= 1.01
    s_mod = OHLCVSeries(
        ts=s1.ts,
        open=s1.open,
        high=s1.high,
        low=s1.low,
        close=c_mod,
        volume=s1.volume,
        timeframe_minutes=s1.timeframe_minutes,
    )
    r_mod, _, _ = dsj.run_spec(data_dir, "DS-20240113-02", "ds mod", spec, "a" * 64, now=now_dt, series_override=s_mod)
    assert r_mod["input_lineage"]["logical_dataset_hash"] != r1["input_lineage"]["logical_dataset_hash"]

    # Outer adapter + closure replay
    env1 = adapt_exploratory_result(r1)
    env2 = adapt_exploratory_result(r2)
    assert env1.authorizes_orders is False
    assert env1.lineage.logical_dataset_hash == r1["input_lineage"]["logical_dataset_hash"]
    assert env1.lineage.quality_report_hash is not None
    assert env1.credibility.reproducibility == "VERIFIED"

    closure = build_exploratory_closure_report(env1, replay_envelope=env2)
    assert closure["authorizes_orders"] is False
    assert closure["deterministic_replay_match"] is True
    assert closure["lineage_completeness"]["slots"]["logical_dataset_hash"] is True
    assert closure["lineage_completeness"]["slots"]["quality_report_hash"] is True


def test_har_rv_benchmark_and_three_clock_time_hygiene() -> None:
    closes = _make_clustered_vol_1h_closes(4800, seed=99)
    res1 = evaluate_har_rv_benchmark(closes, symbol="BTCUSDT", record_id="HAR-01")
    res2 = evaluate_har_rv_benchmark(closes, symbol="BTCUSDT", record_id="HAR-01")

    assert res1["family"] == "har_rv_volatility"
    assert res1["task_kind"] == TASK_RISK_VOLATILITY
    assert res1["freeze_policy"] == FREEZE_POLICY_ID
    assert res1["stat_kind"] == "EXPLORATORY"
    assert res1["authorizes_orders"] is False
    assert res1["time_hygiene"]["valid"] is True
    assert res1["metrics"]["n"] >= 30
    assert res1["baseline_comparison"]["qlike_har"] is not None
    assert res1["baseline_comparison"]["dm_qlike_har_vs_naive"] is not None
    assert res1["input_lineage"]["logical_dataset_hash"] == res2["input_lineage"]["logical_dataset_hash"]


def test_cross_model_unified_comparison_separates_alpha_and_risk(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    build_research_store(data_dir)

    # 1. Weekly ML factor (non-frozen)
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
    m_res, _, _ = mxj.run_spec(data_dir, "MX-20230712-01", "ridge factor", m_spec, "1" * 64, now=NOW)

    # 2. Deep Sequence (non-frozen)
    d_res, _, _ = dsj.run_spec(
        data_dir,
        "DS-20240113-01",
        "gru seq",
        _make_deep_spec(),
        "2" * 64,
        now=datetime(2024, 1, 14, tzinfo=timezone.utc),
        series_override=_make_seq_series(280, seed=5),
    )

    # 3. HAR-RV volatility (non-frozen, risk task)
    har_res = evaluate_har_rv_benchmark(_make_clustered_vol_1h_closes(4800, seed=99), symbol="BTCUSDT", record_id="HAR-01")

    cmp1 = compare_non_frozen_models([m_res, d_res, har_res])
    cmp2 = compare_non_frozen_models([har_res, d_res, m_res])

    assert cmp1["freeze_policy"] == FREEZE_POLICY_ID
    assert cmp1["stat_kind"] == "EXPLORATORY"
    assert cmp1["authorizes_orders"] is False
    assert cmp1["total_models"] == 3
    assert len(cmp1["return_alpha_models"]) == 2
    assert [r["record_id"] for r in cmp1["return_alpha_models"]] == sorted(
        [m_res["record_id"], d_res["record_id"]]
    )
    assert not any(r["dsr_evaluated"] for r in cmp1["return_alpha_models"])
    assert len(cmp1["risk_volatility_models"]) == 1
    assert all(r["task_kind"] == TASK_RETURN_ALPHA for r in cmp1["return_alpha_models"])
    assert all(r["task_kind"] == TASK_RISK_VOLATILITY for r in cmp1["risk_volatility_models"])
    assert cmp1["benchmark_sha256"] == cmp2["benchmark_sha256"]
