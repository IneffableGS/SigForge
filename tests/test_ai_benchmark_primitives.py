"""Isolated unit tests for non-frozen Financial AI calibration, leakage, artifacts & smoothing."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from sigforge.layer7_evolution.research.ai_model_benchmark import (
    SignalSmoothingConfig,
    apply_signal_smoothing,
    apply_turnover_buffer,
    check_truncation_invariance,
    compute_probability_calibration,
    persist_model_artifact,
    verify_model_artifact,
)


def test_probability_calibration_brier_logloss_ece_and_nan_handling() -> None:
    # Well-calibrated predictions vs deliberately miscalibrated predictions
    y_true = [0, 0, 0, 0, 1, 1, 1, 1, float("nan"), 1]
    y_prob_good = [0.1, 0.1, 0.2, 0.2, 0.8, 0.8, 0.9, 0.9, 0.5, float("nan")]
    y_prob_bad = [0.9, 0.9, 0.8, 0.8, 0.2, 0.2, 0.1, 0.1, 0.5, float("nan")]

    cal_good = compute_probability_calibration(y_true, y_prob_good, n_bins=5)
    cal_bad = compute_probability_calibration(y_true, y_prob_bad, n_bins=5)

    assert cal_good["status"] == "EVALUATED"
    assert cal_good["stat_kind"] == "EXPLORATORY"
    assert cal_good["n_obs"] == 8
    assert cal_good["n_dropped"] == 2
    assert cal_good["brier_score"] < 0.05
    assert cal_good["log_loss"] < 0.25
    assert cal_good["ece"] < 0.20

    assert cal_bad["brier_score"] > cal_good["brier_score"]
    assert cal_bad["log_loss"] > cal_good["log_loss"]
    assert cal_bad["ece"] > cal_good["ece"]

    # All-NaN input returns INSUFFICIENT_DATA cleanly
    cal_empty = compute_probability_calibration([float("nan")], [0.5])
    assert cal_empty["status"] == "INSUFFICIENT_DATA"
    assert cal_empty["brier_score"] is None
    assert cal_empty["n_dropped"] == 1


def test_truncation_invariance_checker_clean_vs_leaky_pipeline() -> None:
    prices = [100.0, 102.0, 101.0, 105.0, 108.0, 120.0, 140.0]

    def causal_builder(seq: list[float]) -> dict[int, dict[str, object]]:
        out: dict[int, dict[str, object]] = {}
        for t in range(1, len(seq)):
            out[t] = {"symbols": ["BTCUSDT"], "X": np.array([[seq[t] / seq[t - 1] - 1.0]])}
        return out

    def leaky_builder(seq: list[float]) -> dict[int, dict[str, object]]:
        # Future-sample z-score normalization leaks future prices into past features!
        mean_all = float(np.mean(seq))
        out: dict[int, dict[str, object]] = {}
        for t in range(1, len(seq)):
            out[t] = {"symbols": ["BTCUSDT"], "X": np.array([[seq[t] - mean_all]])}
        return out

    clean = check_truncation_invariance(
        causal_builder, full_input=prices, truncated_input=prices[:5], cutoff_ts=4
    )
    assert clean["status"] == "CLEAN"
    assert clean["alert_count"] == 0
    assert clean["truncation_leakage_alerts"] == []
    assert clean["timestamps_checked"] == 3

    leaky = check_truncation_invariance(
        leaky_builder, full_input=prices, truncated_input=prices[:5], cutoff_ts=4
    )
    assert leaky["status"] == "LEAKAGE_DETECTED"
    assert leaky["alert_count"] == 3
    assert all(a["reason"] == "FEATURE_VALUE_DRIFT" for a in leaky["truncation_leakage_alerts"])


def test_model_artifact_deterministic_sha256_and_tamper_detection(tmp_path: Path) -> None:
    weights = {"coef": [0.12345678901234, -0.5], "intercept": 0.01}
    preds = {"2025-01-06": {"BTCUSDT": 0.42, "ETHUSDT": -0.18}}
    meta = {"family": "weekly_ml_factor", "seed": 0}

    a1 = persist_model_artifact(
        tmp_path / "run1",
        model_name="Ridge",
        weights_or_params=weights,
        predictions=preds,
        metadata=meta,
    )
    a2 = persist_model_artifact(
        tmp_path / "run2",
        model_name="Ridge",
        weights_or_params=weights,
        predictions=preds,
        metadata=meta,
    )
    assert a1["artifact_sha256"] == a2["artifact_sha256"]
    assert a1["stat_kind"] == "EXPLORATORY"
    assert a1["authorizes_orders"] is False

    ok = verify_model_artifact(a1["artifact_path"], a1["artifact_sha256"])
    assert ok["verified"] is True
    assert ok["reason"] == "OK"

    # Tamper with persisted bytes -> verification must fail closed
    p = Path(a1["artifact_path"])
    p.write_bytes(p.read_bytes() + b" ")
    bad = verify_model_artifact(p, a1["artifact_sha256"])
    assert bad["verified"] is False
    assert bad["reason"] == "SHA256_MISMATCH"

    # Non-finite weights must be rejected
    with pytest.raises(ValueError, match="non-finite"):
        persist_model_artifact(
            tmp_path / "bad",
            model_name="NaNModel",
            weights_or_params={"coef": [float("nan")]},
            predictions={},
        )


def test_signal_smoothing_and_turnover_buffer_causality_and_backward_compat() -> None:
    scores = {
        1: {"BTC": 1.0, "ETH": -1.0},
        2: {"BTC": -1.0, "ETH": 1.0},
        3: {"BTC": 1.0, "ETH": -1.0},
        4: {"BTC": 0.2, "ETH": -0.2},
    }

    # Default disabled config is exact identity passthrough
    default_cfg = SignalSmoothingConfig()
    assert default_cfg.enabled is False
    assert apply_signal_smoothing(scores, default_cfg) == scores

    # Enabled EMA smoothing is strictly causal (changing t=4 does not change t<=3)
    smooth_cfg = SignalSmoothingConfig(enabled=True, ema_alpha=0.5)
    s_full = apply_signal_smoothing(scores, smooth_cfg)
    scores_mut = {**scores, 4: {"BTC": 99.0, "ETH": -99.0}}
    s_mut = apply_signal_smoothing(scores_mut, smooth_cfg)
    for t in (1, 2, 3):
        assert s_full[t] == s_mut[t]
    assert s_full[2]["BTC"] == pytest.approx(0.0)  # 0.5 * (-1) + 0.5 * 1

    # Turnover buffer suppresses small weight jitter & reduces turnover
    targets = {
        1: {"BTC": 0.50, "ETH": -0.50},
        2: {"BTC": 0.53, "ETH": -0.47},  # delta=0.03 < band=0.05 -> held flat
        3: {"BTC": 0.20, "ETH": -0.80},  # delta=0.30 >= band=0.05 -> rebalanced
    }
    assert apply_turnover_buffer(targets, default_cfg) == targets

    buf_cfg = SignalSmoothingConfig(enabled=True, min_weight_delta=0.05)
    buffered = apply_turnover_buffer(targets, buf_cfg)
    assert buffered[2] == buffered[1]
    assert buffered[3] == pytest.approx({"BTC": 0.20, "ETH": -0.80})
