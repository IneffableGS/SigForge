"""G2-hardening: lifecycle bridge and manager-owned exit triggers."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.exit_triggers import (
    ExitTriggerEvaluator,
    LifecycleBridge,
)
from sigforge.application.strategy_engine.position_lifecycle import (
    ExitReason,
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


def _open(ctl: ExitController, *, opened_at: datetime | None = None, horizon: int | None = 6) -> str:
    from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent

    intent = TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05"), risk_budget_pct=Decimal("0.01")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="x",
        strategy_source={"horizon": horizon},
    )
    ctl.register_open_from_fill(
        position_id="p1", symbol="BTC/USDT", side="long", intent=intent, order_result=_FakeOrder()
    )
    return "p1"


def test_bridge_records_protection_executed_without_second_close() -> None:
    oms = _FakeOms()
    ctl = ExitController(oms=oms)
    _open(ctl)
    bridge = LifecycleBridge(ctl)
    bridge.notify("p1", "stop_loss", True)
    assert ctl.manager.get("p1").state == PositionState.EXIT_PENDING
    assert len(oms.closes) == 0  # protection already executed on venue


def test_time_stop_trigger_closes_via_manager() -> None:
    oms = _FakeOms()
    ctl = ExitController(oms=oms)
    _open(ctl, horizon=1)
    ev = ExitTriggerEvaluator(
        ctl,
        now_provider=lambda: datetime.now(timezone.utc) + timedelta(hours=2),
    )
    result = ev.run_exit_checks()
    assert len(result["time_stops"]) == 1
    assert len(oms.closes) == 1
    assert ctl.manager.get("p1").state == PositionState.CLOSED


def test_protection_loss_escalates() -> None:
    oms = _FakeOms()
    ctl = ExitController(oms=oms)
    ctl.manager.begin_entry("p2", "BTC/USDT", "long")
    # ENTRY_PENDING without protection -> protection-loss escalation signal
    ev = ExitTriggerEvaluator(ctl)
    result = ev.run_exit_checks()
    assert result["protection_losses"] == ["p2"]
