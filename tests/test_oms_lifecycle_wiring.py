"""OMS lifecycle wiring: create → ACCEPTED → submit → bind exchange → SUBMITTED → FILLED."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import IntentType, TradeIntent, EntrySpec, ExitSpec
from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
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


def _intent(intent_id: str = "intent-1") -> TradeIntent:
    return TradeIntent(
        intent_id=intent_id,
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.9,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.01"), take_profit_pct=Decimal("0.02")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="lifecycle wiring",
        leverage=1,
    )


def test_execute_intent_lifecycle_writes_oms_orders_with_dual_ids(tmp_path: Path) -> None:
    from tests.conftest import seed_execution_truth_ok, seed_safety_normal

    repo = Repository(tmp_path / "sigforge.db")
    seed_execution_truth_ok(repo)
    seed_safety_normal(repo)
    exchange = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    oms = OrderManagementSystem(
        exchange,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    ctx = RiskContext(
        equity_usdt=Decimal("10000"),
        current_price=Decimal("100"),
        open_position_count=0,
    )
    intent = _intent()
    result = oms.execute_intent(intent, ctx)

    assert result.success is True
    assert result.internal_order_id == f"oms-{intent.intent_id}-entry"
    assert result.exchange_order_id is not None
    # Compat: order_id remains venue/legacy id (= exchange id after ACK)
    assert result.order_id == result.exchange_order_id
    assert result.order_id != result.internal_order_id

    row = repo.get_order(result.internal_order_id)
    assert row is not None
    assert row["internal_order_id"] == result.internal_order_id
    assert row["exchange_order_id"] == result.exchange_order_id
    assert row["status"] == OrderStatus.SUBMITTED.value
    assert row["client_order_id"] == f"{intent.intent_id}_entry"

    # Simulate pipeline FILLED transition after record_fill
    oms.record_fill(
        fill_id=f"{result.order_id}:1",
        symbol="BTC/USDT",
        side="buy",
        amount=result.amount or Decimal("0"),
        price=result.fill_price or Decimal("100"),
        intent_type="open_long",
        trace_id=intent.intent_id,
    )
    oms.transition_order(result.internal_order_id, OrderStatus.FILLED)
    assert repo.get_order_status(result.internal_order_id) == OrderStatus.FILLED


def test_lifecycle_flag_off_does_not_write_oms_orders(tmp_path: Path) -> None:
    from tests.conftest import seed_execution_truth_ok, seed_safety_normal

    repo = Repository(tmp_path / "sigforge.db")
    seed_execution_truth_ok(repo)
    seed_safety_normal(repo)
    exchange = FakeExchange(prices={"BTC/USDT": Decimal("100")})
    oms = OrderManagementSystem(
        exchange,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=False,
    )
    ctx = RiskContext(
        equity_usdt=Decimal("10000"),
        current_price=Decimal("100"),
        open_position_count=0,
    )
    result = oms.execute_intent(_intent("intent-off"), ctx)
    assert result.success is True
    assert result.internal_order_id is None
    assert repo.list_orders() == []
