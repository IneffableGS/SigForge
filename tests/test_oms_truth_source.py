"""M3 S5: OMS sole truth — adapter/bridge accept ≠ Filled."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits():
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


def _intent(intent_type=IntentType.OPEN_LONG):
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="oms truth",
    )


def _freqtrade_pipeline(tmp_path, *, oms_truth_strict: bool = False):
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    repo = Repository(tmp_path / "oms_truth.db")
    bridge = SignalBridge(tmp_path / "signals.db")
    pipe = ExecutionPipeline(
        ex,
        repo,
        _limits(),
        audit_dir=tmp_path / "audit",
        execution_backend="freqtrade",
        signal_bridge=bridge,
        oms_truth_strict=oms_truth_strict,
    )
    return pipe, ex, repo, bridge


def test_bridge_enqueue_success_is_not_filled(tmp_path):
    """Bridge/adapter enqueue success must not create filled positions or fills."""
    pipe, _ex, repo, bridge = _freqtrade_pipeline(tmp_path)
    intent = _intent()

    result = pipe._queue_freqtrade_intent(intent, trace_id="tr-enqueue")

    assert result.success is True
    assert "queued" in result.message.lower() or "accepted" in result.message.lower()
    assert "not filled" in result.message.lower()
    assert result.fill_price is None
    assert result.amount is None
    assert bridge.list_pending(), "intent should be queued on bridge"
    assert repo.count_open_positions() == 0
    assert repo.list_fills() == []


def test_fill_only_after_oms_record(tmp_path):
    """Filled/position truth appears only after OMS.record_fill (and after-exec path)."""
    pipe, _ex, repo, _bridge = _freqtrade_pipeline(tmp_path)
    intent = _intent()

    # Enqueue alone leaves repository empty.
    pipe._queue_freqtrade_intent(intent, trace_id="tr-pre")
    assert repo.count_open_positions() == 0
    assert repo.list_fills() == []

    # Named OMS truth entry makes the fill visible.
    pipe.oms.record_fill(
        fill_id="fill-oms-1",
        symbol=intent.symbol,
        side="buy",
        amount=Decimal("0.1"),
        price=Decimal("100"),
        intent_type=intent.intent_type.value,
        trace_id="tr-pre",
    )
    fills = repo.list_fills()
    assert len(fills) == 1
    assert fills[0]["fill_id"] == "fill-oms-1"

    # Full after-execution path (native fill receipt) opens a position.
    filled = OrderResult(
        success=True,
        order_id="ord-1",
        client_order_id=intent.intent_id,
        message="订单已提交",
        fill_price=Decimal("100"),
        amount=Decimal("0.15"),
        position_id="pos-truth-1",
    )
    pipe._after_execution(intent, filled, None, trace_id="tr-fill")
    assert repo.count_open_positions() == 1
    assert repo.get_open_position_for_symbol(intent.symbol) is not None


def test_oms_truth_strict_rejects_adapter_as_filled(tmp_path):
    """When oms_truth_strict=True, treating adapter accept as fill raises hard failure."""
    pipe, _ex, repo, _bridge = _freqtrade_pipeline(tmp_path, oms_truth_strict=True)
    intent = _intent()
    queued = pipe._freqtrade_queued_result(intent)

    with pytest.raises((ValueError, RuntimeError), match="(?i)not a fill|adapter|oms_truth"):
        pipe._after_execution(intent, queued, None, trace_id="tr-strict")

    assert repo.count_open_positions() == 0
    assert repo.list_fills() == []


def test_oms_truth_strict_default_false(tmp_path):
    """Flag defaults false: soft-guard still refuses junk position from adapter receipt."""
    pipe, _ex, repo, _bridge = _freqtrade_pipeline(tmp_path, oms_truth_strict=False)
    assert pipe.oms_truth_strict is False
    intent = _intent()
    queued = pipe._freqtrade_queued_result(intent)

    # Soft path: no raise, but still must not invent a filled position.
    pipe._after_execution(intent, queued, None, trace_id="tr-soft")
    assert repo.count_open_positions() == 0
    assert repo.list_fills() == []
