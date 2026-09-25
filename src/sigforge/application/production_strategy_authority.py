"""Explicit grant and fail-closed resolution for Production Strategy Authority."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.production_strategy_registry import (
    STATUS_ACTIVE,
    ProductionStrategyRecord,
    ProductionStrategyRegistry,
    ProductionStrategyRegistryError,
    evaluate_record_status,
)
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition


class ProductionStrategyAuthorityError(RuntimeError):
    """Fail-closed production authority error."""


def _utc_iso(value: datetime) -> str:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ProductionStrategyAuthorityError("AUTHORITY_TIMESTAMP_NAIVE")
    return value.astimezone(timezone.utc).isoformat()


class ProductionStrategyAuthority:
    """Human-granted authority facade over the existing durable registry."""

    def __init__(self, path: Path | str) -> None:
        self.registry = ProductionStrategyRegistry(path)

    def grant(
        self,
        *,
        candidate: Candidate,
        decision: CertificationDecision,
        strategy_definition: CanonicalStrategyDefinition,
        effective_from: datetime,
        expires_at: datetime,
        granted_by: str,
    ) -> ProductionStrategyRecord:
        if not granted_by.strip():
            raise ProductionStrategyAuthorityError("AUTHORITY_GRANT_ACTOR_MISSING")
        if decision.decision != "CERTIFIED":
            raise ProductionStrategyAuthorityError("CERTIFICATION_NOT_CERTIFIED")
        if decision.candidate_id != candidate.candidate_id:
            raise ProductionStrategyAuthorityError("AUTHORITY_CANDIDATE_MISMATCH")
        if decision.hypothesis_id != candidate.hypothesis_ref:
            raise ProductionStrategyAuthorityError("AUTHORITY_HYPOTHESIS_MISMATCH")
        if candidate.strategy_identity != strategy_definition.strategy_identity:
            raise ProductionStrategyAuthorityError("AUTHORITY_STRATEGY_IDENTITY_MISMATCH")
        if candidate.strategy_version != strategy_definition.strategy_version:
            raise ProductionStrategyAuthorityError("AUTHORITY_STRATEGY_VERSION_MISMATCH")
        if decision.computed_decision_id != decision.decision_id:
            raise ProductionStrategyAuthorityError("CERTIFICATION_DECISION_TAMPERED")
        if decision.computed_decision_fingerprint != decision.decision_fingerprint:
            raise ProductionStrategyAuthorityError("CERTIFICATION_FINGERPRINT_TAMPERED")
        effective = _utc_iso(effective_from)
        expires = _utc_iso(expires_at)
        if effective > expires:
            raise ProductionStrategyAuthorityError("AUTHORITY_WINDOW_INVERTED")
        record = ProductionStrategyRecord(
            # ``strategy_id`` is a legacy registry carrier.  R2 does not
            # authorize aliasing it to the canonical strategy identity.
            strategy_id="",
            strategy_identity=strategy_definition.strategy_identity,
            strategy_version=strategy_definition.strategy_version,
            candidate_id=candidate.candidate_id,
            certification_decision_ref=decision.decision_id,
            certification_decision_fingerprint=decision.decision_fingerprint,
            evidence_fingerprint=decision.evidence_fingerprint,
            status=STATUS_ACTIVE,
            effective_from=effective,
            expires_at=expires,
            granted_by=granted_by,
        )
        try:
            return self.registry.upsert(record)
        except ProductionStrategyRegistryError as exc:
            raise ProductionStrategyAuthorityError(str(exc)) from exc

    def resolve(
        self,
        *,
        candidate: Candidate,
        decision: CertificationDecision,
        strategy_definition: CanonicalStrategyDefinition,
        now: datetime | None = None,
    ) -> ProductionStrategyRecord:
        if decision.decision != "CERTIFIED":
            raise ProductionStrategyAuthorityError("CERTIFICATION_NOT_CERTIFIED")
        if decision.candidate_id != candidate.candidate_id:
            raise ProductionStrategyAuthorityError("AUTHORITY_CANDIDATE_MISMATCH")
        if decision.hypothesis_id != candidate.hypothesis_ref:
            raise ProductionStrategyAuthorityError("AUTHORITY_HYPOTHESIS_MISMATCH")
        if candidate.strategy_identity != strategy_definition.strategy_identity:
            raise ProductionStrategyAuthorityError("AUTHORITY_STRATEGY_IDENTITY_MISMATCH")
        if candidate.strategy_version != strategy_definition.strategy_version:
            raise ProductionStrategyAuthorityError("AUTHORITY_STRATEGY_VERSION_MISMATCH")
        if decision.computed_decision_id != decision.decision_id:
            raise ProductionStrategyAuthorityError("CERTIFICATION_DECISION_TAMPERED")
        if decision.computed_decision_fingerprint != decision.decision_fingerprint:
            raise ProductionStrategyAuthorityError("CERTIFICATION_FINGERPRINT_TAMPERED")
        record = self.registry.find_active(
            strategy_id="",
            strategy_identity=strategy_definition.strategy_identity,
            strategy_version=strategy_definition.strategy_version,
            candidate_id=candidate.candidate_id,
            certification_decision_ref=decision.decision_id,
            certification_decision_fingerprint=decision.decision_fingerprint,
            evidence_fingerprint=decision.evidence_fingerprint,
            now=now,
        )
        if record is None:
            raise ProductionStrategyAuthorityError("AUTHORITY_NOT_ACTIVE")
        try:
            status = evaluate_record_status(record, now)
        except ProductionStrategyRegistryError as exc:
            raise ProductionStrategyAuthorityError(str(exc)) from exc
        if status != STATUS_ACTIVE:
            raise ProductionStrategyAuthorityError(f"AUTHORITY_STATUS:{status}")
        return record
