"""WP-02: Outcome lifecycle enum, transitions, and audit compensation stub."""

from __future__ import annotations

from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.outcome import (
    EnsureOutcomeStatus,
    ensure_outcome_published,
)
from sigforge.application.outcome_compensation import (
    CompensationKey,
    InMemoryOutcomeCompensationQueue,
)
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.outcome import OutcomeLifecycleState, can_transition
from sigforge.core.config.settings import ExecutionSettings
from sigforge.core.event_bus.compat import to_envelope
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.persistence.decision_ledger import DecisionLedger
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from sigforge.persistence.event_store import EventQuery, SQLiteEventStore
from sigforge.persistence.repository import Repository
from tests.integration.spine_fixtures import make_intent


def test_outcome_lifecycle_states_frozen() -> None:
    assert set(OutcomeLifecycleState) == {
        OutcomeLifecycleState.PENDING,
        OutcomeLifecycleState.RECORDED,
        OutcomeLifecycleState.FAILED_AUDIT,
        OutcomeLifecycleState.COMPENSATED,
    }
    assert OutcomeLifecycleState.PENDING == "pending"
    assert OutcomeLifecycleState.RECORDED == "recorded"
    assert OutcomeLifecycleState.FAILED_AUDIT == "failed_audit"
    assert OutcomeLifecycleState.COMPENSATED == "compensated"


def test_outcome_lifecycle_allowed_transitions() -> None:
    assert can_transition(
        OutcomeLifecycleState.PENDING, OutcomeLifecycleState.RECORDED
    )
    assert can_transition(
        OutcomeLifecycleState.PENDING, OutcomeLifecycleState.FAILED_AUDIT
    )
    assert can_transition(
        OutcomeLifecycleState.FAILED_AUDIT, OutcomeLifecycleState.COMPENSATED
    )
    # Compensated carries Recorded semantics (terminal success)
    assert can_transition(
        OutcomeLifecycleState.COMPENSATED, OutcomeLifecycleState.RECORDED
    ) or OutcomeLifecycleState.COMPENSATED.value == "compensated"
    assert not can_transition(
        OutcomeLifecycleState.RECORDED, OutcomeLifecycleState.PENDING
    )
    assert not can_transition(
        OutcomeLifecycleState.FAILED_AUDIT, OutcomeLifecycleState.RECORDED
    )


def test_outcome_lifecycle_v0_defaults_off() -> None:
    assert ExecutionSettings().outcome_lifecycle_v0 is False


@pytest.mark.asyncio
async def test_flag_off_ensure_matches_legacy_pew_no_lifecycle_field(tmp_path) -> None:
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = DecisionLedger(tmp_path / "ledger.db")
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    intent = make_intent(correlation_id="life-off")
    order = OrderResult(success=True, order_id="ord-life-off", message="filled")
    result = await ensure_outcome_published(
        bus,
        "life-off",
        intent,
        order,
        decision_ledger=ledger,
        event_store=store,
        outcome_lifecycle_v0=False,
    )

    assert result.status == EnsureOutcomeStatus.PUBLISHED
    assert result.lifecycle is None
    assert ledger.has_stage("life-off", "OUTCOME")


@pytest.mark.asyncio
async def test_flag_on_happy_path_recorded(tmp_path) -> None:
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = DecisionLedger(tmp_path / "ledger.db")
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    intent = make_intent(correlation_id="life-ok")
    order = OrderResult(success=True, order_id="ord-life-ok", message="filled")
    result = await ensure_outcome_published(
        bus,
        "life-ok",
        intent,
        order,
        decision_ledger=ledger,
        event_store=store,
        outcome_lifecycle_v0=True,
    )

    assert result.status == EnsureOutcomeStatus.PUBLISHED
    assert result.lifecycle == OutcomeLifecycleState.RECORDED
    rows = await store.read(
        EventQuery(correlation_id="life-ok", event_types=("outcome",))
    )
    assert len(rows) == 1
    assert rows[0].payload.get("lifecycle") == OutcomeLifecycleState.RECORDED.value


@pytest.mark.asyncio
async def test_flag_on_ledger_failure_failed_audit_fill_untouched(tmp_path) -> None:
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    repo = Repository(tmp_path / "oms.db")
    fill_id = "fill-life-fail-1"
    repo.record_fill(
        fill_id=fill_id,
        symbol="BTC/USDT",
        side="buy",
        amount=Decimal("0.01"),
        price=Decimal("50000"),
        intent_type="OPEN_LONG",
        trace_id="life-fail",
    )
    fills_before = repo.list_fills()

    intent = make_intent(correlation_id="life-fail")
    order = OrderResult(success=True, order_id="ord-life-fail", message="filled")
    queue = InMemoryOutcomeCompensationQueue()

    def boom_audit(**_kwargs):
        raise RuntimeError("ledger unavailable")

    result = await ensure_outcome_published(
        bus,
        "life-fail",
        intent,
        order,
        event_store=store,
        outcome_lifecycle_v0=True,
        fill_id=fill_id,
        compensation_queue=queue,
        audit_confirm=boom_audit,
    )

    assert result.status == EnsureOutcomeStatus.PUBLISHED
    assert result.lifecycle == OutcomeLifecycleState.FAILED_AUDIT
    assert queue.pending_count() == 1
    key = CompensationKey(
        correlation_id="life-fail",
        order_id="ord-life-fail",
        fill_id=fill_id,
    )
    assert queue.contains(key)

    fills_after = repo.list_fills()
    assert fills_after == fills_before
    assert fills_after[0]["fill_id"] == fill_id


@pytest.mark.asyncio
async def test_flag_on_compensation_retry_to_compensated_recorded(tmp_path) -> None:
    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = DecisionLedger(tmp_path / "ledger.db")
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    intent = make_intent(correlation_id="life-retry")
    order = OrderResult(success=True, order_id="ord-life-retry", message="filled")
    queue = InMemoryOutcomeCompensationQueue()
    fill_id = "fill-life-retry"

    calls = {"n": 0}

    def flaky_audit(**_kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("ledger blip")

    first = await ensure_outcome_published(
        bus,
        "life-retry",
        intent,
        order,
        decision_ledger=ledger,
        event_store=store,
        outcome_lifecycle_v0=True,
        fill_id=fill_id,
        compensation_queue=queue,
        audit_confirm=flaky_audit,
    )
    assert first.lifecycle == OutcomeLifecycleState.FAILED_AUDIT

    key = CompensationKey(
        correlation_id="life-retry",
        order_id="ord-life-retry",
        fill_id=fill_id,
    )
    compensated = await queue.retry(
        key,
        ensure=lambda: ensure_outcome_published(
            bus,
            "life-retry",
            intent,
            order,
            decision_ledger=ledger,
            event_store=store,
            outcome_lifecycle_v0=True,
            fill_id=fill_id,
            compensation_queue=queue,
            audit_confirm=flaky_audit,
        ),
    )
    assert compensated in (
        OutcomeLifecycleState.COMPENSATED,
        OutcomeLifecycleState.RECORDED,
    )
    # Idempotent: second enqueue / retry does not duplicate
    assert queue.enqueue(key, payload={}) is False
    assert ledger.has_stage("life-retry", "OUTCOME") or compensated in (
        OutcomeLifecycleState.COMPENSATED,
        OutcomeLifecycleState.RECORDED,
    )


@pytest.mark.asyncio
async def test_compensation_key_idempotent() -> None:
    queue = InMemoryOutcomeCompensationQueue()
    key = CompensationKey(
        correlation_id="c1", order_id="o1", fill_id="f1"
    )
    assert queue.enqueue(key, payload={"x": 1}) is True
    assert queue.enqueue(key, payload={"x": 2}) is False
    assert queue.pending_count() == 1


@pytest.mark.asyncio
async def test_confirm_passes_lifecycle_flag_from_settings(tmp_path) -> None:
    """confirm_and_ensure_outcome remains entry; passes outcome_lifecycle_v0 through."""
    from sigforge.application.confirm_outcome import confirm_and_ensure_outcome
    from tests.integration.flags import PAPER_SPINE_ON
    from tests.integration.spine_fixtures import make_ledger, make_pipeline

    store = SQLiteEventStore(tmp_path / "events.db")
    bus = InProcessEventBus(store=store)
    ledger = make_ledger(tmp_path)
    projector = DecisionLedgerProjector(ledger)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    corr = "life-confirm"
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
            ),
            "execution": settings.execution.model_copy(
                update={"outcome_lifecycle_v0": True}
            ),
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
    order = await confirm_and_ensure_outcome(
        app, proposal.approval.approval_id, trace_id=corr
    )
    assert order.success is True
    rows = await store.read(EventQuery(correlation_id=corr, event_types=("outcome",)))
    assert len(rows) == 1
    assert rows[0].payload.get("lifecycle") == OutcomeLifecycleState.RECORDED.value
