"""Canonical producer for ProductionExecutionAuthorization (human-only).

Semantic source: ``docs/governance/2026-09-26-production-execution-authorization-decision.md``
(D7 §2 items 2, 3, 4, 5, 27).

Writing an authorization IS the human authorization event: the caller must supply
an accountable ``approved_by`` plus an ``approval_provenance`` reference, and the
whole canonical foundation graph (StrategyDecision -> Authority -> Certification
-> Candidate -> StrategyDefinition) is re-validated through the existing decision→intent adapter validators before anything is persisted. There is no default, no
auto-grant, no fixture path and no fallback: a missing or invalid input raises.

This module never executes anything and never touches the Frozen Zone.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.contracts.production_execution_authorization import (
    STATUS_REVOKED,
    VENUE_BINANCE_FUTURES,
    ProductionExecutionAuthorization,
    RiskScope,
)


class ProductionExecutionAuthorizationProducerError(RuntimeError):
    """Fail-closed authorization producer error."""


def _require_text(value: Any, reason: str) -> str:
    text = str(value or "").strip()
    if not text:
        raise ProductionExecutionAuthorizationProducerError(reason)
    return text


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def produce_production_execution_authorization(
    *,
    strategy_decision_id: str,
    approved_by: str,
    approval_provenance: str,
    symbol: str,
    account_scope: str,
    maximum_notional: Decimal | str,
    maximum_capital: Decimal | str,
    risk_scope: RiskScope,
    valid_from: datetime,
    valid_until: datetime,
    store: ProductionExecutionAuthorizationStore,
    strategy_decision_store: Any,
    canonical_adapter: Any,
    attempt_cap: int = 1,
    venue: str = VENUE_BINANCE_FUTURES,
    now: datetime | None = None,
) -> ProductionExecutionAuthorization:
    """Produce and persist ONE human-approved authorization (Model A: 1:1 decision).

    The StrategyDecision, its Production Strategy Authority (must be ACTIVE), its
    CertificationDecision (must be CERTIFIED), the Candidate and the
    CanonicalStrategyDefinition are all re-checked by the existing decision→intent adapter —
    this producer adds no second implementation of any of those rules.
    """

    if store is None:
        raise ProductionExecutionAuthorizationProducerError("AUTHORIZATION_STORE_MISSING")
    approved_by = _require_text(approved_by, "AUTHORIZATION_APPROVED_BY_MISSING")
    approval_provenance = _require_text(
        approval_provenance, "AUTHORIZATION_PROVENANCE_MISSING"
    )
    decision_id = _require_text(strategy_decision_id, "STRATEGY_DECISION_ID_MISSING")
    account_scope = _require_text(account_scope, "AUTHORIZATION_ACCOUNT_SCOPE_MISSING")
    moment = now or _utc_now()
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ProductionExecutionAuthorizationProducerError("AUTHORIZATION_NOW_NAIVE")
    moment = moment.astimezone(timezone.utc)

    try:
        decision = strategy_decision_store.find_by_id(decision_id)
    except Exception as exc:  # noqa: BLE001 - unresolvable decision fails closed
        raise ProductionExecutionAuthorizationProducerError(
            "STRATEGY_DECISION_NOT_FOUND"
        ) from exc
    if str(getattr(decision, "strategy_decision_id", "") or "") != decision_id:
        raise ProductionExecutionAuthorizationProducerError(
            "STRATEGY_DECISION_ID_LOOKUP_MISMATCH"
        )
    if canonical_adapter is None:
        raise ProductionExecutionAuthorizationProducerError("CANONICAL_ADAPTER_MISSING")
    try:
        canonical_adapter._validate_decision(decision, now=moment)
        foundation = canonical_adapter._resolve_foundation(decision)
        definition = canonical_adapter._resolve_definition(decision)
        canonical_adapter._validate_foundation(decision, foundation, definition)
        canonical_symbol = canonical_adapter._resolve_symbol(foundation, definition)
    except Exception as exc:  # noqa: BLE001 - whole-graph revalidation is fail-closed
        raise ProductionExecutionAuthorizationProducerError(
            f"AUTHORIZATION_FOUNDATION_INVALID:{exc}"
        ) from exc
    if str(symbol or "") != str(canonical_symbol):
        raise ProductionExecutionAuthorizationProducerError(
            "AUTHORIZATION_SYMBOL_MISMATCH"
        )

    record = ProductionExecutionAuthorization(
        approved_by=approved_by,
        approved_at_utc=moment,
        provenance=approval_provenance,
        strategy_identity=decision.strategy_identity,
        strategy_version=decision.strategy_version,
        strategy_definition_fingerprint=definition.record_fingerprint,
        strategy_decision_id=decision.strategy_decision_id,
        authority_id=decision.authority_id,
        certification_decision_ref=decision.certification_decision_ref,
        candidate_id=decision.candidate_id,
        symbol=canonical_symbol,
        venue=venue,
        account_scope=account_scope,
        maximum_notional=maximum_notional,
        maximum_capital=maximum_capital,
        risk_scope=risk_scope,
        valid_from=valid_from,
        valid_until=valid_until,
        attempt_cap=int(attempt_cap),
    )
    return store.append(record)


def revoke_production_execution_authorization(
    *,
    authorization_id: str,
    revoked_by: str,
    reason: str,
    store: ProductionExecutionAuthorizationStore,
    now: datetime | None = None,
) -> ProductionExecutionAuthorization:
    """Append a REVOKED superseding record (the original record is never edited)."""

    if store is None:
        raise ProductionExecutionAuthorizationProducerError("AUTHORIZATION_STORE_MISSING")
    revoked_by = _require_text(revoked_by, "AUTHORIZATION_REVOKED_BY_MISSING")
    reason = _require_text(reason, "AUTHORIZATION_REVOCATION_REASON_MISSING")
    moment = now or _utc_now()
    if moment.tzinfo is None or moment.utcoffset() is None:
        raise ProductionExecutionAuthorizationProducerError("AUTHORIZATION_NOW_NAIVE")
    moment = moment.astimezone(timezone.utc)
    try:
        latest = store.latest(_require_text(authorization_id, "AUTHORIZATION_REF_MISSING"))
    except Exception as exc:  # noqa: BLE001 - unresolvable authorization fails closed
        raise ProductionExecutionAuthorizationProducerError(
            "AUTHORIZATION_NOT_FOUND"
        ) from exc
    if latest.status == STATUS_REVOKED:
        return latest
    payload = latest.model_dump(mode="json")
    payload["status"] = STATUS_REVOKED
    payload["revoked_by"] = revoked_by
    payload["revoked_at_utc"] = moment
    payload["revocation_reason"] = reason
    payload["authorization_fingerprint"] = ""
    revoked = ProductionExecutionAuthorization.model_validate(payload)
    return store.append(revoked)


__all__ = [
    "ProductionExecutionAuthorizationProducerError",
    "produce_production_execution_authorization",
    "revoke_production_execution_authorization",
]
