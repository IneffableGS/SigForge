"""PEW-EXIT smoke: Intent → propose → confirm → OMS → Outcome (no glue).

Paper/Test PEW v0 wiring validation only.
≠ G01-B PASS, ≠ production live trading readiness.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.application.confirm_outcome import confirm_and_ensure_outcome
from sigforge.application.outcome import (
    EnsureOutcomeStatus,
    ensure_outcome_published,
)
from sigforge.application.trade_intent_publish import (
    EnsureTradeIntentStatus,
    ensure_trade_intent_published,
)
from sigforge.core.config.settings import EventSettings, SigForgeSettings
from sigforge.core.event_bus.compat import to_envelope
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.event_store import EventQuery
from tests.integration.flags import ACCEPTANCE_NOT_LIVE_READY, FLAGS_OFF, PAPER_SPINE_ON
from tests.integration.spine_fixtures import (
    make_event_store,
    make_intent,
    make_ledger,
    make_pipeline,
    new_correlation_id,
)

pytestmark = pytest.mark.m1_m5_integration


def _wire_bus_projector(bus: InProcessEventBus, projector: DecisionLedgerProjector) -> None:
    async def _on_event(event) -> None:
        await projector.project(to_envelope(event))

    for event_type in (EventType.TRADE_INTENT, EventType.OUTCOME):
        bus.subscribe(event_type, _on_event)
    # Dual-publish past-tense types when envelope_v2 is on
    bus.subscribe(EventType.TRADE_INTENT_SUBMITTED, _on_event)
    bus.subscribe(EventType.OUTCOME_RECORDED, _on_event)


@pytest.mark.asyncio
async def test_pew_exit_smoke_intent_confirm_oms_outcome_no_glue(tmp_path):
    """Acceptance Profile A + pew_v1: production ensure paths, no Intent/Outcome glue."""
    assert "NOT production live trading readiness" in ACCEPTANCE_NOT_LIVE_READY
    assert PAPER_SPINE_ON.to_settings().event.production_event_wiring_v1 is True

    corr = new_correlation_id(prefix="pew-exit")
    store = make_event_store(tmp_path)
    bus = InProcessEventBus(store=store)
    ledger = make_ledger(tmp_path)
    projector = DecisionLedgerProjector(ledger)
    _wire_bus_projector(bus, projector)

    intent = make_intent(correlation_id=corr)
    pipe, _ex, repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    settings = PAPER_SPINE_ON.to_settings()
    app = SimpleNamespace(
        bus=bus,
        pipeline=pipe,
        settings=settings,
        decision_ledger=ledger,
        event_store=store,
    )

    # --- Intent (Application ensure; not Pipeline; not glue) ---
    first_intent = await ensure_trade_intent_published(
        bus,
        intent,
        trace_id=corr,
        event_envelope_v2=settings.event.event_envelope_v2,
        decision_ledger=ledger,
        event_store=store,
    )
    second_intent = await ensure_trade_intent_published(
        bus,
        intent,
        trace_id=corr,
        event_envelope_v2=settings.event.event_envelope_v2,
        decision_ledger=ledger,
        event_store=store,
    )
    assert first_intent.status == EnsureTradeIntentStatus.PUBLISHED
    assert second_intent.status == EnsureTradeIntentStatus.ALREADY_PUBLISHED

    intent_rows = await store.read(
        EventQuery(correlation_id=corr, event_types=("trade_intent",))
    )
    assert len(intent_rows) == 1
    assert intent_rows[0].payload.get("intent_id") == intent.intent_id
    assert intent_rows[0].correlation_id == corr

    # --- Policy → OMS via real Pipeline ---
    positions_before = repo.count_open_positions()
    proposal = pipe.propose(intent, trace_id=corr)
    assert proposal.risk_passed is True
    assert proposal.approval is not None

    order = await confirm_and_ensure_outcome(
        app, proposal.approval.approval_id, trace_id=corr
    )
    assert order.success is True
    assert order.order_id is not None
    assert repo.count_open_positions() == positions_before + 1

    # --- Outcome ensure idempotent (no glue) ---
    again = await ensure_outcome_published(
        bus,
        corr,
        intent,
        order,
        event_envelope_v2=settings.event.event_envelope_v2,
        decision_ledger=ledger,
        event_store=store,
    )
    assert again.status == EnsureOutcomeStatus.ALREADY_PUBLISHED

    outcome_rows = await store.read(
        EventQuery(correlation_id=corr, event_types=("outcome",))
    )
    assert len(outcome_rows) == 1
    assert outcome_rows[0].payload.get("order_id") == order.order_id
    assert outcome_rows[0].payload.get("intent_id") == intent.intent_id
    assert outcome_rows[0].correlation_id == corr

    # --- Ledger: same correlation_id; Intent + Outcome from Bus projection ---
    chain = ledger.get_chain(corr)
    stages = [row["stage"] for row in chain]
    assert "TRADE_INTENT" in stages
    assert "OUTCOME" in stages
    assert stages.count("TRADE_INTENT") == 1
    assert stages.count("OUTCOME") == 1
    for row in chain:
        assert row["correlation_id"] == corr

    # Policy/Command may still arrive via Pipeline sync projector (R2) — not G01-B claim
    assert "NOT" in ACCEPTANCE_NOT_LIVE_READY or "not" in ACCEPTANCE_NOT_LIVE_READY.lower()


@pytest.mark.asyncio
async def test_pew_v1_off_confirm_does_not_force_outcome(tmp_path):
    """Product/default and FLAGS_OFF: pew_v1 OFF — confirm does not publish Outcome."""
    assert EventSettings().production_event_wiring_v1 is False
    assert SigForgeSettings().event.production_event_wiring_v1 is False
    assert FLAGS_OFF.to_settings().event.production_event_wiring_v1 is False

    corr = new_correlation_id(prefix="pew-off")
    store = make_event_store(tmp_path)
    bus = InProcessEventBus(store=store)
    ledger = make_ledger(tmp_path)
    intent = make_intent(correlation_id=corr)
    # Spine ON for propose/confirm success; pew explicitly OFF (legacy confirm gap)
    settings = PAPER_SPINE_ON.to_settings().model_copy(
        update={
            "event": PAPER_SPINE_ON.to_settings().event.model_copy(
                update={"production_event_wiring_v1": False}
            )
        }
    )
    pipe, _ex, _repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    app = SimpleNamespace(
        bus=bus,
        pipeline=pipe,
        settings=settings,
        decision_ledger=ledger,
        event_store=store,
    )
    proposal = pipe.propose(intent, trace_id=corr)
    order = await confirm_and_ensure_outcome(
        app, proposal.approval.approval_id, trace_id=corr
    )
    assert order.success is True
    rows = await store.read(
        EventQuery(correlation_id=corr, event_types=("outcome", "outcome_recorded"))
    )
    assert rows == []
    assert not ledger.has_stage(corr, "OUTCOME")
