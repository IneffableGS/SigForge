"""G2: PositionManager is the single lifecycle/exit authority."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.position_lifecycle import (
    ExitReason,
    PositionManager,
    PositionState,
)
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.05"),
            risk_budget_pct=Decimal("0.01"),
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="lifecycle test",
    )


class _FakeOrder:
    success = True
    order_id = "ord-1"
    amount = Decimal("5")
    fill_price = Decimal("100")
    message = "ok"


class _FakeOms:
    def __init__(self) -> None:
        self.closes: list[dict] = []

    def execute_reduce_only_close(self, **kwargs):
        self.closes.append(kwargs)
        return _FakeOrder()


def _open_position(manager: PositionManager, pid: str = "p1") -> None:
    ok, _ = manager.begin_entry(pid, "BTC/USDT", "long", entry_reason="test")
    assert ok
    ok, _ = manager.register_open(pid, protection_registered=True, fill_ref="f1", quantity=Decimal("5"))
    assert ok


def test_open_requires_protection() -> None:
    m = PositionManager()
    m.begin_entry("p1", "BTC/USDT", "long")
    ok, reason = m.register_open("p1", protection_registered=False)
    assert ok is False
    assert reason == "PROTECTION_REQUIRED"
    assert m.get("p1").state == PositionState.ENTRY_PENDING


def test_exit_arbitration_priority_and_duplicate() -> None:
    m = PositionManager()
    _open_position(m)
    ok, reason, action = m.request_exit("p1", ExitReason.TAKE_PROFIT)
    assert ok and action == "close"
    ok, reason, _ = m.request_exit("p1", ExitReason.TAKE_PROFIT)
    assert ok is False and reason == "DUPLICATE_OR_LOWER_PRIORITY_EXIT"
    ok, _, action = m.request_exit("p1", ExitReason.EMERGENCY_FLATTEN)
    assert ok and action == "close"
    assert m.get("p1").exit_reason == ExitReason.EMERGENCY_FLATTEN


def test_already_closed_and_stale_rejected() -> None:
    m = PositionManager()
    _open_position(m)
    ok, _, _ = m.request_exit("p1", ExitReason.TIME_STOP)
    assert ok
    m.complete_exit("p1", fill_ref="f2")
    ok, reason, _ = m.request_exit("p1", ExitReason.TIME_STOP)
    assert ok is False and reason == "ALREADY_CLOSED"

    m2 = PositionManager()
    m2.begin_entry("p2", "BTC/USDT", "long")
    m2.register_open("p2", protection_registered=True)
    stale = datetime.now(timezone.utc) - timedelta(hours=1)
    ok, reason, _ = m2.request_exit("p2", ExitReason.TIME_STOP, ts=stale)
    assert ok is False and reason == "STALE_EXIT"


def test_partial_fill_keeps_position_open() -> None:
    m = PositionManager()
    _open_position(m)
    ok, _ = m.notify_partial_fill("p1", "f2")
    assert ok
    assert m.get("p1").state == PositionState.OPEN
    assert m.get("p1").fill_refs == ("f1", "f2")


def test_rebuild_from_truth_replaces_memory_state() -> None:
    m = PositionManager()
    _open_position(m, pid="ghost")
    m.rebuild_from_truth([{"position_id": "real", "symbol": "ETH/USDT", "side": "short"}])
    assert m.get("ghost") is None
    assert m.get("real").state == PositionState.OPEN


def test_exit_controller_issues_single_close_for_competing_exits() -> None:
    oms = _FakeOms()
    ctl = ExitController(oms=oms)
    ok, _ = ctl.register_open_from_fill(position_id="p1", symbol="BTC/USDT", side="long", intent=_intent(), order_result=_FakeOrder())
    assert ok
    o1 = ctl.handle_exit_trigger(position_id="p1", trigger=ExitReason.TAKE_PROFIT)
    assert o1.accepted and o1.action == "closed"
    o2 = ctl.handle_exit_trigger(position_id="p1", trigger=ExitReason.STOP_LOSS)
    assert o2.accepted is False
    assert len(oms.closes) == 1


def test_exit_controller_records_protection_executed_without_second_close() -> None:
    oms = _FakeOms()
    ctl = ExitController(oms=oms)
    ok, _ = ctl.register_open_from_fill(position_id="p1", symbol="BTC/USDT", side="long", intent=_intent(), order_result=_FakeOrder())
    assert ok
    out = ctl.handle_exit_trigger(position_id="p1", trigger=ExitReason.STOP_LOSS, protection_executed=True)
    assert out.action == "record_only"
    assert len(oms.closes) == 0
