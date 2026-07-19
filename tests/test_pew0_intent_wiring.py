"""PEW-0: Intent Production Wiring — ensure_trade_intent_published.

Paper/Test only. Does NOT claim G01-B or Outcome wiring (PEW-1).
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from sigforge.core.config.settings import EventSettings, SigForgeSettings
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.event_store import EventQuery, SQLiteEventStore
from tests.integration.spine_fixtures import make_intent


@pytest.mark.asyncio
async def test_ensure_publishes_trade_intent_once(tmp_path):
    from sigforge.application.trade_intent_publish import (
        EnsureTradeIntentStatus,
        ensure_trade_intent_published,
    )

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = DecisionLedger(tmp_path / "ledger.db")
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        from sigforge.core.event_bus.compat import to_envelope

        await projector.project(to_envelope(event))

    bus.subscribe(EventType.TRADE_INTENT, _project)

    intent = make_intent(correlation_id="pew0-once")
    result = await ensure_trade_intent_published(
        bus,
        intent,
        trace_id="pew0-once",
        decision_ledger=ledger,
        event_store=store,
    )

    assert result.status == EnsureTradeIntentStatus.PUBLISHED
    rows = await store.read(
        EventQuery(correlation_id="pew0-once", event_types=("trade_intent",))
    )
    assert len(rows) == 1
    assert rows[0].payload.get("intent_id") == intent.intent_id
    assert ledger.has_stage("pew0-once", "TRADE_INTENT")


@pytest.mark.asyncio
async def test_ensure_is_idempotent(tmp_path):
    from sigforge.application.trade_intent_publish import (
        EnsureTradeIntentStatus,
        ensure_trade_intent_published,
    )

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = DecisionLedger(tmp_path / "ledger.db")
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        from sigforge.core.event_bus.compat import to_envelope

        await projector.project(to_envelope(event))

    bus.subscribe(EventType.TRADE_INTENT, _project)

    intent = make_intent(correlation_id="pew0-idem")
    first = await ensure_trade_intent_published(
        bus,
        intent,
        trace_id="pew0-idem",
        decision_ledger=ledger,
        event_store=store,
    )
    second = await ensure_trade_intent_published(
        bus,
        intent,
        trace_id="pew0-idem",
        decision_ledger=ledger,
        event_store=store,
    )

    assert first.status == EnsureTradeIntentStatus.PUBLISHED
    assert second.status == EnsureTradeIntentStatus.ALREADY_PUBLISHED
    rows = await store.read(
        EventQuery(correlation_id="pew0-idem", event_types=("trade_intent",))
    )
    assert len(rows) == 1
    assert ledger.has_stage("pew0-idem", "TRADE_INTENT")


def test_pew_v1_flag_defaults_off():
    assert EventSettings().production_event_wiring_v1 is False
    assert SigForgeSettings().event.production_event_wiring_v1 is False


@pytest.mark.asyncio
async def test_pew_flag_off_skips_idempotency_sources(tmp_path):
    """Flag OFF: ensure still publishes, but Analyze-style path without ledger/store
    retains legacy non-idempotent double publish (no forced wiring)."""
    from sigforge.application.trade_intent_publish import ensure_trade_intent_published

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    intent = make_intent(correlation_id="pew0-flag-off")

    await ensure_trade_intent_published(bus, intent, trace_id="pew0-flag-off")
    await ensure_trade_intent_published(bus, intent, trace_id="pew0-flag-off")

    rows = await store.read(
        EventQuery(correlation_id="pew0-flag-off", event_types=("trade_intent",))
    )
    assert len(rows) == 2


def test_pipeline_source_has_no_trade_intent_publish():
    """ExecutionPipeline must not become a TRADE_INTENT producer (PEW-D / PEW-0)."""
    pipeline_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "sigforge"
        / "layer5_execution"
        / "pipeline.py"
    )
    source = pipeline_path.read_text(encoding="utf-8")
    tree = ast.parse(source)

    forbidden = {
        "TRADE_INTENT",
        "TRADE_INTENT_SUBMITTED",
        "trade_intent",
        "trade_intent_submitted",
    }
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value in forbidden:
                pytest.fail(
                    f"pipeline.py must not reference Intent event type {node.value!r}"
                )
        if isinstance(node, ast.Attribute) and node.attr in {
            "TRADE_INTENT",
            "TRADE_INTENT_SUBMITTED",
        }:
            pytest.fail(f"pipeline.py must not reference EventType.{node.attr}")

    assert "ensure_trade_intent_published" not in source
