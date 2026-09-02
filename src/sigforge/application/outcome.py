"""Outcome helpers — Application/Control plane publish (PEW-1).

Pipeline/OMS must never call ensure_outcome_published.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Any, Callable, Protocol

from sigforge.application.outcome_compensation import CompensationKey
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.outcome_lifecycle import OutcomeLifecycleState
from sigforge.core.events.base import Event
from sigforge.core.events.catalog import EventType
from sigforge.layer7_evolution.schema import TradeOutcome


class EnsureOutcomeStatus(str, Enum):
    PUBLISHED = "published"
    ALREADY_PUBLISHED = "already_published"
    SKIPPED = "skipped"


@dataclass(frozen=True, slots=True)
class EnsureOutcomeResult:
    status: EnsureOutcomeStatus
    lifecycle: OutcomeLifecycleState | None = None


class _BusLike(Protocol):
    async def publish(self, event: Any) -> None: ...


class _LedgerLike(Protocol):
    def get_chain(self, correlation_id: str) -> list[dict]: ...


class _StoreLike(Protocol):
    async def read(self, query: Any) -> list[Any]: ...


class _CompensationQueueLike(Protocol):
    def enqueue(self, key: CompensationKey, *, payload: dict[str, Any]) -> bool: ...


AuditConfirmFn = Callable[..., None]


def intent_side(intent: TradeIntent) -> str:
    if intent.intent_type in (IntentType.OPEN_SHORT,):
        return "short"
    return "long"


def build_outcome(
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
) -> TradeOutcome:
    return TradeOutcome(
        trace_id=trace_id,
        symbol=intent.symbol,
        success=order.success,
        side=intent_side(intent),
        # T1-PnL: legacy TradeOutcome schema requires float; fabrication is
        # removed at the OUTCOME evidence boundary (writer clears pnl_pct to
        # None + marks pnl_status=UNKNOWN until canonical PnLRecord exists).
        pnl_pct=0.0,
        agent_votes=intent.agent_votes,
        regime=regime,
        regime_probability=regime_probability,
        message=order.message,
    )


def _outcome_payload(
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
    lifecycle: OutcomeLifecycleState | None = None,
) -> dict[str, Any]:
    """Bus payload: TradeOutcome fields + correlation/intent/order ids for PEW-1 idempotency."""
    payload = build_outcome(
        trace_id, intent, order, regime=regime, regime_probability=regime_probability
    ).model_dump(mode="json")
    payload["correlation_id"] = trace_id
    payload["intent_id"] = intent.intent_id
    if order.order_id is not None:
        payload["order_id"] = order.order_id
    if lifecycle is not None:
        payload["lifecycle"] = lifecycle.value
    return payload


def _ledger_has_outcome(
    ledger: _LedgerLike,
    correlation_id: str,
    order_id: str,
) -> bool:
    for row in ledger.get_chain(correlation_id):
        if row.get("stage") != "OUTCOME":
            continue
        payload = row.get("payload") or {}
        if payload.get("order_id") == order_id:
            return True
    return False


async def _store_has_outcome(
    store: _StoreLike,
    correlation_id: str,
    order_id: str,
) -> bool:
    from sigforge.persistence.event_store import EventQuery

    rows = await store.read(
        EventQuery(
            correlation_id=correlation_id,
            event_types=("outcome", "outcome_recorded"),
        )
    )
    for row in rows:
        if (row.payload or {}).get("order_id") == order_id:
            return True
    return False


def _default_audit_confirm(
    *,
    decision_ledger: _LedgerLike | None,
    correlation_id: str,
    order_id: str | None,
    payload: dict[str, Any],
) -> None:
    """Confirm audit projection exists; append OUTCOME row when ledger present but missing."""
    if decision_ledger is None:
        return
    if order_id and _ledger_has_outcome(decision_ledger, correlation_id, order_id):
        return
    append = getattr(decision_ledger, "append", None)
    if append is None:
        if order_id and not _ledger_has_outcome(
            decision_ledger, correlation_id, order_id
        ):
            raise RuntimeError("outcome audit missing and ledger has no append")
        return
    append(
        correlation_id=correlation_id,
        stage="OUTCOME",
        payload=payload,
        ref_id=order_id,
    )


async def _publish_outcome_events(
    bus: _BusLike,
    *,
    trace_id: str,
    source: str,
    payload: dict[str, Any],
    event_envelope_v2: bool,
) -> None:
    await bus.publish(
        Event(
            event_type=EventType.OUTCOME,
            trace_id=trace_id,
            source=source,
            payload=payload,
        )
    )
    if event_envelope_v2:
        await bus.publish(
            Event(
                event_type=EventType.OUTCOME_RECORDED,
                trace_id=trace_id,
                source=source,
                payload=payload,
            )
        )


def _run_audit_confirm(
    *,
    audit_confirm: AuditConfirmFn | None,
    decision_ledger: _LedgerLike | None,
    correlation_id: str,
    order_id: str | None,
    payload: dict[str, Any],
    fill_id: str | None,
) -> None:
    if audit_confirm is not None:
        audit_confirm(
            decision_ledger=decision_ledger,
            correlation_id=correlation_id,
            order_id=order_id,
            payload=payload,
            fill_id=fill_id,
        )
        return
    _default_audit_confirm(
        decision_ledger=decision_ledger,
        correlation_id=correlation_id,
        order_id=order_id,
        payload=payload,
    )


async def ensure_outcome_published(
    bus: _BusLike,
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
    event_envelope_v2: bool = False,
    decision_ledger: _LedgerLike | None = None,
    event_store: _StoreLike | None = None,
    source: str = "layer5_execution.outcome",
    outcome_lifecycle_v0: bool = False,
    fill_id: str | None = None,
    compensation_queue: _CompensationQueueLike | None = None,
    audit_confirm: AuditConfirmFn | None = None,
) -> EnsureOutcomeResult:
    """Publish OUTCOME once per (correlation_id, order_id) when ledger/store given.

    When outcome_lifecycle_v0 is False, behavior matches PEW-1 (no lifecycle field).
    When True, tracks Pending → Recorded | FailedAudit and enqueues compensation on audit failure.
    Does not create, delete, or roll back Fills.
    """
    if not order.success:
        return EnsureOutcomeResult(status=EnsureOutcomeStatus.SKIPPED)

    order_id = order.order_id

    # --- Legacy PEW-1 path (flag OFF) ---
    if not outcome_lifecycle_v0:
        if order_id and (decision_ledger is not None or event_store is not None):
            if decision_ledger is not None and _ledger_has_outcome(
                decision_ledger, trace_id, order_id
            ):
                return EnsureOutcomeResult(status=EnsureOutcomeStatus.ALREADY_PUBLISHED)
            if event_store is not None and await _store_has_outcome(
                event_store, trace_id, order_id
            ):
                return EnsureOutcomeResult(status=EnsureOutcomeStatus.ALREADY_PUBLISHED)

        payload = _outcome_payload(
            trace_id, intent, order, regime=regime, regime_probability=regime_probability
        )
        await _publish_outcome_events(
            bus,
            trace_id=trace_id,
            source=source,
            payload=payload,
            event_envelope_v2=event_envelope_v2,
        )
        return EnsureOutcomeResult(status=EnsureOutcomeStatus.PUBLISHED)

    # --- Lifecycle ON (Pending → Recorded | FailedAudit) ---
    store_has = bool(
        order_id
        and event_store is not None
        and await _store_has_outcome(event_store, trace_id, order_id)
    )
    ledger_has = bool(
        order_id
        and decision_ledger is not None
        and _ledger_has_outcome(decision_ledger, trace_id, order_id)
    )
    if store_has and ledger_has and audit_confirm is None:
        return EnsureOutcomeResult(
            status=EnsureOutcomeStatus.ALREADY_PUBLISHED,
            lifecycle=OutcomeLifecycleState.RECORDED,
        )

    # Semantic Pending until audit confirms; payload uses final state at publish time.
    base_payload = _outcome_payload(
        trace_id,
        intent,
        order,
        regime=regime,
        regime_probability=regime_probability,
        lifecycle=OutcomeLifecycleState.PENDING,
    )

    custom_audit = audit_confirm is not None

    # Default path: publish first so projector can write ledger, then confirm.
    if not custom_audit and not store_has:
        recorded_payload = _outcome_payload(
            trace_id,
            intent,
            order,
            regime=regime,
            regime_probability=regime_probability,
            lifecycle=OutcomeLifecycleState.RECORDED,
        )
        await _publish_outcome_events(
            bus,
            trace_id=trace_id,
            source=source,
            payload=recorded_payload,
            event_envelope_v2=event_envelope_v2,
        )
        try:
            _run_audit_confirm(
                audit_confirm=None,
                decision_ledger=decision_ledger,
                correlation_id=trace_id,
                order_id=order_id,
                payload=recorded_payload,
                fill_id=fill_id,
            )
        except Exception:
            if compensation_queue is not None:
                compensation_queue.enqueue(
                    CompensationKey(
                        correlation_id=trace_id,
                        order_id=order_id,
                        fill_id=fill_id,
                    ),
                    payload=recorded_payload,
                )
            return EnsureOutcomeResult(
                status=EnsureOutcomeStatus.PUBLISHED,
                lifecycle=OutcomeLifecycleState.FAILED_AUDIT,
            )
        return EnsureOutcomeResult(
            status=EnsureOutcomeStatus.PUBLISHED,
            lifecycle=OutcomeLifecycleState.RECORDED,
        )

    # Custom audit (tests / injected sink): confirm before publish on first attempt.
    try:
        _run_audit_confirm(
            audit_confirm=audit_confirm,
            decision_ledger=decision_ledger,
            correlation_id=trace_id,
            order_id=order_id,
            payload=base_payload,
            fill_id=fill_id,
        )
    except Exception:
        failed_payload = _outcome_payload(
            trace_id,
            intent,
            order,
            regime=regime,
            regime_probability=regime_probability,
            lifecycle=OutcomeLifecycleState.FAILED_AUDIT,
        )
        if not store_has:
            await _publish_outcome_events(
                bus,
                trace_id=trace_id,
                source=source,
                payload=failed_payload,
                event_envelope_v2=event_envelope_v2,
            )
        if compensation_queue is not None:
            compensation_queue.enqueue(
                CompensationKey(
                    correlation_id=trace_id,
                    order_id=order_id,
                    fill_id=fill_id,
                ),
                payload=failed_payload,
            )
        return EnsureOutcomeResult(
            status=EnsureOutcomeStatus.PUBLISHED,
            lifecycle=OutcomeLifecycleState.FAILED_AUDIT,
        )

    recorded_payload = _outcome_payload(
        trace_id,
        intent,
        order,
        regime=regime,
        regime_probability=regime_probability,
        lifecycle=OutcomeLifecycleState.RECORDED,
    )
    if not store_has:
        await _publish_outcome_events(
            bus,
            trace_id=trace_id,
            source=source,
            payload=recorded_payload,
            event_envelope_v2=event_envelope_v2,
        )
    return EnsureOutcomeResult(
        status=EnsureOutcomeStatus.PUBLISHED,
        lifecycle=OutcomeLifecycleState.RECORDED,
    )


async def publish_outcome(
    bus,
    trace_id: str,
    intent: TradeIntent,
    order: OrderResult,
    *,
    regime: str = "",
    event_envelope_v2: bool = False,
) -> None:
    """Legacy wrapper — delegates to ensure without idempotency sources."""
    await ensure_outcome_published(
        bus,
        trace_id,
        intent,
        order,
        regime=regime,
        event_envelope_v2=event_envelope_v2,
    )
