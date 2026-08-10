"""Wave N P4 - Learning Loop Driver (production data_dir) + H4 action items."""

from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.alpha.learning_driver import (
    LearningLoopDriverConfig,
    list_h4_action_items,
    run_production_learning_driver,
)


def _seed_outcomes(data_dir: Path) -> None:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    alpha_ref = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    ).register(
        alpha_ref=alpha_ref,
        hypothesis_id="ob_alpha_v1",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
    )
    DecisionLedger(data_dir / "sigforge_decision_ledger.db").append(
        correlation_id="t1",
        stage="TRADE_INTENT",
        ref_id="intent_1",
        payload={"intent_id": "intent_1", "alpha_ref": alpha_ref},
    )
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    eval_ledger.append(
        trace_id="t1",
        symbol="BTC/USDT",
        kind="live_alpha",
        payload={"correlation_id": "t1", "pnl_pct": 0.02},
    )
    eval_ledger.append(
        trace_id="v1",
        symbol="BTC/USDT",
        kind="alpha_validation",
        payload={
            "measurement_source": "measured",
            "hypothesis_id": "ob_alpha_v1",
            "ic_mean": 0.08,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
            "decay": 0.1,
            "timestamp": "2026-06-01T00:00:00Z",
        },
    )


def test_production_driver_disabled_skips(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_outcomes(data_dir)
    result = run_production_learning_driver(
        data_dir=data_dir,
        config=LearningLoopDriverConfig(),
    )
    assert result.skipped is True
    assert "enabled" in result.reason


def test_production_driver_force_runs(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_outcomes(data_dir)
    result = run_production_learning_driver(
        data_dir=data_dir,
        config=LearningLoopDriverConfig(),
        force=True,
    )
    assert result.skipped is False
    assert result.report is not None
    assert result.report.triggers
    assert result.report.recorded_ids


def test_production_driver_enabled_and_throttled(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_outcomes(data_dir)
    # First run records triggers (last-run marker).
    run_production_learning_driver(
        data_dir=data_dir,
        config=LearningLoopDriverConfig(enabled=True),
    )
    throttled = run_production_learning_driver(
        data_dir=data_dir,
        config=LearningLoopDriverConfig(enabled=True, min_interval_sec=3600.0),
    )
    assert throttled.skipped is True
    assert "throttled" in throttled.reason


def test_h4_action_items_read_only(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_outcomes(data_dir)
    run_production_learning_driver(
        data_dir=data_dir,
        config=LearningLoopDriverConfig(),
        force=True,
    )
    items = list_h4_action_items(data_dir=data_dir)
    assert items
    for item in items:
        assert item["marker"] == "HUMAN ACTION REQUIRED"
        assert item["advisory_only"] is True
        assert item["hint"]


def test_h4_action_items_empty(tmp_path: Path) -> None:
    assert list_h4_action_items(data_dir=tmp_path / "empty") == ()
