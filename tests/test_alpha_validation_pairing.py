"""#015 validation pairing gap + FillRecovery intent_type metadata tests."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer7_evolution.alpha.validation_pipeline import pair_fills
from sigforge.persistence.repository import Repository


def _fill(
    fill_id: str,
    side: str,
    intent_type: str,
    *,
    price: str = "64926",
    filled_at: str = "2026-08-08T08:22:06+00:00",
) -> dict:
    return {
        "fill_id": fill_id,
        "symbol": "BTC/USDT",
        "side": side,
        "amount": "0.0008",
        "price": price,
        "intent_type": intent_type,
        "trace_id": f"trace-{fill_id}",
        "filled_at": filled_at,
    }


def test_sell_with_open_long_intent_is_exit() -> None:
    # Recovered close fill: side=sell but intent_type=open_long (the #015 bug).
    fills = [
        _fill("28531556382:1", "buy", "open_long", filled_at="2026-08-08T08:22:06+00:00"),
        _fill(
            "recovery:oms-ext-374b:28531556458",
            "sell",
            "open_long",
            price="64926.0",
            filled_at="2026-08-08T08:49:31+00:00",
        ),
    ]
    pairs = pair_fills(fills)
    assert len(pairs) == 1
    assert pairs[0].entry_fill_id == "28531556382:1"
    assert pairs[0].exit_fill_id == "recovery:oms-ext-374b:28531556458"


def test_buy_with_close_intent_is_entry() -> None:
    fills = [
        _fill("e1", "buy", "close", filled_at="2026-08-08T08:00:00+00:00"),
        _fill("x1", "sell", "close", price="64930", filled_at="2026-08-08T08:05:00+00:00"),
    ]
    pairs = pair_fills(fills)
    assert len(pairs) == 1
    assert pairs[0].entry_fill_id == "e1"
    assert pairs[0].exit_fill_id == "x1"


def test_unknown_side_fail_closed_no_pairing() -> None:
    fills = [
        _fill("e1", "unknown", "open_long"),
        _fill("x1", "sell", "close"),
    ]
    assert pair_fills(fills) == []


def test_normal_pairing_regression() -> None:
    fills = [
        _fill("e1", "buy", "open_long", filled_at="2026-08-08T08:00:00+00:00"),
        _fill("x1", "sell", "close", price="64930", filled_at="2026-08-08T08:05:00+00:00"),
        _fill("e2", "buy", "open_long", price="64931", filled_at="2026-08-08T08:10:00+00:00"),
        _fill("x2", "sell", "close", price="64932", filled_at="2026-08-08T08:15:00+00:00"),
    ]
    pairs = pair_fills(fills)
    assert [p.entry_fill_id for p in pairs] == ["e1", "e2"]
    assert [p.exit_fill_id for p in pairs] == ["x1", "x2"]


def _build(tmp_path):
    repo = Repository(tmp_path / "qf.db")
    ex = FakeExchange(
        balance=Decimal("10000"),
        prices={"BTC/USDT": Decimal("64925.4")},
    )
    limits = RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )
    oms = OrderManagementSystem(
        ex,
        RiskEngine(limits),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    return repo, ex, oms


def test_fill_recovery_close_order_intent_not_open_long(
    tmp_path, monkeypatch
) -> None:
    repo, ex, oms = _build(tmp_path)
    recovery = FillRecovery(oms, ex, recovery_v0=True)
    repo.save_order_status(
        order_id="oms-ext-cleanup-1",
        symbol="BTC/USDT",
        status=OrderStatus.SUBMITTED,
        client_order_id="f1-cleanup-reduce-abc123",
        internal_order_id="oms-ext-cleanup-1",
        exchange_order_id="28531556458",
    )

    def _fill_stream(symbol, *, order_id=None, client_order_id=None):
        return [{"amount": "0.0008", "price": "64926.0", "side": "sell"}]

    monkeypatch.setattr(ex, "fill_stream", _fill_stream)
    monkeypatch.setattr(
        ex,
        "query_order",
        lambda *a, **kw: {
            "status": "closed",
            "filled": "0.0008",
            "amount": "0.0008",
        },
    )
    # No explicit intent_type: recovery must resolve close/reduce-only semantics.
    assert recovery.recover_order("oms-ext-cleanup-1") == 1
    fills = repo.list_fills()
    assert len(fills) == 1
    assert fills[0]["intent_type"] != "open_long"


def test_fill_recovery_open_order_still_open_long(tmp_path, monkeypatch) -> None:
    repo, ex, oms = _build(tmp_path)
    recovery = FillRecovery(oms, ex, recovery_v0=True)
    repo.save_order_status(
        order_id="oms-f1-entry",
        symbol="BTC/USDT",
        status=OrderStatus.SUBMITTED,
        client_order_id="f1-entry",
        internal_order_id="oms-f1-entry",
        exchange_order_id="28531000001",
    )

    def _fill_stream(symbol, *, order_id=None, client_order_id=None):
        return [{"amount": "0.0008", "price": "64926.0", "side": "buy"}]

    monkeypatch.setattr(ex, "fill_stream", _fill_stream)
    assert recovery.recover_order("oms-f1-entry") == 1
    fills = repo.list_fills()
    assert fills[0]["intent_type"] == "open_long"
