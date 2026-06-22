import pytest

from sigforge.application.outcome import build_outcome, publish_outcome
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer7_evolution.service import EvolutionService
from sigforge.layer6_memory.chroma_store import InMemoryMemoryStore
from datetime import datetime, timedelta, timezone
from decimal import Decimal


@pytest.mark.asyncio
async def test_evolution_service_handles_outcome_event():
    bus = InProcessEventBus()
    memory = InMemoryMemoryStore()
    evolution = EvolutionService(bus=bus, memory=memory, config_dir="config")
    evolution.register(bus)

    captured = []

    async def capture(event):
        captured.append(event.event_type)

    bus.subscribe(EventType.REFLECTION, capture)

    intent = TradeIntent(
        intent_id="i1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        confidence=0.8,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.05")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={"technical": {"bias": "long", "confidence": 0.8}},
        dissent=[],
        thesis_summary="test",
    )
    order = OrderResult(success=True, message="ok")
    await publish_outcome(bus, "trace-evo-1", intent, order)

    assert len(evolution.evaluations) == 1
    assert EventType.REFLECTION in captured
