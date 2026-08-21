from __future__ import annotations

from sigforge.application.candidate_lifecycle import candidate_mainline_blocks_execution


def test_not_ready_blocks_in_every_mode() -> None:
    # The gate is unconditional: mode and force_open no longer exist as inputs.
    for verdict in ("NOT_READY", "UNKNOWN", "BLOCKED", "EXPIRED"):
        assert candidate_mainline_blocks_execution(authorization_verdict=verdict) is True


def test_ready_allows_execution() -> None:
    assert candidate_mainline_blocks_execution(authorization_verdict="READY") is False


def test_no_certified_candidate_always_blocks() -> None:
    # Authorization cannot be READY without a certified candidate; any non-READY
    # verdict is a hard block.
    assert candidate_mainline_blocks_execution(authorization_verdict="NOT_READY") is True
