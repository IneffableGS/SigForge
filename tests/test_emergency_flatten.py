"""Phase 2B-4: Emergency Flatten — venue-truth, reduce-only, single-flight."""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.safety import SafetyState, SafetyStateMachine
from sigforge.layer5_execution.safety.flatten import (
    CONFIRM_FLATTEN,
    EmergencyFlatten,
    FlattenConfirmError,
    FlattenInFlightError,
)
from sigforge.layer5_execution.safety.kill import CONFIRM_KILL, KillSwitch
from sigforge.persistence.repository import Repository


def _repo(tmp_path) -> Repository:
    return Repository(tmp_path / "flat.db")


def _seed(repo: Repository) -> None:
    SafetyStateMachine(repo)
    KillSwitch(repo).trigger(
        reason="pre_flatten",
        source="cli",
        operator="ops",
        confirm=CONFIRM_KILL,
    )


# --- Normal Flatten ---


def test_normal_flatten_reduce_only(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("0.5"))
    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",))
    result = eng.request(
        reason="ops_flatten",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is True
    assert result.result == "ok"
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    assert any(o.get("reduceOnly") is True for o in result.flatten_orders)
    assert SafetyStateMachine(repo).state == SafetyState.HALTED


# --- No Position ---


def test_no_position_ends_ok(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed(repo)
    ex = FakeExchange()
    ex.set_position_size("BTC/USDT", Decimal("0"))
    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",))
    result = eng.request(
        reason="flat_check",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is True
    assert result.flatten_orders == []
    assert SafetyStateMachine(repo).state == SafetyState.HALTED


# --- Cancel Failure ---


def test_cancel_failure_halts(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("1"))
    ex.create_stop_loss("BTC/USDT", "sell", Decimal("1"), Decimal("90"))
    # Protections are conditional/algo orders; inject failure in that path.
    ex.fail_conditional_cancel = True
    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",))
    result = eng.request(
        reason="cancel_fail",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is False
    assert SafetyStateMachine(repo).state == SafetyState.HALTED
    assert ex.fetch_position_size("BTC/USDT") == Decimal("1")  # not flattened


# --- Truth Failure ---


def test_truth_failure_forbids_flatten(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed(repo)
    ex = FakeExchange()
    ex.fail_fetch_position = True
    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",))
    result = eng.request(
        reason="truth_fail",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is False
    assert "venue" in (result.error or "").lower() or "position" in (result.error or "").lower()
    assert SafetyStateMachine(repo).state == SafetyState.HALTED


# --- Duplicate / single-flight ---


def test_duplicate_flatten_rejected(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("1"))
    # Simulate in-flight campaign without completing
    sm = SafetyStateMachine(repo)
    sm.transition(SafetyState.REDUCING, reason="inflight", source="test")
    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",))
    with pytest.raises(FlattenInFlightError):
        eng.request(
            reason="dup",
            source="cli",
            operator="ops",
            confirm=CONFIRM_FLATTEN,
        )


def test_manual_flatten_requires_confirm(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed(repo)
    eng = EmergencyFlatten(repo, FakeExchange(), symbols=("BTC/USDT",))
    with pytest.raises(FlattenConfirmError):
        eng.request(reason="x", source="cli", operator="ops", confirm="WRONG")


# --- Restart Recovery ---


def test_restart_during_reducing_stays_safe(tmp_path) -> None:
    path = tmp_path / "flat.db"
    repo1 = Repository(path)
    SafetyStateMachine(repo1)
    KillSwitch(repo1).trigger(
        reason="k", source="cli", operator="ops", confirm=CONFIRM_KILL
    )
    sm = SafetyStateMachine(repo1)
    sm.transition(SafetyState.REDUCING, reason="mid_flatten", source="test")

    sm2 = SafetyStateMachine(Repository(path))
    assert sm2.state == SafetyState.HALTED
    assert sm2.opens_allowed is False


# --- Audit ---


def test_flatten_audit_fields(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed(repo)
    ex = FakeExchange(prices={"ETH/USDT": Decimal("50")})
    ex.set_position_size("ETH/USDT", Decimal("2"))
    eng = EmergencyFlatten(repo, ex, symbols=("ETH/USDT",))
    result = eng.request(
        reason="audit_me",
        source="cli",
        operator="bob",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.campaign_id
    assert result.event["campaign_id"] == result.campaign_id
    assert result.event["trigger"] == "ops_manual" or result.event["reason"] == "audit_me"
    assert "position_before" in result.event
    assert "orders_cancelled" in result.event
    assert "flatten_orders" in result.event
    assert result.event["result"] in {"ok", "failed"}
    audits = eng.list_flatten_audits()
    assert audits[-1]["campaign_id"] == result.campaign_id


# --- Short position ---


def test_flatten_short_position(tmp_path) -> None:
    repo = _repo(tmp_path)
    _seed(repo)
    ex = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    ex.set_position_size("BTC/USDT", Decimal("-0.3"))
    eng = EmergencyFlatten(repo, ex, symbols=("BTC/USDT",))
    result = eng.request(
        reason="short",
        source="cli",
        operator="ops",
        confirm=CONFIRM_FLATTEN,
    )
    assert result.ok is True
    assert ex.fetch_position_size("BTC/USDT") == Decimal("0")
    assert result.flatten_orders[0]["side"] == "buy"
    assert result.flatten_orders[0]["reduceOnly"] is True
