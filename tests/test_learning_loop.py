"""Wave L Phase 1 - Closed-Loop Outcome -> Learning assessment core.

Read-only assembly of attribution + validation + health + decay into per-alpha
learning assessments. Reuses G4 attribution, G1 trace resolver, H2 health and
H3 decay. Never writes; never auto-suspends/retires/promotes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.learning_loop import (
    LearningAssessment,
    LearningLoopReport,
    assess_learning_loop,
    build_learning_assessment,
)
from tests.alpha_test_clock import TEST_NOW_ISO, iso_before


def _attribution() -> dict:
    return {
        "trades": 10,
        "wins": 7,
        "win_rate": 0.7,
        "total_pnl_pct": 0.12,
        "avg_pnl_pct": 0.012,
    }


def _validation() -> dict:
    return {
        "ic_mean": 0.08,
        "ic_ir": 0.9,
        "stability": 0.8,
        "walk_forward_passed": True,
        "decay": 0.1,
        "timestamp": iso_before(days=5),
    }


def test_build_assessment_full_inputs() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        attribution=_attribution(),
        coverage_ratio=1.0,
        validation=_validation(),
        decay=0.1,
        as_of=iso_before(days=5),
        now=TEST_NOW_ISO,
    )
    assert assessment.no_data is False
    assert assessment.trades == 10
    assert assessment.win_rate == 0.7
    assert assessment.total_pnl_pct == 0.12
    assert assessment.health_state == "healthy"
    assert assessment.health_score is not None
    assert assessment.decay == 0.1
    assert assessment.decay_breach is False
    assert assessment.recommend_suspend is False
    assert assessment.recommend_retire is False
    assert assessment.revalidation_due is False


def test_build_assessment_fail_closed_no_data() -> None:
    assessment = build_learning_assessment(alpha_ref="ob_1")
    assert assessment.no_data is True
    assert assessment.health_state == "not_scored"
    assert assessment.recommend_suspend is False
    assert assessment.recommend_retire is False


def test_build_assessment_decay_breach_recommends_suspend() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(),
        decay=0.9,
    )
    assert assessment.decay_breach is True
    assert assessment.recommend_suspend is True


def test_build_assessment_decay_rising_recommends_retire() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(),
        decay=0.9,
        decay_trend="rising",
    )
    assert assessment.recommend_retire is True
    assert assessment.recommend_suspend is True


def test_revalidation_due_when_stale() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(),
        as_of=iso_before(days=70),
        revalidation_window_days=30,
        now=TEST_NOW_ISO,
    )
    assert assessment.revalidation_due is True


def test_revalidation_due_when_as_of_missing() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(),
        as_of=None,
    )
    assert assessment.revalidation_due is True


def test_assessment_to_dict_serializable() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        attribution=_attribution(),
        validation=_validation(),
        decay=0.1,
    )
    payload = assessment.to_dict()
    assert payload["alpha_ref"] == "ob_1"
    assert payload["health_state"] == "healthy"
    assert payload["recommend_suspend"] is False


def _seed_profile(data_dir: Path) -> str:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    alpha_ref = "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    registry.register(
        alpha_ref=alpha_ref,
        hypothesis_id="ob_alpha_v1",
        source="alpha-produce",
        evidence_fingerprints={"ic_envelope": "fp_abc"},
    )
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    dec_ledger.append(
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
            "timestamp": iso_before(days=5),
        },
    )
    return alpha_ref


def test_assess_learning_loop_production_path(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = tmp_path / "data"
    alpha_ref = _seed_profile(data_dir)
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")

    report = assess_learning_loop(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        now=TEST_NOW_ISO,
    )
    assert report.no_data is False
    assert report.total_trades == 1
    assert report.coverage_ratio == 1.0
    assert len(report.assessments) == 1
    assessment = report.assessments[0]
    assert assessment.alpha_ref == alpha_ref
    assert assessment.trades == 1
    assert assessment.win_rate == 1.0
    assert assessment.health_state == "healthy"
    assert assessment.decay_breach is False
    assert assessment.recommend_suspend is False
    assert assessment.revalidation_due is False


def test_assess_learning_loop_no_data(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = tmp_path / "data"
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    report = assess_learning_loop(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=None,
    )
    assert report.no_data is True
    assert report.assessments == ()


def test_assess_learning_loop_report_to_dict(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    report = assess_learning_loop(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
    )
    payload = report.to_dict()
    assert payload["total_trades"] == 1
    assert payload["assessments"][0]["alpha_ref"] == (
        "ob_ob_alpha_v1_BTC_USDT_12_9352399f"
    )
