"""Experiment 0 operator CLI tests (no live calls)."""

from __future__ import annotations

from sigforge.cli.experiment0 import (
    EXPERIMENT0_REAL_EXECUTION_ENABLED,
    _guard_real_execution,
    main,
)


def test_real_execution_gate_is_off() -> None:
    assert EXPERIMENT0_REAL_EXECUTION_ENABLED is False


def test_gate_blocks_real_commands_without_enablement() -> None:
    class Args:
        consent_real = True

    assert _guard_real_execution(Args()) == 4


def test_preflight_requires_consent_marker() -> None:
    assert main(["preflight"]) == 4


def test_gated_commands_fail_closed() -> None:
    for command in ("propose", "confirm", "exit"):
        assert main([command, "--consent-real"]) == 4
