"""Canonical submission seam: intent -> decision/intent admission -> execution authority -> OMS boundary.

Single canonical orchestration of already-governed steps; no new rule:

1. ``gate.validate`` — canonical intent gate admission over the decision→intent adapter reverse resolver
   (canonical source, provenance, production authorization linkage, intent identity).
2. ``ledger.reserve`` — claim the attempt ordinal (RESERVED does NOT
   consume; a second submit for a consumed authorization fails here).
3. ``authority.propose`` + ``authority.confirm_and_execute`` — execution authority
   production ingress delegating to the injected pipeline, whose terminal
   OMS boundary is ``OrderManagementSystem.execute_intent``.
4. ``ledger.mark`` — SUBMITTED on venue acceptance, ABORTED otherwise
   (both consume the single attempt, so retry without a fresh human
   authorization is impossible by construction).

The pipeline is injected: tests use a fake, production wiring passes the
real execution authority. Nothing here touches the Frozen Zone, the venue, or
any execution semantic. No real Binance order is possible from this
module alone.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sigforge.application.production_execution_attempt_ledger import (
    STATE_ABORTED,
    STATE_SUBMITTED,
)


class CanonicalSubmissionError(RuntimeError):
    """The canonical submission seam refused or failed fail-closed."""


@dataclass(frozen=True)
class SubmissionResult:
    attempt_id: str
    attempt_ordinal: int
    order_ok: bool
    message: str
    exchange_order_id: str = ""


def _approval_id(proposal: Any) -> str:
    approval = getattr(proposal, "approval", None)
    candidate = getattr(approval, "approval_id", None)
    if not candidate:
        candidate = getattr(proposal, "approval_id", None)
    text = str(candidate or "").strip()
    if not text:
        raise CanonicalSubmissionError("SUBMISSION_APPROVAL_MISSING")
    return text


def submit_canonical_intent(
    *,
    intent,
    gate: Any,
    authority: Any,
    ledger: Any,
    attempt_cap: int,
    now: datetime | None = None,
) -> SubmissionResult:
    """Submit one canonical TradeIntent through the decision/intent/execution admission chain to the OMS boundary."""
    if intent is None:
        raise CanonicalSubmissionError("SUBMISSION_INTENT_MISSING")
    if gate is None or authority is None or ledger is None:
        raise CanonicalSubmissionError("SUBMISSION_SEAM_INCOMPLETE")
    authorization_id = str(getattr(intent, "authorization_id", "") or "")
    provenance = getattr(intent, "decision_provenance", None)
    strategy_decision_id = str(getattr(provenance, "strategy_decision_id", "") or "")

    # Decision→intent adapter / intent gate first: nothing is reserved and nothing executes on rejection.
    try:
        gate.validate(intent)
    except Exception as exc:  # noqa: BLE001 - gate refusal is fail-closed
        raise CanonicalSubmissionError(f"SUBMISSION_GATE_REJECTED:{exc}") from exc

    try:
        attempt = ledger.reserve(
            authorization_id=authorization_id,
            strategy_decision_id=strategy_decision_id,
            attempt_cap=int(attempt_cap),
            trade_intent_id=str(getattr(intent, "intent_id", "") or ""),
            now=now,
        )
    except Exception as exc:  # noqa: BLE001 - exhausted/ambiguous fails closed
        raise CanonicalSubmissionError(f"SUBMISSION_ATTEMPT_UNAVAILABLE:{exc}") from exc

    try:
        proposal = authority.propose(intent)
        result = authority.confirm_and_execute(_approval_id(proposal))
    except Exception as exc:  # noqa: BLE001 - execution error consumes the attempt
        try:
            ledger.mark(attempt.attempt_id, STATE_ABORTED, reason=str(exc), now=now)
        except Exception:  # noqa: BLE001 - original failure dominates
            pass
        raise CanonicalSubmissionError(f"SUBMISSION_EXECUTION_FAILED:{exc}") from exc

    ok = bool(getattr(result, "success", False))
    message = str(getattr(result, "message", "") or "")
    exchange_order_id = str(getattr(result, "exchange_order_id", "") or "")
    try:
        ledger.mark(
            attempt.attempt_id,
            STATE_SUBMITTED if ok else STATE_ABORTED,
            exchange_order_id=exchange_order_id,
            reason="" if ok else message,
            now=now,
        )
    except Exception as exc:  # noqa: BLE001 - ledger failure fails closed
        raise CanonicalSubmissionError(f"SUBMISSION_LEDGER_FAILED:{exc}") from exc
    return SubmissionResult(
        attempt_id=attempt.attempt_id,
        attempt_ordinal=int(attempt.attempt_ordinal),
        order_ok=ok,
        message=message,
        exchange_order_id=exchange_order_id,
    )

