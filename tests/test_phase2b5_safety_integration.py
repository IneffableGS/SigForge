"""Phase 2B-5 — Safety Control Plane integration hardening (lab).

Proves end-to-end Kill → Gate → Flatten → HALTED behaviour under
failure injection. No new Safety features — validation only.
"""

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
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.safety import SafetyState, SafetyStateMachine
from sigforge.layer5_execution.safety.flatten import (
    CONFIRM_FLATTEN,
    EmergencyFlatten,
    FlattenInFlightError,
)
from sigforge.layer5_execution.safety.gate import TradingSafetyGate
from sigforge.layer5_execution.safety.kill import CONFIRM_KILL, CONFIRM_RESUME, KillSwitch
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
        intent_id="i-p2b5",
        symbol="BTC/USDT",
        intent_type=kind,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="p2b5",
        leverage=1,
    )


def _ctx(**overrides) -> TradingContext:
    base = dict(
        mode=TradingMode.TESTNET,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="testnet",
        approval_policy="hitl",
        capital_limit=CapitalLimit(max_usdt=Decimal("500")),
        allow_real_order=True,
        kill_switch=False,
        trading_state=TradingState.NORMAL,
    )
    base.update(overrides)
    return TradingContext(**base)


def _risk_ctx():
    from sigforge.contracts.execution import RiskContext

    return RiskContext(
        equity_usdt=Decimal("1000"),
        current_price=Decimal("100"),
        open_position_count=0,
        daily_pnl_pct=Decimal("0"),
    )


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
                "symbols_synced": ("BTC/USDT",),
                "error": None,
            },
        )()
    )


def _fresh(tmp_path) -> tuple[Repository, FakeExchange]:
    repo = Repository(tmp_path / "p2b5.db")
    SafetyStateMachine(repo)
    _seed_truth(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    return repo, ex


# --- 1. Kill Flow ---


def test_p2b5_kill_flow_open_denied(tmp_path) -> None:
    repo, _ex = _fresh(tmp_path)
    assert SafetyStateMachine(repo).state == SafetyState.NORMAL

    KillSwitch(repo).trigger(
        reason="drill_kill", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    assert SafetyStateMachine(repo).state == SafetyState.HALTED

    gate = TradingSafetyGate(repo).evaluate(_intent(), trading_context=_ctx())
    assert gate.allowed is False

    guard = RiskGuard(RiskEngine(_limits()), repository=repo, recovery_v0=True)
    pre = guard.pre(_intent(), _risk_ctx(), trading_context=_ctx())
    assert pre.passed is False


# --- 2. Flatten Flow ---


def test_p2b5_flatten_flow_closes_venue_and_stays_halted(tmp_path) -> None:
    repo, ex = _fresh(tmp_path)
    KillSwitch(repo).trigger(
        reason="pre", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    ex.set_position_size("BTC/USDT", Decimal("0.4"))

    result = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",)).request(
        reason="drill_flat",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is True
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    assert SafetyStateMachine(repo).state == SafetyState.HALTED
    assert TradingSafetyGate(repo).evaluate(
        _intent(), trading_context=_ctx()
    ).allowed is False


# --- Full abnormal chain ---


def test_p2b5_full_chain_normal_kill_flatten_halted(tmp_path) -> None:
    repo, ex = _fresh(tmp_path)
    # "Open" represented as venue truth exposure (no invent fills)
    ex.set_position_size("BTC/USDT", Decimal("1.0"))

    assert TradingSafetyGate(repo).evaluate(
        _intent(), trading_context=_ctx()
    ).allowed is True

    KillSwitch(repo).trigger(
        reason="incident", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    assert SafetyStateMachine(repo).state == SafetyState.HALTED
    assert TradingSafetyGate(repo).evaluate(
        _intent(), trading_context=_ctx()
    ).allowed is False
    # CLOSE still allowed by Gate
    assert TradingSafetyGate(repo).evaluate(
        _intent(IntentType.CLOSE), trading_context=_ctx()
    ).allowed is True

    flat = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",)).request(
        reason="incident_flat",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert flat.ok is True
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    assert SafetyStateMachine(repo).state == SafetyState.HALTED


# --- 3. Restart Recovery ---


def test_p2b5_restart_preserves_halted(tmp_path) -> None:
    path = tmp_path / "p2b5.db"
    repo1 = Repository(path)
    SafetyStateMachine(repo1)
    _seed_truth(repo1)
    KillSwitch(repo1).trigger(
        reason="r", source="cli", operator="ops", confirm=CONFIRM_KILL
    )

    sm2 = SafetyStateMachine(Repository(path))
    assert sm2.state == SafetyState.HALTED
    assert sm2.opens_allowed is False


def test_p2b5_restart_reducing_does_not_auto_normal(tmp_path) -> None:
    path = tmp_path / "p2b5.db"
    repo1 = Repository(path)
    SafetyStateMachine(repo1)
    KillSwitch(repo1).trigger(
        reason="r", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    SafetyStateMachine(repo1).transition(
        SafetyState.REDUCING, reason="mid", source="test"
    )

    sm2 = SafetyStateMachine(Repository(path))
    assert sm2.state == SafetyState.HALTED
    assert sm2.state != SafetyState.NORMAL
    assert sm2.opens_allowed is False


# --- 4. Failure Injection ---


def test_p2b5_venue_api_down_halt_no_flatten(tmp_path) -> None:
    repo, ex = _fresh(tmp_path)
    KillSwitch(repo).trigger(
        reason="pre", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    ex.fail_fetch_position = True
    result = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",)).request(
        reason="api_down",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is False
    assert SafetyStateMachine(repo).state == SafetyState.HALTED


def test_p2b5_flatten_order_fail_remains_halted(tmp_path) -> None:
    repo, ex = _fresh(tmp_path)
    KillSwitch(repo).trigger(
        reason="pre", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    ex.set_position_size("BTC/USDT", Decimal("1"))

    original = ex.create_entry_order

    def _boom(*args, **kwargs):
        if kwargs.get("reduce_only"):
            raise RuntimeError("order submit failed")
        return original(*args, **kwargs)

    ex.create_entry_order = _boom  # type: ignore[method-assign]
    result = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",)).request(
        reason="submit_fail",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is False
    assert SafetyStateMachine(repo).state == SafetyState.HALTED


def test_p2b5_reconcile_mismatch_remains_halted(tmp_path) -> None:
    repo, ex = _fresh(tmp_path)
    KillSwitch(repo).trigger(
        reason="pre", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    ex.set_position_size("BTC/USDT", Decimal("1"))

    def _submit_but_leave_pos(*args, **kwargs):
        return {
            "id": "ord-fake",
            "symbol": args[0],
            "side": args[1],
            "amount": float(args[3]),
            "status": "closed",
            "reduceOnly": True,
        }

    ex.create_entry_order = _submit_but_leave_pos  # type: ignore[method-assign]
    result = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",)).request(
        reason="recon_mismatch",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is False
    assert "reconcil" in (result.error or "").lower() or "remaining" in (
        result.error or ""
    ).lower()
    assert SafetyStateMachine(repo).state == SafetyState.HALTED
    assert ex.fetch_position_size("BTC/USDT") == Decimal("1")


def test_p2b5_duplicate_flatten_single_flight(tmp_path) -> None:
    repo, ex = _fresh(tmp_path)
    KillSwitch(repo).trigger(
        reason="pre", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    SafetyStateMachine(repo).transition(
        SafetyState.REDUCING, reason="campaign", source="test"
    )
    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",))
    with pytest.raises(FlattenInFlightError):
        eng.request(
            reason="dup1", source="cli", operator="ops", confirm=CONFIRM_FLATTEN
        )
    with pytest.raises(FlattenInFlightError):
        eng.request(
            reason="dup2", source="cli", operator="ops", confirm=CONFIRM_FLATTEN
        )


def test_p2b5_truth_unavailable_gate_denies_open(tmp_path) -> None:
    repo, _ex = _fresh(tmp_path)
    # Wipe truth → Gate fail-closed
    repo.set_state("execution_truth_state", "")
    decision = TradingSafetyGate(repo).evaluate(_intent(), trading_context=_ctx())
    assert decision.allowed is False


def test_p2b5_no_silent_resume(tmp_path) -> None:
    repo, _ex = _fresh(tmp_path)
    KillSwitch(repo).trigger(
        reason="k", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    # Resume without confirm must fail
    with pytest.raises(Exception):
        KillSwitch(repo).resume(confirm="", operator="ops")
    assert SafetyStateMachine(repo).state == SafetyState.HALTED

    # Wrong confirm
    with pytest.raises(Exception):
        KillSwitch(repo).resume(confirm="NOPE", operator="ops")
    assert SafetyStateMachine(repo).state == SafetyState.HALTED


def test_p2b5_resume_requires_truth(tmp_path) -> None:
    repo, _ex = _fresh(tmp_path)
    KillSwitch(repo).trigger(
        reason="k", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    repo.set_state(
        "execution_truth_state",
        '{"truth_verified": false, "opens_blocked": true, "recovery_state": "failed"}',
    )
    result = KillSwitch(repo).resume(
        confirm=CONFIRM_RESUME, operator="ops", reason="try"
    )
    assert result.ok is False
    assert SafetyStateMachine(repo).state == SafetyState.HALTED
