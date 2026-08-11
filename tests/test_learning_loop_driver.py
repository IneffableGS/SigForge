"""Wave L Phase 3 - Loop Driver Wiring + H4 human consumption entry.

Controlled on-demand/scheduled invocation of the learning loop + read-only
status of existing advisory triggers (HUMAN ACTION REQUIRED). Advisory-only:
never auto-suspends / retires / promotes / retrains.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.learning_driver import (
    DriverRunResult,
    LearningLoopDriverConfig,
    h4_action_hint,
    run_learning_loop_driver,
)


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


def _ledgers(data_dir: Path):
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    return eval_ledger, dec_ledger, registry


def test_driver_disabled_skips_fail_closed(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    eval_ledger, dec_ledger, registry = _ledgers(data_dir)
    result = run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        config=LearningLoopDriverConfig(),
    )
    assert result.skipped is True
    assert "enabled" in result.reason
    assert eval_ledger.by_kind("alpha_learning_trigger") == []


def test_driver_force_runs_when_disabled(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    eval_ledger, dec_ledger, registry = _ledgers(data_dir)
    result = run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        config=LearningLoopDriverConfig(),
        force=True,
    )
    assert result.skipped is False
    assert result.report is not None
    assert result.report.triggers
    assert eval_ledger.by_kind("alpha_learning_trigger")


def test_driver_enabled_runs(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    eval_ledger, dec_ledger, registry = _ledgers(data_dir)
    result = run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        config=LearningLoopDriverConfig(enabled=True),
    )
    assert result.skipped is False
    assert result.report.triggers


def test_driver_throttled_skips(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.alpha.learning_triggers import (
        LearningTrigger,
        record_learning_triggers,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    eval_ledger, dec_ledger, registry = _ledgers(data_dir)
    # Seed a "recent" advisory trigger as the last-run marker.
    record_learning_triggers(
        eval_ledger,
        (
            LearningTrigger(
                alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
                kind="revalidate",
            ),
        ),
        operator="test",
    )
    result = run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        config=LearningLoopDriverConfig(
            enabled=True,
            min_interval_sec=3600.0,
        ),
        now="2026-08-10T00:10:00Z",
    )
    assert result.skipped is True
    assert "throttled" in result.reason

    forced = run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        config=LearningLoopDriverConfig(
            enabled=True,
            min_interval_sec=3600.0,
        ),
        force=True,
        now="2026-08-10T00:10:00Z",
    )
    assert forced.skipped is False


def test_driver_no_data_runs_empty(tmp_path: Path) -> None:
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = tmp_path / "data"
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    result = run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=None,
        config=LearningLoopDriverConfig(enabled=True),
    )
    assert result.skipped is False
    assert result.report.no_data is True
    assert result.report.triggers == ()
    assert eval_ledger.by_kind("alpha_learning_trigger") == []


@pytest.mark.parametrize(
    ("kind", "fragment"),
    [
        ("suspend", "alpha-lifecycle"),
        ("retire", "alpha-lifecycle"),
        ("revalidate", "model-revalidation-status"),
        ("retrain", "retrain"),
    ],
)
def test_h4_action_hint_mapping(kind: str, fragment: str) -> None:
    hint = h4_action_hint(kind, alpha_ref="ob_1")
    assert fragment in hint


def test_driver_result_to_dict() -> None:
    result = DriverRunResult(skipped=True, reason="driver not enabled (fail-closed)")
    payload = result.to_dict()
    assert payload["skipped"] is True
    assert "enabled" in payload["reason"]


def _seed_trigger_records(eval_ledger) -> None:
    from sigforge.layer7_evolution.alpha.learning_triggers import (
        LearningTrigger,
        record_learning_triggers,
    )

    record_learning_triggers(
        eval_ledger,
        (
            LearningTrigger(
                alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
                kind="revalidate",
            ),
            LearningTrigger(
                alpha_ref="ob_ob_alpha_v1_BTC_USDT_12_9352399f",
                kind="suspend",
            ),
        ),
        operator="test",
    )


def test_cli_status_marks_human_action_required(tmp_path: Path, capsys) -> None:
    import argparse

    from sigforge.cli.admin import cmd_alpha_learning_triggers

    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    eval_ledger, _, _ = _ledgers(data_dir)
    _seed_trigger_records(eval_ledger)
    args = argparse.Namespace(
        data_dir=str(data_dir),
        operator="test",
        json=True,
        action="status",
    )
    rc = cmd_alpha_learning_triggers(args)
    assert rc == 0
    payload = __import__("json").loads(capsys.readouterr().out)
    assert payload["human_action_required"] is True
    assert payload["count"] == 2
    assert all(r["advisory_only"] is True for r in payload["records"])
    assert any("HUMAN ACTION REQUIRED" in r["marker"] for r in payload["records"])


def test_cli_run_default_unchanged_shape(tmp_path: Path, capsys) -> None:
    import argparse

    from sigforge.cli.admin import cmd_alpha_learning_triggers

    data_dir = tmp_path / "data"
    _seed_profile(data_dir)
    args = argparse.Namespace(
        data_dir=str(data_dir),
        operator="test",
        json=True,
        action="run",
    )
    rc = cmd_alpha_learning_triggers(args)
    assert rc == 0
    payload = __import__("json").loads(capsys.readouterr().out)
    assert "triggers" in payload
    assert "no_data" in payload
