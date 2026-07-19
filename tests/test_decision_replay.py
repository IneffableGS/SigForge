"""WP-M5.8: Decision Flow ReplayEngine (C-M5-15…19)."""

from __future__ import annotations

import inspect

import pytest

from sigforge.core.events.catalog import EventType
from sigforge.core.events.envelope import EventEnvelope
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.event_store import EventQuery, SQLiteEventStore
from sigforge.persistence.replay.engine import ReplayEngine
from sigforge.persistence.replay.types import ReplayNarrative, ReplayRequest


@pytest.mark.asyncio
async def test_replay_assembles_narrative_with_gaps(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    await store.append(
        EventEnvelope(
            event_id="e1",
            event_type=EventType.TRADE_INTENT.value,
            correlation_id="corr-1",
            producer="layer4",
            schema_version="1",
            payload={"intent_id": "i1"},
        )
    )
    await store.append(
        EventEnvelope(
            event_id="e2",
            event_type=EventType.OUTCOME.value,
            correlation_id="corr-1",
            producer="layer7",
            schema_version="1",
            payload={"success": True},
        )
    )
    engine = ReplayEngine(store)
    narrative = await engine.replay(ReplayRequest(correlation_id="corr-1"))
    assert isinstance(narrative, ReplayNarrative)
    assert narrative.correlation_id == "corr-1"
    assert narrative.read_only is True
    assert narrative.produces_facts is False
    assert narrative.is_decision is False
    assert len(narrative.steps) == 2
    assert narrative.spine_coverage.get("trade_intent") is True
    assert narrative.spine_coverage.get("outcome") is True
    # missing order_command → gap, not synthesized
    assert narrative.spine_coverage.get("order_command") is False
    assert any(g.expected_spine_node == "order_command" for g in narrative.gaps)


@pytest.mark.asyncio
async def test_missing_version_is_unavailable(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    await store.append(
        EventEnvelope(
            event_id="e1",
            event_type=EventType.TRADE_INTENT.value,
            correlation_id="corr-2",
            producer="layer4",
            schema_version="legacy",
            payload={},
        )
    )
    # Force empty schema_version path via request model_refs
    engine = ReplayEngine(store)
    narrative = await engine.replay(
        ReplayRequest(
            correlation_id="corr-2",
            model_refs=[{"name": "pm", "version": None, "source": "manifest"}],
        )
    )
    model_refs = narrative.provenance_summary.get("model_refs", [])
    assert any(
        (ref.get("version") if isinstance(ref, dict) else ref.version) == "unavailable"
        for ref in model_refs
    ) or any(g.reason == "VERSION_UNAVAILABLE" for g in narrative.gaps)


@pytest.mark.asyncio
async def test_replay_does_not_write_store_or_ledger(tmp_path):
    store = SQLiteEventStore(tmp_path / "e.db")
    ledger = DecisionLedger(tmp_path / "l.db")
    await store.append(
        EventEnvelope(
            event_id="e1",
            event_type=EventType.TRADE_INTENT.value,
            correlation_id="corr-3",
            producer="layer4",
            schema_version="1",
            payload={},
        )
    )
    before_events = await store.read(EventQuery(correlation_id="corr-3"))
    before_ledger = ledger.get_chain("corr-3")
    engine = ReplayEngine(store, ledger=ledger)
    await engine.replay(
        ReplayRequest(correlation_id="corr-3", include_ledger_view=True)
    )
    after_events = await store.read(EventQuery(correlation_id="corr-3"))
    assert len(after_events) == len(before_events)
    assert ledger.get_chain("corr-3") == before_ledger


def test_replay_engine_has_no_command_bus_or_broker_deps():
    src = inspect.getsource(ReplayEngine)
    assert "CommandBus" not in src
    assert "broker" not in src.lower()
    assert "ExchangeClient" not in src


def test_replay_narrative_not_simulation_type():
    from sigforge.persistence.replay.types import ReplayNarrative

    assert not hasattr(ReplayNarrative, "ohlcv")
    assert ReplayNarrative.model_fields["is_decision"].default is False
    assert ReplayNarrative.model_fields["produces_facts"].default is False


@pytest.mark.asyncio
async def test_order_command_issued_counts_toward_spine_coverage(tmp_path):
    """WP-H1 / Obs-R2: existing EventType.ORDER_COMMAND_ISSUED maps to order_command."""
    store = SQLiteEventStore(tmp_path / "e.db")
    await store.append(
        EventEnvelope(
            event_id="e-intent",
            event_type=EventType.TRADE_INTENT.value,
            correlation_id="corr-h1",
            producer="test",
            schema_version="1",
            payload={"intent_id": "i-h1"},
        )
    )
    await store.append(
        EventEnvelope(
            event_id="e-cmd",
            event_type=EventType.ORDER_COMMAND_ISSUED.value,
            correlation_id="corr-h1",
            producer="layer5_execution.pipeline",
            schema_version="1",
            payload={"intent_id": "i-h1", "command_id": "cmd-h1"},
        )
    )
    await store.append(
        EventEnvelope(
            event_id="e-out",
            event_type=EventType.OUTCOME.value,
            correlation_id="corr-h1",
            producer="test",
            schema_version="1",
            payload={"success": True},
        )
    )
    engine = ReplayEngine(store)
    narrative = await engine.replay(ReplayRequest(correlation_id="corr-h1"))
    assert narrative.spine_coverage.get("trade_intent") is True
    assert narrative.spine_coverage.get("order_command") is True
    assert narrative.spine_coverage.get("outcome") is True
    assert not any(g.expected_spine_node == "order_command" for g in narrative.gaps)
    assert any(s.event_type == EventType.ORDER_COMMAND_ISSUED.value for s in narrative.steps)
