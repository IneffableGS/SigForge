"""WP9 — deterministic spine dual-publish + ledger projector checks.

Avoids Forecast/TradeService (non-deterministic ML hold) and full
``build_paper_app`` (slow). Uses the same factory bus/projector wiring
plus ``AnalyzeService._publish_trade_intent`` / ``publish_outcome``.
"""

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.factory import (
    AnalyzeService,
    _build_event_bus,
    _wire_ledger_projector,
)
from sigforge.application.outcome import publish_outcome
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import EntrySpec, ExitSpec, IntentType, TradeIntent
from sigforge.core.config.settings import EventSettings, SigForgeSettings
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.event_store import SQLiteEventStore


def _settings(*, envelope: bool, projector: bool) -> SigForgeSettings:
    return SigForgeSettings(
        event=EventSettings(
            event_envelope_v2=envelope,
            ledger_projector_v1=projector,
        )
    )


def _intent() -> TradeIntent:
    return TradeIntent(
        intent_id="intent-wp9",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        correlation_id="intent-wp9",
        confidence=0.8,
        entry=EntrySpec(
            type="market",
            size_pct_equity=Decimal("0.02"),
            risk_budget_pct=Decimal("0.02"),
        ),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(hours=1),
        agent_votes={},
        dissent=[],
        thesis_summary="deterministic spine emit",
    )


def _app(tmp_path, *, envelope: bool, projector: bool):
    settings = _settings(envelope=envelope, projector=projector)
    data_dir = tmp_path / "data"
    data_dir.mkdir(parents=True, exist_ok=True)
    bus = _build_event_bus(SQLiteEventStore(data_dir / "sigforge_events.db"), settings)
    decision_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    _wire_ledger_projector(bus, decision_ledger, settings)
    return SimpleNamespace(
        bus=bus,
        settings=settings,
        mode="paper",
        evaluation_ledger=None,
        decision_ledger=decision_ledger,
    )


async def _publish_spine_pair(app, *, envelope_v2: bool, trace_id: str = "trace-wp9-spine"):
    intent = _intent()
    order = OrderResult(success=True, message="ok", order_id="ord-1")
    block_key, block_reason = await AnalyzeService(app)._publish_trade_intent(trace_id, intent)
    assert block_key is None and block_reason is None
    await publish_outcome(
        app.bus,
        trace_id,
        intent,
        order,
        event_envelope_v2=envelope_v2,
    )
    return trace_id


@pytest.mark.asyncio
async def test_paper_path_emits_spine_events(tmp_path):
    app = _app(tmp_path, envelope=True, projector=True)
    trace_id = await _publish_spine_pair(app, envelope_v2=True)

    replayed = await app.bus.replay(trace_id)
    types = {e.event_type for e in replayed}

    assert "trade_intent" in types
    assert "trade_intent_submitted" in types
    assert "outcome" in types
    assert "outcome_recorded" in types

    chain = app.decision_ledger.get_chain(trace_id)
    stages = {row["stage"] for row in chain}
    assert "TRADE_INTENT" in stages
    assert "OUTCOME" in stages
    assert len([r for r in chain if r["stage"] == "TRADE_INTENT"]) == 1
    assert len([r for r in chain if r["stage"] == "OUTCOME"]) == 1


@pytest.mark.asyncio
async def test_flags_off_no_dual_publish_types(tmp_path):
    app = _app(tmp_path, envelope=False, projector=False)
    trace_id = await _publish_spine_pair(app, envelope_v2=False)

    replayed = await app.bus.replay(trace_id)
    types = {e.event_type for e in replayed}

    assert "trade_intent" in types
    assert "outcome" in types
    assert "trade_intent_submitted" not in types
    assert "outcome_recorded" not in types


def test_event_flags_default_off():
    settings = SigForgeSettings()
    assert settings.event.event_envelope_v2 is False
    assert settings.event.command_bus_v1 is False
    assert settings.event.ledger_projector_v1 is False
    assert settings.event.schema_registry_strict is False
