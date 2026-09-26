"""PEW-1: Outcome Production Wiring — ensure_outcome_published.

Paper/Test only. Does NOT claim G01-B or Intent PEW-0 regressions.
"""

from __future__ import annotations

import ast
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.core.config.settings import EventSettings, SigForgeSettings
from sigforge.core.event_bus.compat import to_envelope
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.contracts.execution import OrderResult
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.event_store import EventQuery, SQLiteEventStore
from tests.integration.flags import PAPER_SPINE_ON
from tests.integration.spine_fixtures import make_intent, make_ledger, make_pipeline


@pytest.mark.asyncio
async def test_ensure_publishes_outcome_once(tmp_path):
    from sigforge.application.outcome import (
        EnsureOutcomeStatus,
        ensure_outcome_published,
    )

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = DecisionLedger(tmp_path / "ledger.db")
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    intent = make_intent(correlation_id="pew1-once")
    order = OrderResult(success=True, order_id="ord-pew1-1", message="filled")
    result = await ensure_outcome_published(
        bus,
        "pew1-once",
        intent,
        order,
        decision_ledger=ledger,
        event_store=store,
    )

    assert result.status == EnsureOutcomeStatus.PUBLISHED
    rows = await store.read(
        EventQuery(correlation_id="pew1-once", event_types=("outcome",))
    )
    assert len(rows) == 1
    assert rows[0].payload.get("order_id") == "ord-pew1-1"
    assert rows[0].payload.get("intent_id") == intent.intent_id
    assert ledger.has_stage("pew1-once", "OUTCOME")


@pytest.mark.asyncio
async def test_ensure_outcome_idempotent_by_correlation_and_order_id(tmp_path):
    from sigforge.application.outcome import (
        EnsureOutcomeStatus,
        ensure_outcome_published,
    )

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = DecisionLedger(tmp_path / "ledger.db")
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    intent = make_intent(correlation_id="pew1-idem")
    order = OrderResult(success=True, order_id="ord-pew1-idem", message="filled")
    first = await ensure_outcome_published(
        bus, "pew1-idem", intent, order, decision_ledger=ledger, event_store=store
    )
    second = await ensure_outcome_published(
        bus, "pew1-idem", intent, order, decision_ledger=ledger, event_store=store
    )

    assert first.status == EnsureOutcomeStatus.PUBLISHED
    assert second.status == EnsureOutcomeStatus.ALREADY_PUBLISHED
    rows = await store.read(
        EventQuery(correlation_id="pew1-idem", event_types=("outcome",))
    )
    assert len(rows) == 1


@pytest.mark.asyncio
async def test_confirm_success_produces_outcome_when_pew_on(tmp_path):
    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = make_ledger(tmp_path)
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    corr = "pew1-confirm"
    intent = make_intent(correlation_id=corr)
    pipe, _ex, _repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    settings = PAPER_SPINE_ON.to_settings()
    settings = settings.model_copy(
        update={
            "event": settings.event.model_copy(
                update={"production_event_wiring_v1": True}
            )
        }
    )
    app = SimpleNamespace(
        bus=bus,
        pipeline=pipe,
        settings=settings,
        decision_ledger=ledger,
        event_store=store,
    )

    proposal = pipe.propose(intent, trace_id=corr)
    assert proposal.approval is not None

    order = await confirm_and_ensure_outcome(
        app, proposal.approval.approval_id, trace_id=corr
    )
    assert order.success is True

    rows = await store.read(
        EventQuery(correlation_id=corr, event_types=("outcome",))
    )
    assert len(rows) == 1
    assert rows[0].payload.get("order_id") == order.order_id
    assert ledger.has_stage(corr, "OUTCOME")


@pytest.mark.asyncio
async def test_confirm_records_post_trade_closure_exactly_once(tmp_path):
    """The canonical confirm entry closes the round trip; a repeat cannot double-write."""
    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome
    from sigforge.application.post_trade_closure import record_post_trade_closure
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = make_ledger(tmp_path)
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")

    corr = "pew1-closure"
    intent = make_intent(correlation_id=corr)
    pipe, _ex, _repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    app = SimpleNamespace(
        bus=bus,
        pipeline=pipe,
        settings=PAPER_SPINE_ON.to_settings(),
        decision_ledger=ledger,
        evaluation_ledger=evaluation,
        data_dir=tmp_path,
    )

    proposal = pipe.propose(intent, trace_id=corr)
    assert proposal.approval is not None
    order = await confirm_and_ensure_outcome(
        app, proposal.approval.approval_id, trace_id=corr
    )
    assert order.success is True

    reconciliation = [
        row for row in ledger.get_chain(corr) if row["stage"] == "RECONCILIATION"
    ]
    assert len(reconciliation) == 1
    assert reconciliation[0]["payload"]["order_id"] == order.order_id

    evaluations = [
        row for row in evaluation.by_kind("strategy_outcome") if row["trace_id"] == corr
    ]
    assert len(evaluations) == 1

    repeat = record_post_trade_closure(
        app,
        correlation_id=corr,
        intent=intent,
        order=order,
        evaluation_ledger=evaluation,
    )
    assert repeat["status"] == "ALREADY_RECORDED"
    assert len(evaluation.by_kind("strategy_outcome")) == 1


@pytest.mark.asyncio
async def test_reject_does_not_produce_outcome(tmp_path):
    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = make_ledger(tmp_path)

    corr = "pew1-reject"
    intent = make_intent(correlation_id=corr)
    pipe, _ex, _repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    settings = PAPER_SPINE_ON.to_settings()
    settings = settings.model_copy(
        update={
            "event": settings.event.model_copy(
                update={"production_event_wiring_v1": True}
            )
        }
    )
    app = SimpleNamespace(
        bus=bus,
        pipeline=pipe,
        settings=settings,
        decision_ledger=ledger,
        event_store=store,
    )

    proposal = pipe.propose(intent, trace_id=corr)
    assert proposal.approval is not None
    pipe.reject(proposal.approval.approval_id, reason="pew1-reject-test", trace_id=corr)

    rows = await store.read(
        EventQuery(correlation_id=corr, event_types=("outcome", "outcome_recorded"))
    )
    assert rows == []
    assert not ledger.has_stage(corr, "OUTCOME")

    # confirm helper must not invent Outcome after reject (approval gone).
    # WP-03: terminal approvals return already_processed (success=False)
    # instead of raising; outcome must still never be published.
    order = await confirm_and_ensure_outcome(
        app, proposal.approval.approval_id, trace_id=corr
    )
    assert order.success is False
    rows_after = await store.read(
        EventQuery(correlation_id=corr, event_types=("outcome",))
    )
    assert rows_after == []


def test_pipeline_source_has_no_outcome_publish():
    pipeline_path = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "sigforge"
        / "layer5_execution"
        / "pipeline.py"
    )
    source = pipeline_path.read_text(encoding="utf-8")
    tree = ast.parse(source)
    forbidden = {"OUTCOME", "OUTCOME_RECORDED", "outcome", "outcome_recorded"}
    for node in ast.walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if node.value in forbidden:
                pytest.fail(
                    f"pipeline.py must not reference Outcome event type {node.value!r}"
                )
        if isinstance(node, ast.Attribute) and node.attr in {
            "OUTCOME",
            "OUTCOME_RECORDED",
        }:
            pytest.fail(f"pipeline.py must not reference EventType.{node.attr}")
    assert "ensure_outcome_published" not in source
    assert "publish_outcome" not in source


def test_pew_v1_still_defaults_off():
    assert EventSettings().production_event_wiring_v1 is False
    assert SigForgeSettings().event.production_event_wiring_v1 is False


@pytest.mark.asyncio
async def test_confirm_pew_off_does_not_force_outcome(tmp_path):
    """pew_v1 OFF: confirm helper executes but does not publish Outcome (legacy gap)."""
    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = make_ledger(tmp_path)
    corr = "pew1-flag-off"
    intent = make_intent(correlation_id=corr)
    pipe, _ex, _repo = make_pipeline(
        tmp_path,
        profile=PAPER_SPINE_ON,
        ledger=ledger,
        with_ledger_projector=True,
    )
    # Profile A harness may enable pew_v1; this case forces OFF (legacy confirm gap).
    settings = PAPER_SPINE_ON.to_settings().model_copy(
        update={
            "event": PAPER_SPINE_ON.to_settings().event.model_copy(
                update={"production_event_wiring_v1": False}
            )
        }
    )
    assert settings.event.production_event_wiring_v1 is False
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
        EventQuery(correlation_id=corr, event_types=("outcome",))
    )
    assert rows == []
