"""Certified Strategy Version — minimal production strategy authority binding.

Gate 1 (2026-09-16) mainline: Certification binds a **strategy / alpha
version**, not hourly market data. This module does not certify anything: it
*binds* an already-produced ``CertificationDecision`` to an existing
``FirstOrderCandidate`` and exposes the binding as one immutable record.

Design constraints (enforced by construction):

* no second production strategy selector: the record is a binding, and every
  decision still flows through ``strategy_engine.engine.StrategyEngine`` via
  ``evaluate_strategy_authority``;
* certification reference validation is delegated to the sanctioned sole bridge
  ``StrategyIntentResolver.certification_reference_valid``;
* never imports execution / OMS / Policy / approval modules;
* hourly market data can never create or renew a version.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from sigforge.application.strategy_engine.strategy_intent_resolver import (
    StrategyIntentResolver,
)
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_EDGE_BUFFER_BPS,
    PRODUCTION_MIN_EDGE_BPS,
)

if TYPE_CHECKING:
    from sigforge.application.decision_store import DecisionStore

STATUS_ACTIVE = "ACTIVE"
STATUS_SUPERSEDED = "SUPERSEDED"

# Re-certification triggers are definitional, never calendar/hourly based.
RECERTIFICATION_TRIGGERS: tuple[str, ...] = (
    "strategy_version_changed",
    "alpha_or_model_or_factor_definition_changed",
    "frozen_evaluation_contract_changed",
    "material_evidence_change",
    "decay_or_invalidation_condition_met",
    "governance_triggered_recertification",
)

BINDING_FAILED = "BINDING_FAILED"


@dataclass(frozen=True)
class CertifiedStrategyVersion:
    """One immutable binding of a certified candidate to a strategy version."""

    strategy_id: str
    version_id: str
    candidate: FirstOrderCandidate
    candidate_ref: str
    certification_decision_ref: str
    certification_fingerprint: str
    evidence_fingerprint: str
    evaluation_contract_fingerprint: str
    model_version: str
    feature_version: str
    created_at_utc: str
    valid_from_utc: str
    status: str = STATUS_ACTIVE
    invalidation_conditions: tuple[str, ...] = RECERTIFICATION_TRIGGERS
    binding_fingerprint: str = field(default="")

    def is_active(self) -> bool:
        return self.status == STATUS_ACTIVE

    def matches_candidate(self, candidate: FirstOrderCandidate) -> bool:
        """True when the candidate still carries this binding's identity."""
        if candidate is None:
            return False
        return (
            bool(candidate.certified)
            and candidate.strategy_id == self.strategy_id
            and candidate.certification_decision_ref == self.certification_decision_ref
            and candidate.certification_decision_fingerprint == self.certification_fingerprint
            and (candidate.evidence_fingerprint or "") == self.evidence_fingerprint
        )

    def manifest(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "version_id": self.version_id,
            "candidate_ref": self.candidate_ref,
            "certification_decision_ref": self.certification_decision_ref,
            "certification_fingerprint": self.certification_fingerprint,
            "evidence_fingerprint": self.evidence_fingerprint,
            "evaluation_contract_fingerprint": self.evaluation_contract_fingerprint,
            "model_version": self.model_version,
            "feature_version": self.feature_version,
            "valid_from_utc": self.valid_from_utc,
            "status": self.status,
            "invalidation_conditions": list(self.invalidation_conditions),
        }


def _fingerprint(payload: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()


def bind_certified_strategy_version(
    *,
    candidate: FirstOrderCandidate | None,
    certification_decision: CertificationDecision | None,
    evaluation_contract_fingerprint: str = "",
    created_at: datetime | None = None,
    decision_store: "DecisionStore | None" = None,
    economic_qualified: Any | None = None,
) -> CertifiedStrategyVersion | None:
    """Bind a certified candidate + decision; ``None`` on any violation."""
    if candidate is None or certification_decision is None:
        return None
    if not bool(candidate.certified):
        return None
    if certification_decision.decision != "CERTIFIED":
        return None
    if not candidate.strategy_id:
        return None
    if not StrategyIntentResolver.certification_reference_valid(candidate, decision_store):
        return None
    if (
        certification_decision.decision_fingerprint
        != candidate.certification_decision_fingerprint
    ):
        return None
    if certification_decision.evidence_fingerprint != candidate.evidence_fingerprint:
        return None
    eq = economic_qualified
    if eq is not None:
        if str(getattr(eq, "verdict", "UNKNOWN")) != "PASS":
            return None
    elif str(getattr(certification_decision, "certification_rules_version", "")) == "cert-v2":
        # Layered certification standard (CHG-2026-11-012): the decision already carries the
        # statistical verdict; per trade the expected net edge must clear 22 - 17 = 5 bps.
        if float(candidate.net_edge_bps) < float(PRODUCTION_EDGE_BUFFER_BPS):
            return None
    else:  # cert-v1 decisions keep the legacy numbers check
        if float(candidate.ci_low_bps) < float(PRODUCTION_MIN_EDGE_BPS):
            return None
        if float(candidate.net_edge_bps) <= 0.0:
            return None

    now = (created_at or datetime.now(timezone.utc)).isoformat()
    version_id = f"{candidate.strategy_id}@{candidate.certification_decision_fingerprint[:12]}"
    binding = CertifiedStrategyVersion(
        strategy_id=candidate.strategy_id,
        version_id=version_id,
        candidate=candidate,
        candidate_ref=str(candidate.evidence_fingerprint or ""),
        certification_decision_ref=candidate.certification_decision_ref,
        certification_fingerprint=candidate.certification_decision_fingerprint,
        evidence_fingerprint=str(candidate.evidence_fingerprint or ""),
        evaluation_contract_fingerprint=evaluation_contract_fingerprint,
        model_version=str(candidate.model_id or ""),
        feature_version=str(candidate.model_id or ""),
        created_at_utc=now,
        valid_from_utc=now,
    )
    return CertifiedStrategyVersion(
        **{**binding.__dict__, "binding_fingerprint": _fingerprint(binding.manifest())}
    )


def requires_recertification(
    previous: CertifiedStrategyVersion,
    current: CertifiedStrategyVersion,
) -> bool:
    """Definitional re-certification check (never hourly/calendar based)."""
    if previous is None or current is None:
        return True
    return (
        previous.strategy_id != current.strategy_id
        or previous.evidence_fingerprint != current.evidence_fingerprint
        or previous.certification_fingerprint != current.certification_fingerprint
        or previous.evaluation_contract_fingerprint
        != current.evaluation_contract_fingerprint
        or previous.model_version != current.model_version
        or previous.feature_version != current.feature_version
    )


def supersede(
    previous: CertifiedStrategyVersion,
) -> CertifiedStrategyVersion:
    """Return a copy of ``previous`` marked SUPERSEDED (no mutation)."""
    return CertifiedStrategyVersion(
        **{**previous.__dict__, "status": STATUS_SUPERSEDED}
    )
