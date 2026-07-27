"""Phase 2B-1: Safety State Machine — transitions, persist, fail-closed, audit."""

from __future__ import annotations

import pytest

from sigforge.contracts.trading_context import (
    CapitalLimit,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.layer5_execution.safety import (
    IllegalTransitionError,
    SafetyState,
    SafetyStateMachine,
)
from sigforge.persistence.repository import Repository
from decimal import Decimal


def _repo(tmp_path) -> Repository:
    return Repository(tmp_path / "safety.db")


def _ctx(**overrides) -> TradingContext:
    base = dict(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        risk_profile="testnet",
        approval_policy="hitl",
        capital_limit=CapitalLimit(max_usdt=Decimal("200")),
        allow_real_order=True,
    )
    base.update(overrides)
    return TradingContext(**base)


# --- transitions ---


def test_default_state_is_normal(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    assert sm.state == SafetyState.NORMAL


def test_legal_normal_to_halted(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    ev = sm.transition(
        SafetyState.HALTED, reason="ops_kill", source="test"
    )
    assert sm.state == SafetyState.HALTED
    assert ev.old_state == SafetyState.NORMAL
    assert ev.new_state == SafetyState.HALTED
    assert ev.result == "ok"


def test_legal_halted_to_reducing(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    sm.transition(SafetyState.REDUCING, reason="flatten_start", source="test")
    assert sm.state == SafetyState.REDUCING


def test_legal_reducing_to_halted(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    sm.transition(SafetyState.REDUCING, reason="flatten", source="test")
    sm.transition(SafetyState.HALTED, reason="flatten_done", source="test")
    assert sm.state == SafetyState.HALTED


def test_legal_recovery_to_normal(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    sm.transition(SafetyState.RECOVERY, reason="resume_verify", source="test")
    sm.transition(SafetyState.NORMAL, reason="truth_ok", source="resume")
    assert sm.state == SafetyState.NORMAL


def test_illegal_reducing_to_normal_rejected(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    sm.transition(SafetyState.REDUCING, reason="flatten", source="test")
    with pytest.raises(IllegalTransitionError):
        sm.transition(SafetyState.NORMAL, reason="bypass", source="test")
    assert sm.state == SafetyState.REDUCING


def test_illegal_emergency_to_normal_rejected(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.EMERGENCY, reason="unrecoverable", source="test")
    with pytest.raises(IllegalTransitionError):
        sm.transition(SafetyState.NORMAL, reason="bypass", source="test")
    assert sm.state == SafetyState.EMERGENCY


def test_illegal_normal_to_normal_noop_or_reject(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    with pytest.raises(IllegalTransitionError):
        sm.transition(SafetyState.NORMAL, reason="noop", source="test")


# --- persistence / restart ---


def test_state_persists_across_restart(tmp_path) -> None:
    path = tmp_path / "safety.db"
    sm1 = SafetyStateMachine(Repository(path))
    sm1.transition(SafetyState.HALTED, reason="kill", source="ops")

    sm2 = SafetyStateMachine(Repository(path))
    assert sm2.state == SafetyState.HALTED


def test_reducing_on_restart_fail_closed_to_halted(tmp_path) -> None:
    path = tmp_path / "safety.db"
    sm1 = SafetyStateMachine(Repository(path))
    sm1.transition(SafetyState.HALTED, reason="kill", source="ops")
    sm1.transition(SafetyState.REDUCING, reason="flatten", source="ops")

    sm2 = SafetyStateMachine(Repository(path))
    assert sm2.state == SafetyState.HALTED
    assert sm2.snapshot.fail_closed_on_load is True


# --- fail closed / opens policy ---


def test_halted_blocks_opens(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    assert sm.opens_allowed is False


def test_reducing_blocks_opens(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    sm.transition(SafetyState.REDUCING, reason="flatten", source="test")
    assert sm.opens_allowed is False


def test_recovery_blocks_opens(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    sm.transition(SafetyState.RECOVERY, reason="verify", source="test")
    assert sm.opens_allowed is False


def test_emergency_blocks_opens(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.EMERGENCY, reason="ops", source="test")
    assert sm.opens_allowed is False


def test_normal_allows_opens_flag(tmp_path) -> None:
    """Safety layer alone allows opens in NORMAL; Truth Gate still applies later."""
    sm = SafetyStateMachine(_repo(tmp_path))
    assert sm.opens_allowed is True


def test_apply_to_context_maps_halted(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    ctx = _ctx()
    sm.apply_to_context(ctx)
    assert ctx.kill_switch is True
    assert ctx.trading_state == TradingState.HALTED


def test_apply_to_context_maps_reducing(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    sm.transition(SafetyState.REDUCING, reason="flatten", source="test")
    ctx = _ctx()
    sm.apply_to_context(ctx)
    assert ctx.trading_state == TradingState.REDUCING
    assert ctx.kill_switch is True  # opens still blocked


# --- audit ---


def test_transition_emits_audit_event(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    ev = sm.transition(SafetyState.HALTED, reason="ops_kill", source="cli")
    assert ev.event_id
    assert ev.timestamp
    assert ev.old_state == SafetyState.NORMAL
    assert ev.new_state == SafetyState.HALTED
    assert ev.reason == "ops_kill"
    assert ev.source == "cli"
    assert ev.result == "ok"


def test_audit_log_persists_across_restart(tmp_path) -> None:
    path = tmp_path / "safety.db"
    sm1 = SafetyStateMachine(Repository(path))
    sm1.transition(SafetyState.HALTED, reason="kill", source="ops")
    sm1.transition(SafetyState.EMERGENCY, reason="escalate", source="ops")

    sm2 = SafetyStateMachine(Repository(path))
    events = sm2.list_audit_events()
    assert len(events) >= 2
    assert events[-1].new_state == SafetyState.EMERGENCY
    assert all(e.result == "ok" for e in events)


def test_illegal_transition_audit_rejected(tmp_path) -> None:
    sm = SafetyStateMachine(_repo(tmp_path))
    sm.transition(SafetyState.EMERGENCY, reason="x", source="test")
    with pytest.raises(IllegalTransitionError):
        sm.transition(SafetyState.NORMAL, reason="bypass", source="evil")
    rejected = [e for e in sm.list_audit_events() if e.result == "rejected"]
    assert rejected
    assert rejected[-1].reason == "bypass"
    assert rejected[-1].result == "rejected"


def test_activate_emergency_persists_when_repository_given(tmp_path) -> None:
    from sigforge.application.emergency_gate import activate_emergency

    path = tmp_path / "e.db"
    repo = Repository(path)
    ctx = _ctx()
    activate_emergency(ctx, reason="persist_me", repository=repo)
    assert ctx.kill_switch is True

    sm = SafetyStateMachine(Repository(path))
    assert sm.state == SafetyState.HALTED
