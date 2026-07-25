"""Phase 2B-3: Kill Switch — manual kill, persist, audit, resume protection."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.layer5_execution.safety import SafetyState, SafetyStateMachine
from sigforge.layer5_execution.safety.gate import TradingSafetyGate
from sigforge.layer5_execution.safety.kill import (
    CONFIRM_KILL,
    CONFIRM_RESUME,
    KillConfirmError,
    KillSwitch,
)
from sigforge.persistence.repository import Repository


def _repo(tmp_path) -> Repository:
    return Repository(tmp_path / "kill.db")


def _intent(kind: IntentType = IntentType.OPEN_LONG) -> TradeIntent:
    return TradeIntent(
        intent_id="i-kill-1",
        symbol="BTC/USDT",
        intent_type=kind,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
        leverage=1,
    )


def _ctx(**overrides) -> TradingContext:
    base = dict(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="testnet",
        approval_policy="hitl",
        capital_limit=CapitalLimit(max_usdt=Decimal("200")),
        allow_real_order=True,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


def _seed_truth(repo: Repository) -> None:
    repo.save_execution_truth_state(
        type(
            "R",
            (),
            {
                "truth_verified": True,
                "opens_blocked": False,
                "recovery_state": "synced",
                "reconciliation": type("C", (), {"passed": True, "sev1_count": 0})(),
                "recover_count": 0,
                "symbols_synced": (),
                "error": None,
            },
        )()
    )


# --- Manual Kill ---


def test_manual_kill_transitions_to_halted(tmp_path) -> None:
    repo = _repo(tmp_path)
    SafetyStateMachine(repo)
    ks = KillSwitch(repo)
    result = ks.trigger(
        reason="ops_manual",
        source="cli",
        operator="ops",
        confirm=CONFIRM_KILL,
    )
    assert result.ok is True
    assert result.new_state == SafetyState.HALTED.value
    assert ks.state == SafetyState.HALTED
    assert ks.is_active is True


def test_manual_kill_denies_open_via_gate(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth(repo)
    SafetyStateMachine(repo)
    KillSwitch(repo).trigger(
        reason="stop",
        source="cli",
        operator="ops",
        confirm=CONFIRM_KILL,
    )
    decision = TradingSafetyGate(repo).evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is False


def test_manual_kill_requires_confirm(tmp_path) -> None:
    repo = _repo(tmp_path)
    SafetyStateMachine(repo)
    ks = KillSwitch(repo)
    with pytest.raises(KillConfirmError):
        ks.trigger(reason="x", source="cli", operator="ops", confirm="WRONG")
    assert ks.state == SafetyState.NORMAL


# --- Persistence ---


def test_kill_persists_across_restart(tmp_path) -> None:
    path = tmp_path / "kill.db"
    repo1 = Repository(path)
    SafetyStateMachine(repo1)
    KillSwitch(repo1).trigger(
        reason="persist",
        source="cli",
        operator="ops",
        confirm=CONFIRM_KILL,
    )
    ks2 = KillSwitch(Repository(path))
    assert ks2.state == SafetyState.HALTED
    assert ks2.is_active is True


# --- Resume protection ---


def test_no_auto_resume_on_restart(tmp_path) -> None:
    path = tmp_path / "kill.db"
    repo1 = Repository(path)
    SafetyStateMachine(repo1)
    KillSwitch(repo1).trigger(
        reason="halt",
        source="cli",
        operator="ops",
        confirm=CONFIRM_KILL,
    )
    # New process load — still HALTED, never NORMAL
    sm = SafetyStateMachine(Repository(path))
    assert sm.state == SafetyState.HALTED
    assert sm.opens_allowed is False


def test_resume_without_confirm_rejected(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth(repo)
    SafetyStateMachine(repo)
    ks = KillSwitch(repo)
    ks.trigger(reason="halt", source="cli", operator="ops", confirm=CONFIRM_KILL)
    with pytest.raises(KillConfirmError):
        ks.resume(confirm="NOPE", operator="ops")
    assert ks.state == SafetyState.HALTED


def test_resume_with_confirm_and_truth_returns_normal(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth(repo)
    SafetyStateMachine(repo)
    ks = KillSwitch(repo)
    ks.trigger(reason="halt", source="cli", operator="ops", confirm=CONFIRM_KILL)
    result = ks.resume(confirm=CONFIRM_RESUME, operator="ops", reason="all_clear")
    assert result.ok is True
    assert ks.state == SafetyState.NORMAL
    assert ks.is_active is False


def test_resume_blocked_when_truth_not_verified(tmp_path) -> None:
    repo = _repo(tmp_path)
    SafetyStateMachine(repo)
    ks = KillSwitch(repo)
    ks.trigger(reason="halt", source="cli", operator="ops", confirm=CONFIRM_KILL)
    result = ks.resume(confirm=CONFIRM_RESUME, operator="ops")
    assert result.ok is False
    assert ks.state == SafetyState.HALTED


# --- Audit ---


def test_kill_audit_event_complete(tmp_path) -> None:
    repo = _repo(tmp_path)
    SafetyStateMachine(repo)
    result = KillSwitch(repo).trigger(
        reason="manual_stop",
        source="cli",
        operator="alice",
        confirm=CONFIRM_KILL,
    )
    ev = result.event
    assert ev["event_id"]
    assert ev["timestamp"]
    assert ev["action"] == "kill"
    assert ev["reason"] == "manual_stop"
    assert ev["source"] == "cli"
    assert ev["previous_state"] == SafetyState.NORMAL.value
    assert ev["new_state"] == SafetyState.HALTED.value
    assert ev["operator"] == "alice"
    assert ev["result"] == "ok"
    audits = KillSwitch(repo).list_kill_audits()
    assert audits[-1]["action"] == "kill"


# --- Close allowed ---


def test_close_allowed_while_halted(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed_truth(repo)
    SafetyStateMachine(repo)
    KillSwitch(repo).trigger(
        reason="halt",
        source="cli",
        operator="ops",
        confirm=CONFIRM_KILL,
    )
    decision = TradingSafetyGate(repo).evaluate(
        _intent(IntentType.CLOSE), trading_context=_ctx()
    )
    assert decision.allowed is True


# --- Auto trigger interface (reserved; no risk wiring) ---


def test_trigger_api_without_confirm_for_internal_source(tmp_path) -> None:
    """Automatic trigger interface: source may call trigger without confirm token."""
    repo = _repo(tmp_path)
    SafetyStateMachine(repo)
    ks = KillSwitch(repo)
    result = ks.trigger(reason="reserved_hook", source="auto:interface")
    assert result.ok is True
    assert ks.state == SafetyState.HALTED
