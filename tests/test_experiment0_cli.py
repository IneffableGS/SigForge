"""Experiment 0 operator CLI tests (no live calls)."""

from __future__ import annotations

from sigforge.cli.experiment0 import (
    EXPERIMENT0_PROPOSAL_ENABLED,
    EXPERIMENT0_REAL_EXECUTION_ENABLED,
    _guard_proposal,
    _guard_real_execution,
    main,
)


def test_real_execution_gate_is_off() -> None:
    assert EXPERIMENT0_REAL_EXECUTION_ENABLED is False


def test_proposal_gate_is_on_for_phase_8_4a_21b() -> None:
    # Phase 8.4A-21B authorizes strategy -> PendingApproval only.
    assert EXPERIMENT0_PROPOSAL_ENABLED is True


def test_proposal_and_real_execution_are_distinct_gates() -> None:
    assert EXPERIMENT0_PROPOSAL_ENABLED is not EXPERIMENT0_REAL_EXECUTION_ENABLED


def test_real_gate_blocks_real_commands_without_enablement() -> None:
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


def test_real_execution_commands_fail_closed() -> None:
    for command in ("confirm", "exit"):
        assert main([command, "--consent-real"]) == 4
