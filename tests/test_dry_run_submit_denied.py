"""Dry Run: venue submit must fail closed when allow_real_order is false."""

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
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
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


def _intent(**overrides) -> TradeIntent:
    base = dict(
        intent_id="i-dry-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.7,
        entry=EntrySpec(
            type="limit", price=Decimal("100"), size_pct_equity=Decimal("0.05")
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="dry run test",
    )
    base.update(overrides)
    return TradeIntent(**base)


def _dry_run_context() -> TradingContext:
    return TradingContext(
        mode=TradingMode.DRY_RUN,
        venue="binance_testnet",
        execution_backend=ExecutionBackend.NATIVE,
        risk_profile="dry_run",
        approval_policy="hitl",
        capital_limit=CapitalLimit(max_usdt=Decimal("200")),
        allow_real_order=False,
    )


def _pipeline(tmp_path) -> ExecutionPipeline:
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "dry.db")
    return ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="native",
        mode="dry_run",
        risk_guard_v0=True,
        policy_spine_v1=True,
        trading_context=_dry_run_context(),
    )


def test_dry_run_route_execution_denies_without_calling_exchange(tmp_path) -> None:
    pipe = _pipeline(tmp_path)
    pipe.exchange.create_entry_order = MagicMock(wraps=pipe.exchange.create_entry_order)

    prop = pipe.propose(_intent())
    assert prop.approval is not None
    result = pipe.confirm_and_execute(prop.approval.approval_id)

    assert result.success is False
    assert "[DRY_RUN]" in (result.message or "")
    pipe.exchange.create_entry_order.assert_not_called()
