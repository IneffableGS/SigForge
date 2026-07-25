"""Phase 2B-2: Trading Safety Gate — allow/deny/restart/bypass."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import MagicMock

import pytest

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.trading_context import (
    CapitalLimit,
    ExecutionBackend,
    TradingContext,
    TradingMode,
)
from sigforge.contracts.trading_state import TradingState
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.safety import SafetyState, SafetyStateMachine
from sigforge.layer5_execution.safety.gate import GateDecision, TradingSafetyGate
from sigforge.persistence.repository import Repository


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def _intent(kind: IntentType = IntentType.OPEN_LONG) -> TradeIntent:
    return TradeIntent(
        intent_id="i-gate-1",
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
        risk_profile="testnet_default",
        approval_policy="hitl",
        capital_limit=CapitalLimit(min_usdt=Decimal("100"), max_usdt=Decimal("50000")),
        allow_real_order=True,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


def _risk_ctx() -> RiskContext:
    return RiskContext(
        equity_usdt=Decimal("1000"),
        current_price=Decimal("100"),
        open_position_count=0,
        daily_pnl_pct=Decimal("0"),
    )


def _seed_truth_ok(repo: Repository) -> None:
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


def _seed_safety_normal(repo: Repository) -> SafetyStateMachine:
    return SafetyStateMachine(repo)  # persists NORMAL


# --- Gate Allow ---


def test_gate_allow_when_truth_ok_and_safety_normal(tmp_path) -> None:
    repo = Repository(tmp_path / "a.db")
    _seed_truth_ok(repo)
    _seed_safety_normal(repo)
    gate = TradingSafetyGate(repo)
    decision = gate.evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is True
    assert decision.result == "ALLOW"


# --- Gate Deny HALTED ---


def test_gate_deny_when_halted(tmp_path) -> None:
    repo = Repository(tmp_path / "h.db")
    _seed_truth_ok(repo)
    sm = _seed_safety_normal(repo)
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    gate = TradingSafetyGate(repo)
    decision = gate.evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is False
    assert decision.result == "DENY"
    assert any("NORMAL" in r or "HALTED" in r or "safety" in r.lower() for r in decision.reasons)


# --- Truth Failure ---


def test_gate_deny_when_truth_invalid(tmp_path) -> None:
    repo = Repository(tmp_path / "t.db")
    _seed_safety_normal(repo)
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": false, "opens_blocked": true, "recovery_state": "mismatch"}',
    )
    gate = TradingSafetyGate(repo)
    decision = gate.evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is False
    assert any("truth" in r.lower() or "TRUTH" in r for r in decision.reasons)


def test_gate_deny_when_truth_missing(tmp_path) -> None:
    repo = Repository(tmp_path / "tm.db")
    _seed_safety_normal(repo)
    gate = TradingSafetyGate(repo)
    decision = gate.evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is False
    assert any("truth" in r.lower() or "TRUTH" in r for r in decision.reasons)


def test_gate_deny_when_safety_state_missing(tmp_path) -> None:
    repo = Repository(tmp_path / "sm.db")
    _seed_truth_ok(repo)
    # no safety_state persisted
    gate = TradingSafetyGate(repo)
    decision = gate.evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is False
    assert any("safety" in r.lower() for r in decision.reasons)


def test_gate_deny_when_kill_active_on_context(tmp_path) -> None:
    repo = Repository(tmp_path / "k.db")
    _seed_truth_ok(repo)
    _seed_safety_normal(repo)
    gate = TradingSafetyGate(repo)
    decision = gate.evaluate(
        _intent(),
        trading_context=_ctx(kill_switch=True),
    )
    assert decision.allowed is False


def test_gate_close_not_blocked_by_halt(tmp_path) -> None:
    repo = Repository(tmp_path / "c.db")
    sm = _seed_safety_normal(repo)
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    gate = TradingSafetyGate(repo)
    decision = gate.evaluate(_intent(IntentType.CLOSE), trading_context=_ctx())
    assert decision.allowed is True


# --- Audit ---


def test_gate_deny_writes_audit(tmp_path) -> None:
    repo = Repository(tmp_path / "au.db")
    _seed_truth_ok(repo)
    sm = _seed_safety_normal(repo)
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    gate = TradingSafetyGate(repo)
    decision = gate.evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is False
    assert decision.audit is not None
    assert decision.audit["result"] == "DENY"
    assert decision.audit["action"] == "open"
    assert "event_id" in decision.audit
    assert "timestamp" in decision.audit
    events = gate.list_deny_audits()
    assert events
    assert events[-1]["result"] == "DENY"


# --- Restart ---


def test_gate_respects_restored_halt_after_restart(tmp_path) -> None:
    path = tmp_path / "rs.db"
    repo1 = Repository(path)
    _seed_truth_ok(repo1)
    sm = _seed_safety_normal(repo1)
    sm.transition(SafetyState.HALTED, reason="kill", source="ops")

    repo2 = Repository(path)
    gate = TradingSafetyGate(repo2)
    decision = gate.evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is False


# --- RiskGuard integration ---


def test_risk_guard_pre_denies_via_safety_gate(tmp_path) -> None:
    repo = Repository(tmp_path / "rg.db")
    _seed_truth_ok(repo)
    sm = _seed_safety_normal(repo)
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    guard = RiskGuard(RiskEngine(_limits()), repository=repo, recovery_v0=True)
    result = guard.pre(_intent(), _risk_ctx(), trading_context=_ctx())
    assert result.passed is False
    assert any("SAFETY_GATE" in r or "safety" in r.lower() for r in result.reasons)


def test_risk_guard_pre_allows_when_gate_passes(tmp_path) -> None:
    repo = Repository(tmp_path / "rga.db")
    _seed_truth_ok(repo)
    _seed_safety_normal(repo)
    guard = RiskGuard(RiskEngine(_limits()), repository=repo, recovery_v0=True)
    result = guard.pre(_intent(), _risk_ctx(), trading_context=_ctx())
    assert result.passed is True


# --- Bypass: OMS must also enforce ---


def test_oms_open_denied_when_gate_blocks_even_without_risk_guard(tmp_path) -> None:
    repo = Repository(tmp_path / "oms.db")
    _seed_truth_ok(repo)
    sm = _seed_safety_normal(repo)
    sm.transition(SafetyState.HALTED, reason="kill", source="test")
    oms = OrderManagementSystem(
        MagicMock(),
        RiskEngine(_limits()),
        repository=repo,
    )
    result = oms.execute_intent(
        _intent(),
        _risk_ctx(),
        trading_context=_ctx(),
    )
    assert result.success is False
    assert "SAFETY_GATE" in result.message or "safety" in result.message.lower()
