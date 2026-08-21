"""P3-2: lifecycle regression matrix (stale/dup/restart/reconcile/emergency)."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.position_lifecycle import (
    ExitReason,
    PositionManager,
    PositionState,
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


class _FailingOnceOms:
    def __init__(self) -> None:
        self.failures = 0
        self.successes = 0

    def execute_reduce_only_close(self, **kwargs):
        if self.failures == 0:
            self.failures += 1
            from sigforge.contracts.execution import OrderResult

            return OrderResult(success=False, message="first close rejected")
        self.successes += 1
        return _FakeOrder()


def _controller() -> tuple[ExitController, _FakeOms]:
    oms = _FakeOms()
    return ExitController(oms=oms), oms


def _open(ctl: ExitController, pid: str = "p1") -> None:
    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent

    intent = TradeIntent(
        intent_id=pid,
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05"), risk_budget_pct=Decimal("0.01")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="x",
    )
    ctl.register_open_from_fill(position_id=pid, symbol="BTC/USDT", side="long", intent=intent, order_result=_FakeOrder())


def test_duplicate_open_rejected() -> None:
    ctl, _ = _controller()
    _open(ctl)
    _open(ctl, pid="p1")  # second register_open: ENTRY_PENDING -> OPEN invalid
    assert ctl.manager.get("p1").state == PositionState.OPEN


def test_restart_rebuilds_from_truth_and_stale_exit_rejected() -> None:
    ctl, oms = _controller()
    _open(ctl)
    ctl.manager.rebuild_from_truth([{"position_id": "p1", "symbol": "BTC/USDT", "side": "long"}])
    assert ctl.manager.get("p1").state == PositionState.OPEN
    stale = datetime.now(timezone.utc) - timedelta(hours=1)
    ok, reason, _ = ctl.manager.request_exit("p1", ExitReason.TIME_STOP, ts=stale)
    assert ok is False and reason == "STALE_EXIT"


def test_reconciliation_mismatch_fails_closed() -> None:
    ctl, _ = _controller()
    _open(ctl, pid="ghost")
    report = ctl.manager.reconcile_with_truth(truth_open_ids=set())
    assert report["closed"] == ["ghost"]
    assert ctl.manager.get("ghost").state == PositionState.CLOSED
    report2 = ctl.manager.reconcile_with_truth(truth_open_ids={"unknown"})
    assert report2["untracked"] == ["unknown"]


def test_emergency_overrides_pending_exit_single_close() -> None:
    oms = _FailingOnceOms()
    ctl = ExitController(oms=oms)
    _open(ctl)
    ctl.handle_exit_trigger(position_id="p1", trigger=ExitReason.TAKE_PROFIT)
    assert ctl.manager.get("p1").state == PositionState.EXIT_PENDING
    out = ctl.handle_exit_trigger(position_id="p1", trigger=ExitReason.EMERGENCY_FLATTEN)
    assert out.accepted and out.action == "closed"
    assert oms.failures == 1
    assert oms.successes == 1


def test_partial_fill_and_protection_loss_paths() -> None:
    ctl, oms = _controller()
    _open(ctl)
    ctl.manager.notify_partial_fill("p1", "f2")
    assert ctl.manager.get("p1").state == PositionState.OPEN
    # protection-loss: ENTRY_PENDING without protection stays non-executable
    m2 = PositionManager()
    m2.begin_entry("p2", "BTC/USDT", "long")
    ok, _ = m2.register_open("p2", protection_registered=False)
    assert ok is False
    assert m2.get("p2").state == PositionState.ENTRY_PENDING
    assert len(oms.closes) == 0
