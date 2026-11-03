"""Experiment 0 operator CLI tests (no live calls)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sigforge.cli.experiment_operator import (
    EXPERIMENT0_PROPOSAL_ENABLED,
    EXPERIMENT0_REAL_EXECUTION_ENABLED,
    _guard_proposal,
    _guard_real_execution,
    main,
)
from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.live_readiness import (
    EXPERIMENT_LIVE_BLOCKED,
    EXPERIMENT_LIVE_READY,
    evaluate_experiment_live_readiness,
)
from sigforge.experiments.store import ExperimentalStore


def _definition() -> ExperimentalStrategyDefinition:
    return ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )


def test_real_execution_gate_is_off() -> None:
    assert EXPERIMENT0_REAL_EXECUTION_ENABLED is False


def test_proposal_gate_is_on_for_phase_8_4a_21b() -> None:
    # Phase 8.4A-21B authorizes strategy -> PendingApproval only.
    assert EXPERIMENT0_PROPOSAL_ENABLED is True


def test_proposal_and_real_execution_are_distinct_gates() -> None:
    assert EXPERIMENT0_PROPOSAL_ENABLED is not EXPERIMENT0_REAL_EXECUTION_ENABLED


def test_real_gate_blocks_real_commands_without_enablement(monkeypatch) -> None:
    # The gate mechanism must block whenever the code constant is off,
    # independently of the current Authorization A value of the constant
    # (whose policy value is pinned by test_real_execution_gate_is_off).
    import sigforge.cli.experiment_operator as exp0

    monkeypatch.setattr(exp0, "EXPERIMENT0_REAL_EXECUTION_ENABLED", False)

    class Args:
        consent_real = True

    assert _guard_real_execution(Args()) == 4


def test_proposal_gate_allows_consented_proposal_when_enabled() -> None:
    class Args:
        consent_real = True

    assert _guard_proposal(Args()) is None


def test_proposal_gate_requires_consent_marker() -> None:
    class Args:
        consent_real = False

    assert _guard_proposal(Args()) == 4


def test_preflight_requires_consent_marker() -> None:
    assert main(["preflight"]) == 4


def test_propose_requires_consent_marker() -> None:
    assert main(["propose"]) == 4


def test_real_execution_commands_fail_closed(monkeypatch) -> None:
    # With the real-execution constant off, consent alone can never reach
    # confirm/exit (no app build, no venue contact).
    import sigforge.cli.experiment_operator as exp0

    monkeypatch.setattr(exp0, "EXPERIMENT0_REAL_EXECUTION_ENABLED", False)
    for command in ("confirm", "exit"):
        assert main([command, "--consent-real"]) == 4
    assert main(["confirm", "--approval-id", "appr-x", "--consent-real"]) == 4


# ------------------------- minimum live fix: operator confirmation wiring


def test_confirm_requires_approval_id_before_any_live_runtime(monkeypatch) -> None:
    """Even with the real-execution gate open, confirm cannot run blind."""
    import sigforge.cli.experiment_operator as exp0

    monkeypatch.setattr(exp0, "EXPERIMENT0_REAL_EXECUTION_ENABLED", True)
    # No approval id -> refused before any app build / venue contact.
    assert exp0.main(["confirm", "--consent-real"]) == 2


def test_confirm_and_exit_keep_requiring_consent_marker(monkeypatch) -> None:
    import sigforge.cli.experiment_operator as exp0

    monkeypatch.setattr(exp0, "EXPERIMENT0_REAL_EXECUTION_ENABLED", True)
    assert exp0.main(["confirm", "--approval-id", "appr-x"]) == 4
    assert exp0.main(["exit"]) == 4


def test_admit_requires_consent_and_approver() -> None:
    assert main(["admit"]) == 4
    assert main(["admit", "--consent-real"]) == 4


def test_admit_appends_a_fresh_append_only_admission(tmp_path) -> None:
    data_dir = tmp_path / "exp0"
    args = [
        "admit",
        "--data-dir",
        str(data_dir),
        "--approver",
        "human-gate-1",
        "--consent-real",
    ]
    assert main(args) == 0
    store = ExperimentalStore(data_dir / "experiments" / "experiment0.jsonl")
    admission = store.admission_for("exp-0")
    assert admission is not None
    assert admission["status"] == "APPROVED"
    assert admission["approver"] == "human-gate-1"
    assert admission["strategy_fingerprint"] == _definition().fingerprint()
    approved_at = datetime.fromisoformat(admission["approved_at_utc"])
    assert (datetime.now(timezone.utc) - approved_at).total_seconds() < 60

    # Append-only: a second admission adds a NEW row and becomes the effective one.
    assert main([*args, "--approver", "human-gate-2"]) == 0
    rows = [
        line
        for line in (
            data_dir / "experiments" / "experiment0.jsonl"
        ).read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    admissions = [r for r in rows if '"kind": "admission"' in r]
    assert len(admissions) == 2
    assert store.admission_for("exp-0")["approver"] == "human-gate-2"


# ------------------------- minimum live fix: admission lifetime semantics


def _readiness(admission: dict | None):
    return evaluate_experiment_live_readiness(
        definition=_definition(),
        admission=admission,
        runtime_truth_ok=True,
        venue_readiness_ok=True,
        i1=True,
        i2=True,
        i3=True,
        hitl_ok=True,
        protector_enabled=True,
        open_position=False,
        conflicting_experiment=False,
        recovery_ready=True,
        kill_switch_ok=True,
    )


def _admission(approved_at: datetime, *, approver: str = "human-gate") -> dict:
    return {
        "kind": "admission",
        "experiment_id": "exp-0",
        "status": "APPROVED",
        "approver": approver,
        "strategy_fingerprint": _definition().fingerprint(),
        "approved_at_utc": approved_at.isoformat(),
    }


def test_expired_admission_can_never_be_used() -> None:
    verdict = _readiness(
        _admission(datetime.now(timezone.utc) - timedelta(days=8))
    )
    assert verdict.verdict == EXPERIMENT_LIVE_BLOCKED
    assert "admission expired" in verdict.reasons


def test_fresh_admission_is_usable_within_the_seven_day_window() -> None:
    verdict = _readiness(
        _admission(datetime.now(timezone.utc) - timedelta(days=1))
    )
    assert verdict.verdict == EXPERIMENT_LIVE_READY
    assert verdict.reasons == ()


def test_missing_admission_is_blocked() -> None:
    verdict = _readiness(None)
    assert verdict.verdict == EXPERIMENT_LIVE_BLOCKED
    assert "admission missing" in verdict.reasons
