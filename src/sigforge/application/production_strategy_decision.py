"""Canonical production StrategyDecision producer (CORE-CONVERGENCE-R2 SG-03).

``StrategyEngine`` remains the strategy authority and is deliberately NOT
modified: its decision carries no canonical provenance. This seam takes that
decision *content*, binds the already-verified canonical facts, and only then
persists. It never computes, re-decides or authorizes anything:

* no certification, qualification, candidate or authority is created here;
* no Human Gate is crossed (an ACTIVE authority must already exist);
* the canonical identity is ``strategy_decision_id = fingerprint(canonical
  StrategyDecision payload)``; recording timestamps stay outside the identity.

Validation is delegated to the existing canonical owners - the C06 adapter's
own validators and ``FoundationProvenanceResolver`` - so there is exactly one
implementation of every rule.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from typing import Any, Callable

from sigforge.application.strategy_engine.contract import StrategyDecision
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition


class ProductionStrategyDecisionError(RuntimeError):
    """A canonical production StrategyDecision cannot be produced."""


def produce_canonical_strategy_decision(
    content: StrategyDecision,
    *,
    authority: Any,
    candidate: Any,
    certification_decision: CertificationDecision,
    strategy_definition: CanonicalStrategyDefinition,
    strategy_decision_store: Any,
    foundation_resolver: Any,
    canonical_adapter: Any,
    symbol: str,
    clock: Callable[[], datetime] | None = None,
) -> StrategyDecision:
    """Bind one strategy decision to a verified canonical foundation, then persist.

    Fail-closed: a non-ACTIVE authority, a mismatched candidate, content that
    already carries canonical provenance, an invalid decision contract, an
    unresolvable provenance graph, or a decision that the C06 adapter cannot
    read back never yields a persisted canonical decision.
    """
    if not isinstance(content, StrategyDecision):
        raise ProductionStrategyDecisionError("STRATEGY_DECISION_CONTENT_INVALID")
    if (
        content.authority_id
        or content.strategy_identity
        or content.certification_decision_ref
    ):
        # Provenance-bearing input is not content: re-binding it would alias
        # two canonical identities onto one decision.
        raise ProductionStrategyDecisionError(
            "STRATEGY_DECISION_CONTENT_ALREADY_CANONICAL"
        )
    if getattr(authority, "status", None) != "ACTIVE":
        raise ProductionStrategyDecisionError(
            f"AUTHORITY_NOT_ACTIVE:{getattr(authority, 'status', None)}"
        )
    if getattr(authority, "candidate_id", None) != getattr(candidate, "candidate_id", None):
        raise ProductionStrategyDecisionError("AUTHORITY_CANDIDATE_MISMATCH")
    if not isinstance(symbol, str) or not symbol.strip():
        raise ProductionStrategyDecisionError("STRATEGY_DECISION_SYMBOL_MISSING")

    decision = replace(
        content,
        authority_id=authority.authority_id,
        candidate_id=authority.candidate_id,
        certification_decision_ref=certification_decision.decision_id,
        certification_decision_fingerprint=(
            certification_decision.decision_fingerprint
        ),
        strategy_identity=strategy_definition.strategy_identity,
        strategy_version=strategy_definition.strategy_version,
        # Clear the content-only identity so the canonical payload decides it.
        strategy_decision_id="",
        strategy_decision_fingerprint="",
    )
    now = (clock or (lambda: datetime.now(timezone.utc)))()
    try:
        canonical_adapter._validate_decision(decision, now=now)
        foundation = foundation_resolver.resolve(decision)
        definition = canonical_adapter._resolve_definition(decision)
        canonical_adapter._validate_foundation(decision, foundation, definition)
        canonical_symbol = canonical_adapter._resolve_symbol(foundation, definition)
    except ProductionStrategyDecisionError:
        raise
    except Exception as exc:  # noqa: BLE001 - any failure here is fail-closed
        raise ProductionStrategyDecisionError(
            f"STRATEGY_DECISION_PROVENANCE_INVALID:{exc}"
        ) from exc
    if symbol != canonical_symbol:
        raise ProductionStrategyDecisionError("STRATEGY_DECISION_SYMBOL_MISMATCH")

    try:
        persisted = strategy_decision_store.write(decision)
    except Exception as exc:  # noqa: BLE001 - store refusal is BLOCK
        raise ProductionStrategyDecisionError(
            f"STRATEGY_DECISION_PERSISTENCE_FAILED:{exc}"
        ) from exc
    try:
        # Read-after-write: the persisted decision must be admissible by the
        # existing C06 seam. D7 (Model A) creates the
        # ProductionExecutionAuthorization *after* the StrategyDecision, so this
        # probe runs the adapter's own validation steps rather than ``adapt()``
        # (which additionally requires the authorization binding to exist).
        now_read = (clock or (lambda: datetime.now(timezone.utc)))()
        canonical_adapter._validate_decision(persisted, now=now_read)
        foundation = canonical_adapter._resolve_foundation(persisted)
        definition = canonical_adapter._resolve_definition(persisted)
        canonical_adapter._validate_foundation(persisted, foundation, definition)
        canonical_adapter._resolve_symbol(foundation, definition)
    except Exception as exc:  # noqa: BLE001
        raise ProductionStrategyDecisionError(
            f"STRATEGY_DECISION_NOT_CANONICALLY_ADMISSIBLE:{exc}"
        ) from exc
    return persisted
