"""Commit D: additive 30-minute max-hold via PositionManager/ExitController."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.exit_triggers import ExitTriggerEvaluator
from sigforge.application.strategy_engine.position_lifecycle import (
    ExitReason,
    PositionManager,
    PositionState,
)
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.intent_source import IntentSource


def _intent(max_holding_seconds: int | None = 1800) -> TradeIntent:
    source = {
        "candidate_id": None,
        "experiment_id": "exp-0",
        "max_holding_seconds": max_holding_seconds,
    }
    return TradeIntent(
        intent_id="exp-intent",
        symbol="SOLUSDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=IntentSource.EXPERIMENTAL,
        confidence=0.6,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.05"),
            notional_usdt=Decimal("50"),
            risk_budget_pct=Decimal("0.001"),
        ),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.005"),
            take_profit_pct=Decimal("0.01"),
        ),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=30),
        agent_votes={},
        dissent=[],
        thesis_summary="experiment 0",
        leverage=5,
        strategy_source=source,
    )


def _entry_order() -> OrderResult:
    return OrderResult(
        success=True,
        order_id="entry-1",
        fill_price=Decimal("100"),
        amount=Decimal("0.5"),
        message="filled",
    )


def _controller() -> tuple[ExitController, PositionManager]:
    manager = PositionManager()
    controller = ExitController(manager=manager, oms=None)
    ok, msg = controller.register_open_from_fill(
        position_id="pos-1",
        symbol="SOLUSDT",
        side="long",
        intent=_intent(),
        order_result=_entry_order(),
    )
    assert ok, msg
    return controller, manager


def test_register_open_carries_max_holding_seconds() -> None:
    _, manager = _controller()
    pos = manager.get("pos-1")
    assert pos is not None
    assert pos.max_holding_seconds == 1800
    assert pos.state == PositionState.OPEN


def test_time_stop_not_triggered_before_deadline() -> None:
    controller, manager = _controller()
    opened_at = manager.get("pos-1").opened_at
    evaluator = ExitTriggerEvaluator(
        controller,
        now_provider=lambda: opened_at + timedelta(seconds=1799),
    )
    results = evaluator.run_exit_checks()
    assert results["time_stops"] == []


def test_max_holding_triggered_at_deadline() -> None:
    controller, manager = _controller()
    opened_at = manager.get("pos-1").opened_at
    evaluator = ExitTriggerEvaluator(
        controller,
        now_provider=lambda: opened_at + timedelta(seconds=1800),
    )
    results = evaluator.run_exit_checks()
    assert len(results["time_stops"]) == 1
    pos = manager.get("pos-1")
    assert pos.state == PositionState.EXIT_PENDING
    assert pos.exit_reason == ExitReason.MAX_HOLDING


def test_hours_horizon_backward_compatible() -> None:
    manager = PositionManager()
    controller = ExitController(manager=manager, oms=None)
    intent = _intent(max_holding_seconds=None)
    source = dict(intent.strategy_source or {})
    source["horizon"] = 1
    intent = intent.model_copy(update={"strategy_source": source})
    ok, msg = controller.register_open_from_fill(
        position_id="pos-2",
        symbol="SOLUSDT",
        side="long",
        intent=intent,
        order_result=_entry_order(),
    )
    assert ok, msg
    pos = manager.get("pos-2")
    assert pos.expected_horizon == 1
    assert pos.max_holding_seconds is None
    opened_at = pos.opened_at
    evaluator = ExitTriggerEvaluator(
        controller,
        now_provider=lambda: opened_at + timedelta(hours=1),
    )
    results = evaluator.run_exit_checks()
    assert len(results["time_stops"]) == 1


def test_completed_position_ignores_second_trigger() -> None:
    controller, manager = _controller()
    pos = manager.get("pos-1")
    opened_at = pos.opened_at
    evaluator = ExitTriggerEvaluator(
        controller,
        now_provider=lambda: opened_at + timedelta(seconds=1800),
    )
    evaluator.run_exit_checks()
    # Second evaluation while EXIT_PENDING must not create another close.
    results = evaluator.run_exit_checks()
    assert results["time_stops"] == []
