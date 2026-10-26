"""Composite derived production execution eligibility (REAL_TRADING_ELIGIBLE).

Semantic source: ``docs/governance/2026-09-26-production-execution-authorization-decision.md``
(D7 §2 items 19, 20) and the approved production eligibility semantic direction
(``COMPOSITE DERIVED EXECUTION ELIGIBILITY``).

```text
REAL_TRADING_ELIGIBLE =
    AuthorizationValid
    AND RuntimeReadinessValid
    AND CanonicalProductionProvenanceValid
    AND TradeIntentValid
    AND RiskValid
    AND HITLValid
    AND CrossStateInvariantValid
    AND VenueValid
```

Properties that must never regress:

* there is NO setter and no override (no env / CLI / config / fixture / debug flag);
* the verdict is derived, never stored as an authority;
* TRUE -> FALSE may happen automatically (expiry, revocation, runtime failure,
  scope mismatch); FALSE -> TRUE requires every predicate to hold, which in turn
  requires a still-valid Human Authorization;
* recovery of any single subsystem (network / BBO / account / runtime) can never
  by itself produce TRUE.

Authorization is one conjunct only: ``AuthorizationValid`` must come from the
canonical ProductionExecutionAuthorization verifier — never from
``first_order_authorization`` and never from ``ProductionExecutionAuthority``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

CONDITION_NAMES: tuple[str, ...] = (
    "authorization_valid",
    "runtime_readiness_valid",
    "canonical_production_provenance_valid",
    "trade_intent_valid",
    "risk_valid",
    "hitl_valid",
    "cross_state_invariant_valid",
    "venue_valid",
)


@dataclass(frozen=True)
class ExecutionEligibilityConditions:
    """Every conjunct of the production eligibility predicate; all default to False (fail-closed)."""

    authorization_valid: bool = False
    runtime_readiness_valid: bool = False
    canonical_production_provenance_valid: bool = False
    trade_intent_valid: bool = False
    risk_valid: bool = False
    hitl_valid: bool = False
    cross_state_invariant_valid: bool = False
    venue_valid: bool = False

    def as_payload(self) -> dict[str, bool]:
        return {name: bool(getattr(self, name)) for name in CONDITION_NAMES}


@dataclass(frozen=True)
class ExecutionEligibilityVerdict:
    eligible: bool
    blockers: tuple[str, ...] = field(default=())
    conditions: dict[str, bool] = field(default_factory=dict)

    def to_payload(self) -> dict[str, Any]:
        return {
            "real_trading_eligible": bool(self.eligible),
            "blockers": list(self.blockers),
            "conditions": dict(self.conditions),
        }


def evaluate_production_execution_eligibility(
    conditions: ExecutionEligibilityConditions | None,
) -> ExecutionEligibilityVerdict:
    """Derive the verdict; a missing condition object is never eligible."""

    if conditions is None:
        return ExecutionEligibilityVerdict(
            eligible=False,
            blockers=CONDITION_NAMES,
            conditions={name: False for name in CONDITION_NAMES},
        )
    payload = conditions.as_payload()
    blockers = tuple(name for name in CONDITION_NAMES if not payload[name])
    return ExecutionEligibilityVerdict(
        eligible=not blockers,
        blockers=blockers,
        conditions=payload,
    )


def current_production_execution_eligibility(
    *,
    authorization_valid: bool = False,
    canonical_production_provenance_valid: bool = False,
    trade_intent_valid: bool = False,
    risk_valid: bool = False,
    hitl_valid: bool = False,
    venue_valid: bool = False,
    app: Any | None = None,
) -> ExecutionEligibilityVerdict:
    """Derive the current verdict from existing owners (no new authority).

    ``authorization_valid`` must be the verdict of the canonical
    ProductionExecutionAuthorization verifier. Runtime readiness and the
    cross-state invariants are read from their existing single authorities —
    this function implements no readiness or invariant logic of its own.
    """

    from sigforge.application.readiness.small_live_readiness import (
        current_readiness_verdict,
    )

    readiness = bool(current_readiness_verdict().eligible)
    invariant_valid = False
    if app is not None:
        from sigforge.application.cross_state_invariant import (
            evaluate_cross_state_invariants,
            snapshot_from_app,
        )

        invariant_valid = bool(evaluate_cross_state_invariants(snapshot_from_app(app)).ok)
    return evaluate_production_execution_eligibility(
        ExecutionEligibilityConditions(
            authorization_valid=bool(authorization_valid),
            runtime_readiness_valid=readiness,
            canonical_production_provenance_valid=bool(
                canonical_production_provenance_valid
            ),
            trade_intent_valid=bool(trade_intent_valid),
            risk_valid=bool(risk_valid),
            hitl_valid=bool(hitl_valid),
            cross_state_invariant_valid=invariant_valid,
            venue_valid=bool(venue_valid),
        )
    )


__all__ = [
    "CONDITION_NAMES",
    "ExecutionEligibilityConditions",
    "ExecutionEligibilityVerdict",
    "current_production_execution_eligibility",
    "evaluate_production_execution_eligibility",
]
