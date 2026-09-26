"""D7 — fail-closed verifier for ProductionExecutionAuthorization.

Semantic source: ``docs/governance/2026-09-26-production-execution-authorization-decision.md``
(D7 §2 item 28, §3 scope semantics, §4 expiry, §5 revocation, §6 attempt semantics).

The verifier answers exactly one question: *is this authorization valid for this
specific execution?* It never creates, renews or repairs an authorization, never
falls back to another authorization, and never treats a missing/unreadable value
as approval — every unknown fails closed.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sigforge.contracts.production_execution_authorization import (
    STATE_VALID,
    VENUE_BINANCE_FUTURES,
    ProductionExecutionAuthorization,
    ProductionExecutionAuthorizationError,
    evaluate_authorization_state,
)

REASON_FINGERPRINT_INVALID = "AUTHORIZATION_FINGERPRINT_INVALID"
REASON_STATE_INVALID = "AUTHORIZATION_STATE_INVALID"
REASON_REVOKED = "AUTHORIZATION_REVOKED"
REASON_EXPIRED = "AUTHORIZATION_EXPIRED"
REASON_NOT_YET_EFFECTIVE = "AUTHORIZATION_NOT_YET_EFFECTIVE"
REASON_MISMATCH = "AUTHORIZATION_SCOPE_MISMATCH"
REASON_NOTIONAL_UNVERIFIABLE = "AUTHORIZATION_NOTIONAL_UNVERIFIABLE"


@dataclass(frozen=True)
class AuthorizationExpectation:
    """The execution facts the authorization must cover (exact-match or bound)."""

    strategy_decision_id: str | None = None
    authority_id: str | None = None
    certification_decision_ref: str | None = None
    candidate_id: str | None = None
    strategy_identity: str | None = None
    strategy_version: str | None = None
    strategy_definition_fingerprint: str | None = None
    symbol: str | None = None
    venue: str | None = None
    account_scope: str | None = None
    requested_notional: Decimal | None = None
    requested_capital: Decimal | None = None
    requested_position: Decimal | None = None
    requested_leverage: int | None = None
    requested_loss_usdt: Decimal | None = None
    require_attempt_available: bool = True
    require_notional_bound: bool = False


@dataclass(frozen=True)
class AuthorizationVerdict:
    ok: bool
    state: str = ""
    authorization_id: str = ""
    reasons: tuple[str, ...] = field(default=())

    def to_payload(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "state": self.state,
            "authorization_id": self.authorization_id,
            "reasons": list(self.reasons),
        }


def _decimal(value: Any) -> Decimal:
    if isinstance(value, Decimal):
        return value
    return Decimal(str(value))


def verify_production_execution_authorization(
    record: ProductionExecutionAuthorization | None,
    *,
    expected: AuthorizationExpectation | None = None,
    now: datetime | None = None,
    attempts_consumed: int = 0,
) -> AuthorizationVerdict:
    """Verify one authorization against one execution request (fail-closed)."""

    reasons: list[str] = []
    if record is None:
        return AuthorizationVerdict(ok=False, reasons=("AUTHORIZATION_MISSING",))
    try:
        state = evaluate_authorization_state(record, now)
    except ProductionExecutionAuthorizationError as exc:
        return AuthorizationVerdict(
            ok=False,
            authorization_id=str(getattr(record, "authorization_id", "")),
            reasons=(REASON_FINGERPRINT_INVALID, str(exc)),
        )
    if state != STATE_VALID:
        if state == "REVOKED":
            reasons.append(REASON_REVOKED)
        elif state == "EXPIRED":
            reasons.append(REASON_EXPIRED)
        elif state == "NOT_YET_EFFECTIVE":
            reasons.append(REASON_NOT_YET_EFFECTIVE)
        else:
            reasons.append(REASON_STATE_INVALID)
        return AuthorizationVerdict(
            ok=False,
            state=state,
            authorization_id=record.authorization_id,
            reasons=tuple(reasons),
        )

    exp = expected or AuthorizationExpectation()
    exact = (
        ("strategy_decision_id", exp.strategy_decision_id),
        ("authority_id", exp.authority_id),
        ("certification_decision_ref", exp.certification_decision_ref),
        ("candidate_id", exp.candidate_id),
        ("strategy_identity", exp.strategy_identity),
        ("strategy_version", exp.strategy_version),
        ("strategy_definition_fingerprint", exp.strategy_definition_fingerprint),
        ("symbol", exp.symbol),
        ("venue", exp.venue),
        ("account_scope", exp.account_scope),
    )
    for name, wanted in exact:
        if wanted is None:
            continue
        actual = getattr(record, name, None)
        if str(actual or "") != str(wanted):
            reasons.append(f"{REASON_MISMATCH}:{name}")

    if exp.requested_notional is None:
        if exp.require_notional_bound:
            # A production execution must be able to prove its notional bound.
            reasons.append(REASON_NOTIONAL_UNVERIFIABLE)
    elif _decimal(exp.requested_notional) > record.maximum_notional:
        reasons.append(f"{REASON_MISMATCH}:maximum_notional")
    if exp.requested_capital is not None and _decimal(exp.requested_capital) > record.maximum_capital:
        reasons.append(f"{REASON_MISMATCH}:maximum_capital")
    if (
        exp.requested_position is not None
        and _decimal(exp.requested_position) > record.risk_scope.maximum_position
    ):
        reasons.append(f"{REASON_MISMATCH}:maximum_position")
    if (
        exp.requested_leverage is not None
        and int(exp.requested_leverage) > int(record.risk_scope.maximum_leverage)
    ):
        reasons.append(f"{REASON_MISMATCH}:maximum_leverage")
    if (
        exp.requested_loss_usdt is not None
        and _decimal(exp.requested_loss_usdt) > record.risk_scope.maximum_loss_usdt
    ):
        reasons.append(f"{REASON_MISMATCH}:maximum_loss_usdt")
    if exp.require_attempt_available and int(attempts_consumed) >= int(record.attempt_cap):
        reasons.append("AUTHORIZATION_ATTEMPT_EXHAUSTED")
    if record.venue != VENUE_BINANCE_FUTURES:
        reasons.append(f"{REASON_MISMATCH}:venue_plane")

    unique = tuple(dict.fromkeys(reasons))
    return AuthorizationVerdict(
        ok=not unique,
        state=state,
        authorization_id=record.authorization_id,
        reasons=unique,
    )


def expectation_from_intent(
    intent: Any,
    *,
    strategy_definition_fingerprint: str | None = None,
    account_scope: str | None = None,
    venue: str = VENUE_BINANCE_FUTURES,
    requested_capital: Decimal | None = None,
    requested_loss_usdt: Decimal | None = None,
) -> AuthorizationExpectation:
    """Project a canonical TradeIntent (+ execution facts) into an expectation."""

    provenance = getattr(intent, "decision_provenance", None)
    entry = getattr(intent, "entry", None)
    notional = getattr(entry, "notional_usdt", None)
    return AuthorizationExpectation(
        strategy_decision_id=getattr(provenance, "strategy_decision_id", None),
        authority_id=getattr(provenance, "authority_id", None),
        certification_decision_ref=getattr(provenance, "certification_decision_ref", None),
        candidate_id=getattr(provenance, "candidate_id", None),
        strategy_identity=getattr(provenance, "strategy_identity", None),
        strategy_version=getattr(provenance, "strategy_version", None),
        strategy_definition_fingerprint=strategy_definition_fingerprint,
        symbol=str(getattr(intent, "symbol", "") or ""),
        venue=venue,
        account_scope=account_scope,
        requested_notional=(_decimal(notional) if notional is not None else None),
        requested_capital=requested_capital,
        requested_leverage=getattr(intent, "leverage", None),
        requested_loss_usdt=requested_loss_usdt,
        require_notional_bound=True,
    )


def verify_authorization_for_intent(
    intent: Any,
    *,
    authorization_store: Any,
    attempt_ledger: Any | None = None,
    strategy_definition_fingerprint: str | None = None,
    account_scope: str | None = None,
    venue: str = VENUE_BINANCE_FUTURES,
    requested_capital: Decimal | None = None,
    requested_loss_usdt: Decimal | None = None,
    now: datetime | None = None,
) -> AuthorizationVerdict:
    """T1/T2 seam: resolve the bound authorization and verify it fresh."""

    authorization_id = str(getattr(intent, "authorization_id", "") or "")
    if not authorization_id:
        return AuthorizationVerdict(ok=False, reasons=("AUTHORIZATION_ID_MISSING",))
    if authorization_store is None:
        return AuthorizationVerdict(
            ok=False, reasons=("AUTHORIZATION_STORE_MISSING",)
        )
    try:
        record = authorization_store.latest(authorization_id)
    except Exception as exc:  # noqa: BLE001 - store failure fails closed
        return AuthorizationVerdict(ok=False, reasons=("AUTHORIZATION_NOT_FOUND", str(exc)))
    consumed = 0
    if attempt_ledger is not None:
        try:
            consumed = int(attempt_ledger.consumed_count(authorization_id))
        except Exception:  # noqa: BLE001 - unknown consumption fails the bound check
            return AuthorizationVerdict(
                ok=False,
                authorization_id=authorization_id,
                reasons=("AUTHORIZATION_ATTEMPT_STATE_UNKNOWN",),
            )
    expectation = expectation_from_intent(
        intent,
        strategy_definition_fingerprint=strategy_definition_fingerprint,
        account_scope=account_scope,
        venue=venue,
        requested_capital=requested_capital,
        requested_loss_usdt=requested_loss_usdt,
    )
    return verify_production_execution_authorization(
        record, expected=expectation, now=now or datetime.now(timezone.utc), attempts_consumed=consumed
    )


__all__ = [
    "AuthorizationExpectation",
    "AuthorizationVerdict",
    "expectation_from_intent",
    "verify_authorization_for_intent",
    "verify_production_execution_authorization",
]
