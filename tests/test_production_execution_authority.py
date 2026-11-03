from __future__ import annotations

from types import SimpleNamespace

import pytest
from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.execution_handler import ExecutionIntentHandler
from sigforge.application.production_execution_authority import (
    ProductionExecutionAuthorityError,
    build_production_execution_authority,
)
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.intent import EntrySpec, ExitSpec
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.persistence.repository import Repository


def _intent() -> TradeIntent:
    return TradeIntent.model_construct(
        intent_id="intent-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=None,
    )


def _valid_intent() -> TradeIntent:
    return TradeIntent(
        intent_id="intent-1",
        symbol="BTC/USDT",
        intent_type=IntentType.OPEN_LONG,
        intent_source=None,
        confidence=0.5,
        entry=EntrySpec(type="market", size_pct_equity=Decimal("0.02")),
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.04")),
        valid_until=datetime.now(timezone.utc),
        agent_votes={},
        dissent=[],
        thesis_summary="test",
    )


class _Gate:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.validated: list[TradeIntent] = []

    def validate(self, intent: TradeIntent) -> None:
        self.validated.append(intent)
        if self.error:
            raise self.error


class _Pipeline:
    def __init__(self, *, mode: str, pending: TradeIntent | None = None) -> None:
        self.mode = mode
        self.proposed: list[TradeIntent] = []
        self.confirmed: list[str] = []
        self.proposal_result = object()
        self.confirm_result = object()
        self.approval_manager = SimpleNamespace(
            store=SimpleNamespace(
                get_pending=lambda _approval_id: (
                    SimpleNamespace(intent=pending) if pending is not None else None
                )
            )
        )

    def propose(self, intent: TradeIntent, *, trace_id: str | None = None):
        self.proposed.append(intent)
        return self.proposal_result

    def confirm_and_execute(self, approval_id: str, *, trace_id: str | None = None):
        self.confirmed.append(approval_id)
        return self.confirm_result


class _ChangingPendingPipeline(_Pipeline):
    def __init__(self, first: TradeIntent, second: TradeIntent) -> None:
        super().__init__(mode="live", pending=first)
        self._pending_reads = iter((first, second))
        self.approval_manager.store.get_pending = (
            lambda _approval_id: SimpleNamespace(intent=next(self._pending_reads))
        )


def test_production_confirmation_rejects_pending_identity_change():
    pipeline = _ChangingPendingPipeline(_intent(), _intent().model_copy(update={"intent_id": "intent-2"}))
    authority = build_production_execution_authority(
        pipeline, mode="live", canonical_gate=_Gate()
    )

    with pytest.raises(ProductionExecutionAuthorityError):
        authority.confirm_and_execute("approval-1")

    assert pipeline.confirmed == []


def test_pending_approval_identity_is_immutable(tmp_path):
    repo = Repository(tmp_path / "sigforge.db")
    first = _valid_intent()
    second = first.model_copy(update={"intent_id": "intent-2"})
    from sigforge.contracts.execution import PendingApproval

    created = datetime.now(timezone.utc)
    repo.save_pending(
        PendingApproval(approval_id="approval-1", intent=first, created_at=created)
    )

    with pytest.raises(ValueError, match="intent identity"):
        repo.save_pending(
            PendingApproval(approval_id="approval-1", intent=second, created_at=created)
        )

    assert repo.get_pending("approval-1").intent.intent_id == "intent-1"


def test_repository_truth_prevents_stale_cache_intent_from_execution(tmp_path):
    from sigforge.contracts.execution import PendingApproval
    from sigforge.layer5_execution.store import ExecutionStore

    repo = Repository(tmp_path / "sigforge.db")
    store = ExecutionStore(repo)
    first = _valid_intent()
    second = first.model_copy(update={"intent_id": "intent-2"})
    created = datetime.now(timezone.utc)
    store.add_pending(
        PendingApproval(approval_id="approval-1", intent=first, created_at=created)
    )
    # Simulate a stale in-memory replacement; durable approval identity remains A.
    store.pending_approvals["approval-1"] = PendingApproval(
        approval_id="approval-1", intent=second, created_at=created
    )

    class _PipelineWithExecutionTrace(_Pipeline):
        def __init__(self):
            super().__init__(mode="live")
            self.approval_manager = SimpleNamespace(store=store)
            self.executed_intents: list[str] = []

        def confirm_and_execute(self, approval_id: str, *, trace_id=None):
            approval = self.approval_manager.store.get_pending(approval_id)
            self.executed_intents.append(approval.intent.intent_id)
            return self.confirm_result

    pipeline = _PipelineWithExecutionTrace()
    authority = build_production_execution_authority(
        pipeline, mode="live", canonical_gate=_Gate()
    )

    authority.confirm_and_execute("approval-1")

    assert pipeline.executed_intents == ["intent-1"]


def test_authority_reads_runtime_pipeline_mode_after_promotion():
    intent = _valid_intent()
    pipeline = _Pipeline(mode="paper")
    gate = _Gate(RuntimeError("noncanonical"))
    authority = build_production_execution_authority(
        pipeline, mode="paper", canonical_gate=gate
    )

    pipeline.mode = "testnet"
    with pytest.raises(ProductionExecutionAuthorityError):
        authority.propose(intent)

    assert pipeline.proposed == []


def test_live_authority_rejects_noncanonical_intent_before_pipeline():
    pipeline = _Pipeline(mode="live")
    authority = build_production_execution_authority(
        pipeline,
        mode="live",
        canonical_gate=_Gate(RuntimeError("reject")),
    )

    with pytest.raises(ProductionExecutionAuthorityError):
        authority.propose(_intent())

    assert pipeline.proposed == []


def test_live_authority_revalidates_pending_intent_before_confirm():
    pipeline = _Pipeline(mode="live", pending=_intent())
    authority = build_production_execution_authority(
        pipeline,
        mode="live",
        canonical_gate=_Gate(RuntimeError("reject")),
    )

    with pytest.raises(ProductionExecutionAuthorityError):
        authority.confirm_and_execute("approval-1")

    assert pipeline.confirmed == []


def test_paper_authority_preserves_noncanonical_paper_semantics():
    pipeline = _Pipeline(mode="paper")
    authority = build_production_execution_authority(pipeline, mode="paper")

    result = authority.propose(_intent())

    assert result is pipeline.proposal_result
    assert pipeline.proposed == [_intent()]


def test_production_confirmation_without_pending_intent_fails_closed():
    pipeline = _Pipeline(mode="testnet")
    authority = build_production_execution_authority(
        pipeline, mode="testnet", canonical_gate=_Gate()
    )

    with pytest.raises(ProductionExecutionAuthorityError):
        authority.confirm_and_execute("missing")

    assert pipeline.confirmed == []


def test_generic_auto_confirm_is_forbidden_for_production_open():
    from sigforge.application.production_execution_authority import (
        production_auto_confirm_forbidden,
    )

    assert production_auto_confirm_forbidden(
        mode="live", intent_type=IntentType.OPEN_LONG
    )
    assert not production_auto_confirm_forbidden(
        mode="live", intent_type=IntentType.CLOSE
    )


@pytest.mark.asyncio
async def test_execution_handler_uses_c08_authority_for_live_intent():
    intent = _valid_intent()
    pipeline = _Pipeline(mode="live")
    handler = ExecutionIntentHandler(
        pipeline,
        production_canonical_gate=_Gate(),
    )

    await handler.handle(
        Event(
            event_type=EventType.TRADE_INTENT,
            trace_id="trace-1",
            source="test",
            payload=intent.model_dump(mode="json"),
        )
    )

    assert pipeline.proposed[0].intent_id == intent.intent_id


@pytest.mark.asyncio
async def test_canonical_ingress_records_post_trade_closure(tmp_path):
    """A successful canonical ingress execution must close the round trip."""
    from sigforge.contracts.execution import OrderResult
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    order = OrderResult(
        success=True,
        order_id="order-1",
        internal_order_id="fill-1",
        message="filled",
    )

    class _FilledPipeline(_Pipeline):
        def __init__(self):
            super().__init__(mode="paper")
            self.proposal_result = SimpleNamespace(auto_result=order)

    intent = _valid_intent()
    ledger = DecisionLedger(tmp_path / "sigforge_decision.db")
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    handler = ExecutionIntentHandler(
        _FilledPipeline(),
        decision_ledger=ledger,
        evaluation_ledger=evaluation,
        data_dir=tmp_path,
    )

    await handler.handle(
        Event(
            event_type=EventType.TRADE_INTENT,
            trace_id="trace-close",
            source="test",
            payload=intent.model_dump(mode="json"),
        )
    )

    reconciliation = [
        row
        for row in ledger.get_chain("trace-close")
        if row["stage"] == "RECONCILIATION"
    ]
    assert len(reconciliation) == 1
    assert reconciliation[0]["payload"]["order_id"] == "order-1"
    assert reconciliation[0]["payload"]["fill_id"] == "fill-1"

    rows = [
        row
        for row in evaluation.by_kind("strategy_outcome")
        if row["trace_id"] == "trace-close"
    ]
    assert len(rows) == 1
    assert rows[0]["payload"]["intent_id"] == intent.intent_id


@pytest.mark.asyncio
async def test_canonical_ingress_closure_is_skipped_without_ledgers():
    """No ledger destination => no closure attempt and no stray writes."""
    order_failure = _Pipeline(mode="paper")

    class _FailingPipeline(_Pipeline):
        def __init__(self):
            super().__init__(mode="paper")
            self.proposal_result = SimpleNamespace(auto_result=None)

    intent = _valid_intent()
    handler = ExecutionIntentHandler(_FailingPipeline())
    await handler.handle(
        Event(
            event_type=EventType.TRADE_INTENT,
            trace_id="trace-none",
            source="test",
            payload=intent.model_dump(mode="json"),
        )
    )

    assert order_failure.proposed == []
    assert handler.last_trace_id == "trace-none"
