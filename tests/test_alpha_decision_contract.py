"""Phase AL-3.1: AlphaDecision contract + lifecycle state machine tests."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from sigforge.contracts.alpha_decision import (
    AlphaDecision,
    AlphaDecisionStatus,
    can_transition,
    transition,
)


def _decision() -> AlphaDecision:
    return AlphaDecision(
        decision_id="d1",
        strategy_id="momentum",
        symbol="BTC/USDT",
        confidence=0.6,
    )


def test_default_status_is_draft() -> None:
    assert _decision().status == AlphaDecisionStatus.DRAFT


def test_contract_requires_core_fields() -> None:
    with pytest.raises(Exception):
        AlphaDecision(decision_id="x", strategy_id="s")  # missing symbol


def test_confidence_bounds() -> None:
    with pytest.raises(Exception):
        AlphaDecision(
            decision_id="d",
            strategy_id="s",
            symbol="BTC/USDT",
            confidence=1.5,
        )


def test_valid_transitions() -> None:
    assert can_transition(AlphaDecisionStatus.DRAFT, AlphaDecisionStatus.VALIDATED)
    assert can_transition(
        AlphaDecisionStatus.VALIDATED, AlphaDecisionStatus.APPROVED
    )
    assert can_transition(
        AlphaDecisionStatus.VALIDATED, AlphaDecisionStatus.REJECTED
    )
    assert can_transition(
        AlphaDecisionStatus.VALIDATED, AlphaDecisionStatus.EXPIRED
    )


def test_terminal_states_are_final() -> None:
    for terminal in (
        AlphaDecisionStatus.APPROVED,
        AlphaDecisionStatus.REJECTED,
        AlphaDecisionStatus.EXPIRED,
    ):
        assert not can_transition(terminal, AlphaDecisionStatus.DRAFT)
        assert not can_transition(terminal, AlphaDecisionStatus.VALIDATED)


def test_transition_returns_target() -> None:
    assert (
        transition(AlphaDecisionStatus.DRAFT, AlphaDecisionStatus.VALIDATED)
        == AlphaDecisionStatus.VALIDATED
    )


def test_invalid_transition_raises() -> None:
    with pytest.raises(ValueError):
        transition(AlphaDecisionStatus.APPROVED, AlphaDecisionStatus.VALIDATED)


def test_with_status_copy_applies_transition() -> None:
    decision = _decision()
    validated = decision.with_status(AlphaDecisionStatus.VALIDATED)
    assert validated.status == AlphaDecisionStatus.VALIDATED
    assert decision.status == AlphaDecisionStatus.DRAFT  # original unchanged


def test_timestamp_serializes() -> None:
    decision = _decision()
    payload = decision.model_dump(mode="json")
    assert payload["status"] == "draft"
    assert payload["approval_required"] is True
    assert payload["timestamp"]
