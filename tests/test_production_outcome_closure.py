"""Wave N P3 - Outcome Closure (production data_dir -> assessment).

Fill -> eval ledger -> attribution -> learning assessment over a profile
data_dir; triggers derivable from assessments. Read-only.
"""

from __future__ import annotations

from pathlib import Path

from sigforge.layer7_evolution.alpha.learning_triggers import (
    build_learning_triggers,
    run_production_learning_closure,
)


def _seed_outcomes(data_dir: Path) -> str:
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
    return alpha_ref


def test_production_closure_returns_assessment(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    alpha_ref = _seed_outcomes(data_dir)
    report = run_production_learning_closure(data_dir=data_dir)
    assert report.no_data is False
    assert report.total_trades == 1
    assert report.coverage_ratio == 1.0
    assert len(report.assessments) == 1
    assessment = report.assessments[0]
    assert assessment.alpha_ref == alpha_ref
    assert assessment.health_state == "healthy"


def test_production_closure_triggers_derivable(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_outcomes(data_dir)
    report = run_production_learning_closure(data_dir=data_dir)
    triggers = tuple(
        trigger
        for assessment in report.assessments
        for trigger in build_learning_triggers(assessment)
    )
    assert triggers  # advisory triggers derivable from real closure
    assert all(t.advisory_only for t in triggers)


def test_production_closure_empty_no_data(tmp_path: Path) -> None:
    report = run_production_learning_closure(data_dir=tmp_path / "empty")
    assert report.no_data is True
    assert report.assessments == ()


def test_production_closure_report_to_dict(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_outcomes(data_dir)
    report = run_production_learning_closure(data_dir=data_dir)
    payload = report.to_dict()
    assert payload["total_trades"] == 1
    assert payload["assessments"][0]["alpha_ref"] == (
        "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    )
