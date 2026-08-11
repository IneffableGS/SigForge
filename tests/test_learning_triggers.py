"""Wave L Phase 2 - Lifecycle Trigger Seam + Revalidation/Retrain triggers.

Advisory triggers derived from LearningAssessment; recorded into the EXISTING
evaluation ledger (kind ``alpha_learning_trigger``). Never auto-suspends /
retires / promotes / retrains. Reuses S21 ``revalidation_due`` for freshness.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.learning_loop import (
    build_learning_assessment,
)
from sigforge.layer7_evolution.alpha.learning_triggers import (
    LearningTrigger,
    TriggerRunReport,
    align_revalidation_due,
    build_learning_triggers,
    record_learning_triggers,
    run_learning_loop_triggers,
)


def _validation(**overrides) -> dict:
    base = {
        "ic_mean": 0.08,
        "ic_ir": 0.9,
        "stability": 0.8,
        "walk_forward_passed": True,
        "decay": 0.1,
        "timestamp": "2026-08-10T00:00:00Z",
    }
    base.update(overrides)
    return base


def _healthy_assessment(**kwargs) -> "object":
    return build_learning_assessment(
        alpha_ref="ob_1",
        attribution={
            "trades": 10,
            "wins": 7,
            "win_rate": 0.7,
            "total_pnl_pct": 0.12,
            "avg_pnl_pct": 0.012,
        },
        coverage_ratio=1.0,
        validation=_validation(),
        decay=0.1,
        as_of="2026-08-10T00:00:00Z",
        now="2026-08-10T00:00:00Z",
        **kwargs,
    )


def test_no_triggers_for_healthy() -> None:
    triggers = build_learning_triggers(
        _healthy_assessment(),
        now="2026-08-10T00:00:00Z",
    )
    assert triggers == ()


def test_suspend_and_revalidate_triggers() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(decay=0.9, timestamp="2026-06-01T00:00:00Z"),
        decay=0.9,
        as_of="2026-06-01T00:00:00Z",
        now="2026-08-10T00:00:00Z",
    )
    triggers = build_learning_triggers(
        assessment,
        max_interval_days=30,
        now="2026-08-10T00:00:00Z",
    )
    kinds = {t.kind for t in triggers}
    # decay breach + stale validation -> suspend + revalidate + retrain
    assert kinds == {"suspend", "revalidate", "retrain"}
    for trigger in triggers:
        assert trigger.advisory_only is True


def test_retire_trigger_from_rising_decay() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(decay=0.9),
        decay=0.9,
        decay_trend="rising",
    )
    triggers = build_learning_triggers(assessment)
    assert "retire" in {t.kind for t in triggers}


def test_retrain_trigger_when_due_and_unhealthy() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(
            ic_mean=-0.05,
            ic_ir=-0.4,
            stability=0.2,
            walk_forward_passed=False,
            decay=0.9,
            timestamp="2026-06-01T00:00:00Z",
        ),
        decay=0.9,
        as_of="2026-06-01T00:00:00Z",
        now="2026-08-10T00:00:00Z",
    )
    triggers = build_learning_triggers(
        assessment,
        max_interval_days=30,
        now="2026-08-10T00:00:00Z",
    )
    kinds = {t.kind for t in triggers}
    assert "revalidate" in kinds
    assert "retrain" in kinds
    assert "suspend" in kinds


def test_no_duplicate_kinds() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(decay=0.9),
        decay=0.9,
        decay_trend="rising",
        as_of="2026-06-01T00:00:00Z",
        now="2026-08-10T00:00:00Z",
    )
    triggers = build_learning_triggers(
        assessment,
        max_interval_days=30,
        now="2026-08-10T00:00:00Z",
    )
    kinds = [t.kind for t in triggers]
    assert len(kinds) == len(set(kinds))


def test_align_revalidation_due_reuses_s21_semantics() -> None:
    assert align_revalidation_due(
        as_of="2026-06-01T00:00:00Z",
        max_interval_days=30,
        now="2026-08-10T00:00:00Z",
    ) is True
    assert align_revalidation_due(
        as_of="2026-08-10T00:00:00Z",
        max_interval_days=30,
        now="2026-08-10T00:00:00Z",
    ) is False
    assert align_revalidation_due(as_of=None) is True


def test_record_learning_triggers_writes_existing_ledger(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    eval_ledger = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    triggers = build_learning_triggers(
        build_learning_assessment(
            alpha_ref="ob_1",
            validation=_validation(decay=0.9),
            decay=0.9,
            as_of="2026-06-01T00:00:00Z",
            now="2026-08-10T00:00:00Z",
        ),
        max_interval_days=30,
        now="2026-08-10T00:00:00Z",
    )
    ids = record_learning_triggers(
        eval_ledger,
        triggers,
        trace_id="learning-loop",
        symbol="BTC/USDT",
        operator="test",
    )
    assert len(ids) == len(triggers)
    rows = eval_ledger.by_kind("alpha_learning_trigger")
    assert len(rows) == len(triggers)
    payload = rows[0]["payload"]
    assert payload["advisory_only"] is True
    assert payload["operator"] == "test"
    assert payload["kind"] in {"suspend", "revalidate"}


def _seed_profile(data_dir: Path) -> None:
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


def test_run_learning_loop_triggers_production_path(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    report = run_learning_loop_triggers(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        operator="test",
        now="2026-08-10T00:00:00Z",
        max_interval_days=30,
    )
    assert report.no_data is False
    assert report.triggers
    assert len(report.recorded_ids) == len(report.triggers)
    kinds = {t.kind for t in report.triggers}
    assert "revalidate" in kinds  # validation from 2026-06-01 is stale
    assert "suspend" not in kinds  # healthy + no decay breach
    assert eval_ledger.by_kind("alpha_learning_trigger")


def test_run_learning_loop_triggers_no_data(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = tmp_path / "data"
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    report = run_learning_loop_triggers(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=None,
    )
    assert report.no_data is True
    assert report.triggers == ()
    assert report.recorded_ids == ()
    assert eval_ledger.by_kind("alpha_learning_trigger") == []


def test_report_to_dict() -> None:
    assessment = build_learning_assessment(
        alpha_ref="ob_1",
        validation=_validation(decay=0.9),
        decay=0.9,
        as_of="2026-06-01T00:00:00Z",
        now="2026-08-10T00:00:00Z",
    )
    triggers = build_learning_triggers(
        assessment,
        max_interval_days=30,
        now="2026-08-10T00:00:00Z",
    )
    report = TriggerRunReport(
        triggers=triggers,
        recorded_ids=(1, 2),
        total_trades=10,
        coverage_ratio=1.0,
        no_data=False,
    )
    payload = report.to_dict()
    assert payload["triggers"][0]["advisory_only"] is True
    assert payload["recorded_ids"] == [1, 2]


def test_cli_alpha_learning_triggers(tmp_path: Path, capsys) -> None:
    import argparse

    from sigforge.cli.admin import cmd_alpha_learning_triggers

    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    args = argparse.Namespace(
        data_dir=str(data_dir),
        operator="test",
        json=True,
    )
    rc = cmd_alpha_learning_triggers(args)
    assert rc == 0
    payload = __import__("json").loads(capsys.readouterr().out)
    assert payload["no_data"] is False
    assert payload["triggers"]
