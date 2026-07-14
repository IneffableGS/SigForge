from __future__ import annotations

import inspect
from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.data_gate import (
    OpenDataVerdict,
    apply_verdict_to_intent,
    is_open_intent,
    should_block_open_for_data_gate,
)
from sigforge.application.factory import AnalyzeService
from sigforge.application.trade_service import TradeService
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent


def _intent(
    intent_type: IntentType = IntentType.OPEN_LONG,
    *,
    size: str = "0.05",
    confidence: float = 0.8,
) -> TradeIntent:
    return TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=intent_type,
        confidence=confidence,
        entry=EntrySpec(type="market", size_pct_equity=Decimal(size)),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime(2030, 1, 1, tzinfo=timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="t",
    )


def _verdict(**kwargs) -> OpenDataVerdict:
    base = dict(
        verdict="degrade",
        reasons=["FUNDING_FAILED"],
        size_mult=0.5,
        confidence_cap=0.55,
        mode="testnet",
        path="trade_open",
        core_score=72,
        context_score=58,
    )
    base.update(kwargs)
    return OpenDataVerdict(**base)


def test_is_open_intent_types():
    assert is_open_intent(_intent(IntentType.OPEN_LONG))
    assert is_open_intent(_intent(IntentType.OPEN_SHORT))
    assert is_open_intent(_intent(IntentType.ADD))
    assert is_open_intent(_intent(IntentType.REVERSE))
    assert not is_open_intent(_intent(IntentType.CLOSE))
    assert not is_open_intent(_intent(IntentType.STOP_LOSS))


def test_apply_verdict_scales_size_and_caps_confidence():
    intent = _intent(confidence=0.9)
    updated = apply_verdict_to_intent(intent, _verdict(verdict="degrade", size_mult=0.5, confidence_cap=0.55))
    assert updated.entry is not None
    assert updated.entry.size_pct_equity == Decimal("0.025")
    assert updated.confidence == 0.55
    # original unchanged
    assert intent.entry is not None
    assert intent.entry.size_pct_equity == Decimal("0.05")
    assert intent.confidence == 0.9


def test_apply_verdict_noop_when_not_degrade_or_not_open():
    open_intent = _intent()
    assert apply_verdict_to_intent(open_intent, _verdict(verdict="allow")) is open_intent
    assert apply_verdict_to_intent(open_intent, _verdict(verdict="block")) is open_intent

    close_intent = _intent(IntentType.CLOSE)
    assert apply_verdict_to_intent(close_intent, _verdict(verdict="degrade")) is close_intent


def test_apply_verdict_without_confidence_cap():
    intent = _intent(confidence=0.8)
    updated = apply_verdict_to_intent(
        intent,
        _verdict(verdict="degrade", size_mult=0.75, confidence_cap=None),
    )
    assert updated.entry is not None
    assert updated.entry.size_pct_equity == Decimal("0.0375")
    assert updated.confidence == 0.8


def test_should_block_open_for_data_gate():
    blocked, reason = should_block_open_for_data_gate(
        _intent(),
        _verdict(verdict="block", reasons=["OHLCV_SPOT_FALLBACK", "FUNDING_FAILED"]),
    )
    assert blocked is True
    assert "data_gate" in reason
    assert "block" in reason

    blocked, reason = should_block_open_for_data_gate(_intent(), _verdict(verdict="degrade"))
    assert blocked is False
    assert reason == ""

    blocked, reason = should_block_open_for_data_gate(
        _intent(IntentType.CLOSE),
        _verdict(verdict="block"),
    )
    assert blocked is False
    assert reason == ""


def test_analyze_accepts_data_gate_path():
    sig = inspect.signature(AnalyzeService.analyze)
    assert "data_gate_path" in sig.parameters


def test_trade_passes_trade_open_path():
    src = inspect.getsource(TradeService.trade)
    assert 'data_gate_path="trade_open"' in src or "data_gate_path='trade_open'" in src
