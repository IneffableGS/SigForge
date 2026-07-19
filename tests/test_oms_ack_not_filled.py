"""WP-03 T3: ACK / Submitted ≠ Filled; only record_fill creates fills."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.layer5_execution.bridge.store import SignalBridge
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


def _intent(intent_type: IntentType = IntentType.OPEN_LONG) -> TradeIntent:
    return TradeIntent(
        intent_id="i-ack-1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="ack not filled",
    )


def _pipeline(
    tmp_path,
    *,
    oms_lifecycle_v0: bool = False,
    fill_immutable_v0: bool = False,
    oms_truth_strict: bool = False,
):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "ack.db")
    bridge = SignalBridge(tmp_path / "signals.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="freqtrade",
        signal_bridge=bridge,
        oms_truth_strict=oms_truth_strict,
        oms_lifecycle_v0=oms_lifecycle_v0,
        fill_immutable_v0=fill_immutable_v0,
    )
    return pipe, ex, repo, bridge


def test_adapter_accept_does_not_create_fill_or_position_lifecycle_on(tmp_path) -> None:
    pipe, _ex, repo, bridge = _pipeline(tmp_path, oms_lifecycle_v0=True)
    intent = _intent()

    result = pipe._queue_freqtrade_intent(intent, trace_id="tr-ack")
    assert result.success is True
    assert "not filled" in result.message.lower() or "queued" in result.message.lower()

    pipe._after_execution(intent, result, None, trace_id="tr-ack")
    assert repo.list_fills() == []
    assert repo.count_open_positions() == 0
    assert bridge.list_pending()


def test_submitted_transition_is_not_a_fill(tmp_path) -> None:
    pipe, _ex, repo, _bridge = _pipeline(tmp_path, oms_lifecycle_v0=True)
    oms = pipe.oms
    oms.create_order(order_id="ord-sub", symbol="BTC/USDT", client_order_id="c-sub")
    oms.transition_order("ord-sub", OrderStatus.PENDING_APPROVAL)
    oms.transition_order("ord-sub", OrderStatus.ACCEPTED)
    oms.transition_order("ord-sub", OrderStatus.SUBMITTED)

    assert repo.get_order_status("ord-sub") == OrderStatus.SUBMITTED
    assert repo.list_fills() == []
    assert repo.count_open_positions() == 0


def test_only_record_fill_creates_fill_under_flags(tmp_path) -> None:
    pipe, _ex, repo, _bridge = _pipeline(
        tmp_path, oms_lifecycle_v0=True, fill_immutable_v0=True
    )
    intent = _intent()
    queued = pipe._freqtrade_queued_result(intent)
    pipe._after_execution(intent, queued, None, trace_id="tr-only")
    assert repo.list_fills() == []

    pipe.oms.record_fill(
        fill_id="fill-only-1",
        symbol=intent.symbol,
        side="buy",
        amount=Decimal("0.12"),
        price=Decimal("100"),
        intent_type=intent.intent_type.value,
        trace_id="tr-only",
    )
    fills = repo.list_fills()
    assert len(fills) == 1
    assert fills[0]["fill_id"] == "fill-only-1"
    projected = pipe.oms.recompute_position(intent.symbol)
    assert projected is not None
    assert projected.size == Decimal("0.12")


def test_lifecycle_on_after_real_fill_uses_projection_not_ad_hoc_only(tmp_path) -> None:
    pipe, _ex, repo, _bridge = _pipeline(
        tmp_path, oms_lifecycle_v0=True, fill_immutable_v0=True
    )
    intent = _intent()
    filled = OrderResult(
        success=True,
        order_id="ord-real-1",
        client_order_id=intent.intent_id,
        message="订单已提交",
        fill_price=Decimal("100"),
        amount=Decimal("0.15"),
        position_id="pos-should-not-bypass",
    )
    pipe._after_execution(intent, filled, None, trace_id="tr-proj")
    fills = repo.list_fills()
    assert len(fills) == 1
    pos = repo.get_open_position_for_symbol(intent.symbol)
    assert pos is not None
    assert pos.size == Decimal("0.15")
    assert pos.entry_price == Decimal("100")
    # Projection identity: recompute matches stored
    again = repo.recompute_position(intent.symbol)
    assert again is not None
    assert again.size == pos.size
    assert again.entry_price == pos.entry_price


def test_partial_fills_same_order_id_two_rows_under_immutable_flag(tmp_path) -> None:
    """Under fill_immutable_v0, same order_id partial fills must not collide on fill_id."""
    pipe, _ex, repo, _bridge = _pipeline(
        tmp_path, oms_lifecycle_v0=True, fill_immutable_v0=True
    )
    intent = _intent()
    first = OrderResult(
        success=True,
        order_id="ord-partial-1",
        client_order_id=intent.intent_id,
        message="partial fill 1",
        fill_price=Decimal("100"),
        amount=Decimal("0.10"),
    )
    second = OrderResult(
        success=True,
        order_id="ord-partial-1",
        client_order_id=intent.intent_id,
        message="partial fill 2",
        fill_price=Decimal("110"),
        amount=Decimal("0.05"),
    )
    pipe._after_execution(intent, first, None, trace_id="tr-pf-1")
    pipe._after_execution(intent, second, None, trace_id="tr-pf-2")

    fills = repo.list_fills()
    assert len(fills) == 2
    fill_ids = {f["fill_id"] for f in fills}
    assert len(fill_ids) == 2
    assert all(fid.startswith("ord-partial-1:") for fid in fill_ids)

    pos = repo.get_open_position_for_symbol(intent.symbol)
    assert pos is not None
    assert pos.size == Decimal("0.15")
    # VWAP: (0.10*100 + 0.05*110) / 0.15
    assert pos.entry_price == (Decimal("100") * Decimal("0.10") + Decimal("110") * Decimal("0.05")) / Decimal(
        "0.15"
    )


def test_oms_truth_strict_still_rejects_adapter_as_filled(tmp_path) -> None:
    pipe, _ex, repo, _bridge = _pipeline(
        tmp_path, oms_lifecycle_v0=True, oms_truth_strict=True
    )
    intent = _intent()
    queued = pipe._freqtrade_queued_result(intent)
    with pytest.raises((ValueError, RuntimeError), match="(?i)not a fill|adapter|oms_truth"):
        pipe._after_execution(intent, queued, None, trace_id="tr-strict")
    assert repo.count_open_positions() == 0
    assert repo.list_fills() == []
