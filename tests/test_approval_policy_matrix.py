"""WP-04: Mode × IntentType HITL matrix (approval_expired_v0)."""

from __future__ import annotations

import pytest

from sigforge.contracts.intent import IntentType
from sigforge.core.config.settings import ExecutionSettings
from sigforge.layer5_execution.approval_policy import requires_approval, should_auto_confirm
from sigforge.layer5_execution.risk import routing as routing_mod


@pytest.mark.parametrize(
    ("mode", "intent_type"),
    [
        ("testnet", IntentType.OPEN_LONG),
        ("testnet", IntentType.OPEN_SHORT),
        ("testnet", IntentType.ADD),
        ("testnet", IntentType.REVERSE),
        ("live", IntentType.OPEN_LONG),
        ("live", IntentType.OPEN_SHORT),
        ("live", IntentType.ADD),
        ("live", IntentType.REVERSE),
    ],
)
def test_flag_on_testnet_live_open_types_must_hitl(
    mode: str, intent_type: IntentType
) -> None:
    assert (
        requires_approval(
            intent_type,
            mode=mode,
            approval_expired_v0=True,
        )
        is True
    )


@pytest.mark.parametrize("mode", ["paper", "testnet", "live"])
@pytest.mark.parametrize(
    "intent_type",
    [IntentType.CLOSE, IntentType.FORCE_REDUCE],
)
def test_flag_on_close_reduce_may_auto_when_configured(
    mode: str, intent_type: IntentType
) -> None:
    assert (
        requires_approval(
            intent_type,
            mode=mode,
            approval_expired_v0=True,
            auto_close_reduce=True,
        )
        is False
    )
    assert (
        requires_approval(
            intent_type,
            mode=mode,
            approval_expired_v0=True,
            auto_close_reduce=False,
        )
        is True
    )


def test_flag_on_paper_open_still_requires_approval_for_auto_confirm_modes() -> None:
    """Paper may auto via auto_confirm_modes; routing still creates PendingApproval."""
    assert (
        requires_approval(
            IntentType.OPEN_LONG,
            mode="paper",
            approval_expired_v0=True,
        )
        is True
    )


@pytest.mark.parametrize(
    "intent_type",
    [
        IntentType.OPEN_LONG,
        IntentType.OPEN_SHORT,
        IntentType.ADD,
        IntentType.REVERSE,
        IntentType.CLOSE,
        IntentType.FORCE_REDUCE,
    ],
)
def test_flag_off_preserves_legacy_requires_approval(intent_type: IntentType) -> None:
    legacy = routing_mod._REQUIRES_APPROVAL  # noqa: SLF001 — freeze contract
    expected = intent_type in legacy
    assert requires_approval(intent_type, approval_expired_v0=False) is expected
    # Positional-only legacy call site must keep working.
    assert routing_mod.requires_approval(intent_type) is expected


def test_approval_expired_flag_defaults_off() -> None:
    assert ExecutionSettings().approval_expired_v0 is False


@pytest.mark.parametrize(
    ("mode", "intent_type"),
    [
        ("testnet", IntentType.OPEN_LONG),
        ("testnet", IntentType.ADD),
        ("live", IntentType.OPEN_SHORT),
        ("live", IntentType.REVERSE),
    ],
)
def test_should_auto_confirm_blocks_must_hitl_when_flag_on(
    mode: str, intent_type: IntentType
) -> None:
    assert (
        should_auto_confirm(
            intent_type,
            mode=mode,
            auto_confirm_modes=[mode, "paper"],
            approval_expired_v0=True,
        )
        is False
    )


def test_should_auto_confirm_allows_paper_and_flag_off_legacy() -> None:
    assert (
        should_auto_confirm(
            IntentType.OPEN_LONG,
            mode="paper",
            auto_confirm_modes=["paper"],
            approval_expired_v0=True,
        )
        is True
    )
    assert (
        should_auto_confirm(
            IntentType.OPEN_LONG,
            mode="testnet",
            auto_confirm_modes=["testnet"],
            approval_expired_v0=False,
        )
        is True
    )
