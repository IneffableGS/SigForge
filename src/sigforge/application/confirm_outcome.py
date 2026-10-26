"""Application confirm → Outcome wiring (PEW-1).

Does not live in Pipeline/OMS — callers use this after human/API confirm.
"""

from __future__ import annotations

from typing import Any

from sigforge.application.outcome import ensure_outcome_published
from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import TradeIntent
from sigforge.contracts.intent_source import IntentSource

# Experiment 0 minimum live fix: the generic confirm entry (``sf trade-confirm``)
# must never become a side door for an EXPERIMENTAL round trip. An EXPERIMENTAL
# PendingApproval may only be confirmed by the Experiment 0 operator CLI, which
# re-runs consent + live preflight + the experiment's own admission/guard.
EXPERIMENTAL_CONFIRM_REFUSED = (
    "EXPERIMENTAL intent must be confirmed through the Experiment 0 operator "
    "CLI (python -m sigforge.cli.experiment_operator confirm --approval-id <id> "
    "--consent-real); the generic confirm path is not a legal Experiment 0 "
    "execution entry"
)


def _resolve_pending_intent(pipeline: Any, approval_id: str) -> TradeIntent | None:
    store = getattr(pipeline, "approval_manager", None)
    if store is not None and getattr(store, "store", None) is not None:
        approval = store.store.get_pending(approval_id)
        if approval is not None:
            return approval.intent
    return None


def _pew_v1_on(settings: Any) -> bool:
    return bool(settings and getattr(settings, "event", None)
                and settings.event.production_event_wiring_v1)


async def confirm_and_ensure_outcome(
    app: Any,
    approval_id: str,
    *,
    trace_id: str | None = None,
    regime: str = "",
    regime_probability: dict[str, float] | None = None,
) -> OrderResult:
    """confirm_and_execute; when pew_v1 ON and success, ensure Outcome published."""
    pipeline = app.pipeline
    if pipeline is None:
        raise ValueError("execution pipeline not configured")

    # WP-04: expired/rejected terminal — fail before OrderCommand / Outcome.
    intent = _resolve_pending_intent(pipeline, approval_id)
    if intent is not None and intent.intent_source is IntentSource.EXPERIMENTAL:
        # Fail closed BEFORE any OrderCommand / venue contact.
        return OrderResult(success=False, message=EXPERIMENTAL_CONFIRM_REFUSED)
    if intent is not None:
        from sigforge.application.venue_gate import evaluate_intent_venue_gate

        gate = await evaluate_intent_venue_gate(app, intent, dry_run=False)
        if gate is not None:
            return OrderResult(success=False, message=gate.message)
    from sigforge.application.production_execution_authority import authority_for_app

    order = authority_for_app(app).confirm_and_execute(
        approval_id, trace_id=trace_id
    )

    if not order.success or intent is None:
        return order

    corr = trace_id or getattr(intent, "correlation_id", None) or approval_id
    # Post-trade closure (RECONCILIATION + strategy_outcome) is recorded for
    # every successful confirmed fill, independent of the PEW flag: the
    # evaluation ledger is the canonical EvidencePackage/Certification input.
    # No evaluation destination at all => nothing to close (avoids inventing a
    # relative data/ directory for callers that own neither handle).
    evaluation_ledger = getattr(app, "evaluation_ledger", None)
    if evaluation_ledger is not None or getattr(app, "data_dir", None) is not None:
        record_post_trade_closure(
            app,
            correlation_id=corr,
            intent=intent,
            order=order,
            evaluation_ledger=evaluation_ledger,
        )

    if not _pew_v1_on(getattr(app, "settings", None)):
        return order

    settings = app.settings
    lifecycle_on = bool(
        settings
        and getattr(settings, "execution", None)
        and settings.execution.outcome_lifecycle_v0
    )
    await ensure_outcome_published(
        app.bus,
        corr,
        intent,
        order,
        regime=regime,
        regime_probability=regime_probability,
        event_envelope_v2=bool(settings and settings.event.event_envelope_v2),
        decision_ledger=getattr(app, "decision_ledger", None),
        event_store=getattr(app, "event_store", None),
        outcome_lifecycle_v0=lifecycle_on,
        compensation_queue=getattr(
            getattr(app, "pipeline", None), "compensation_queue", None
        ),
    )
    return order
