from __future__ import annotations

from sigforge.application.candidate_lifecycle import (
    candidate_mainline_blocks_execution,
    normal_live_requires_candidate_selection,
)


def test_live_candidate_block_prevents_execution():
    assert (
        candidate_mainline_blocks_execution(
            mode="live",
            force_open=False,
            has_candidate_selection=True,
            authorization_verdict="NOT_READY",
        )
        is True
    )


def test_demo_soak_operational_mode_is_not_blocked_by_candidate():
    assert (
        candidate_mainline_blocks_execution(
            mode="testnet",
            force_open=True,
            has_candidate_selection=True,
            authorization_verdict="NOT_READY",
        )
        is False
    )


def test_live_without_candidate_selection_preserves_legacy_path():
    assert (
        normal_live_requires_candidate_selection(
            mode="live",
            force_open=False,
            has_candidate_selection=False,
        )
        is True
    )


def test_legacy_symbol_path_is_blocked_without_candidate_selection_in_live():
    assert (
        candidate_mainline_blocks_execution(
            mode="live",
            force_open=False,
            has_candidate_selection=False,
            authorization_verdict="NOT_READY",
        )
        is True
    )


def test_normal_path_is_blocked_without_candidate_in_all_modes():
    assert (
        candidate_mainline_blocks_execution(
            mode="testnet",
            force_open=False,
            has_candidate_selection=True,
            authorization_verdict="NOT_READY",
        )
        is True
    )


def test_force_open_is_exempt_in_all_modes():
    assert (
        candidate_mainline_blocks_execution(
            mode="testnet",
            force_open=True,
            has_candidate_selection=True,
            authorization_verdict="NOT_READY",
        )
        is False
    )
