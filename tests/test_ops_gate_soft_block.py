from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.factory import AnalyzeService
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.settings import AlphaSettings, OpsGateSettings, SigForgeSettings
from sigforge.core.events.catalog import EventType
from sigforge.layer7_evolution.alpha.ops_gate import (
    OpsCheck,
    OpsGateResult,
    should_soft_block_open,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger


def _no_go() -> OpsGateResult:
    return OpsGateResult(
        verdict="no_go",
        checks=[OpsCheck("samples", "fail", 1, 50, "need more live samples")],
        reason="samples: need more live samples",
    )


def _open_intent() -> TradeIntent:
    return TradeIntent(
        intent_id="intent-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.02"),
        ),
        exit=ExitSpec(
            stop_loss_pct=Decimal("0.02"),
            take_profit_pct=Decimal("0.06"),
        ),
        valid_until=datetime.now(timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="synthetic open",
    )


def test_soft_block_rejects_testnet_open_when_no_go():
    blocked, reason = should_soft_block_open(
        mode="testnet",
        intent_type=IntentType.OPEN_LONG,
        result=_no_go(),
        settings=OpsGateSettings(soft_block_modes=["testnet", "live"]),
    )

    assert blocked is True
    assert "ops_gate no_go" in reason
    assert "need more live samples" in reason


def test_soft_block_force_open_allows_no_go_open():
    blocked, reason = should_soft_block_open(
        mode="testnet",
        intent_type=IntentType.OPEN_LONG,
        result=_no_go(),
        settings=OpsGateSettings(
            soft_block_modes=["testnet", "live"], force_open=True
        ),
    )

    assert blocked is False
    assert "force_open" in reason


def test_soft_block_does_not_block_paper_open():
    blocked, reason = should_soft_block_open(
        mode="paper",
        intent_type=IntentType.OPEN_LONG,
        result=_no_go(),
        settings=OpsGateSettings(),
    )

    assert blocked is False
    assert reason == ""


def test_soft_block_does_not_block_close():
    blocked, reason = should_soft_block_open(
        mode="testnet",
        intent_type=IntentType.CLOSE,
        result=_no_go(),
        settings=OpsGateSettings(),
    )

    assert blocked is False
    assert reason == ""


@pytest.mark.asyncio
async def test_publish_trade_intent_soft_blocks_testnet_open(monkeypatch, tmp_path):
    from sigforge.layer7_evolution.alpha import ops_gate

    class RecordingBus:
        def __init__(self) -> None:
            self.events = []

        async def publish(self, event) -> None:
            self.events.append(event)

    bus = RecordingBus()
    settings = SigForgeSettings(
        alpha=AlphaSettings(
            ops_gate=OpsGateSettings(
                soft_block_modes=["testnet", "live"],
                require_ft_health=False,
            )
        )
    )
    ledger = EvaluationLedger(tmp_path / "eval.db")
    app = SimpleNamespace(
        bus=bus,
        mode="testnet",
        settings=settings,
        pipeline=None,
        evaluation_ledger=ledger,
    )
    monkeypatch.setattr(
        ops_gate,
        "evaluate_ops_gate",
        lambda ledger, alpha_settings, **kwargs: _no_go(),
    )

    await AnalyzeService(app)._publish_trade_intent("trace-1", _open_intent())

    assert [event.event_type for event in bus.events] == []
    blocked = ledger.by_trace("trace-1")
    assert blocked[0]["kind"] == "ops_gate_block"
    assert blocked[0]["payload"]["intent_type"] == "open_long"
