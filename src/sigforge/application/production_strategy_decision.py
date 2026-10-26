"""Canonical production StrategyDecision producer (CORE-CONVERGENCE-R2 SG-03).

``StrategyEngine`` remains the strategy authority and is deliberately NOT
modified: its decision carries no canonical provenance. This seam takes that
decision *content*, binds the already-verified canonical facts, and only then
persists. It never computes, re-decides or authorizes anything:

* no certification, qualification, candidate or authority is created here;
* no Human Gate is crossed (an ACTIVE authority must already exist);
* the canonical identity is ``strategy_decision_id = fingerprint(canonical
  StrategyDecision payload)``; recording timestamps stay outside the identity.

Validation is delegated to the existing canonical owners - the decision→intent adapter's
own validators and ``FoundationProvenanceResolver`` - so there is exactly one
implementation of every rule.

VS-01A adds the single canonical Research-input entry point
(``produce_canonical_strategy_decision_from_evidence``): confidence comes
from the Decision-Plane producer (HG-D-1), expected economics from the
Research-owned producer (STOP-7 / HG-C1-1). Validation always completes
before persistence: an invalid decision raises before anything is written.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from typing import Any, Callable

from sigforge.application.canonical_confidence import (
    ConfidenceSource,
    produce_canonical_confidence,
)
from sigforge.application.canonical_expected_economics import (
    produce_expected_economics,
)
from sigforge.application.evidence_binding import (
    BoundEvidencePackage,
    CanonicalEconomicBinding,
    verify_canonical_economic_binding,
)
from sigforge.application.production_strategy_registry import (
    ProductionStrategyRegistry,
    ProductionStrategyRegistryError,
)
from sigforge.application.strategy_engine.contract import StrategyDecision
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.canonical_sequence import CanonicalSequence
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.contracts.research_run import ResearchRun
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_CONSERVATIVE_TCA_BPS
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
    unresolvable provenance graph, or a decision that the decision→intent adapter cannot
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

    # Validation-before-persist: the block above already ran the full
    # Decision→intent adapter admissibility probe (the adapter's own validators over the resolved
    # foundation) on this exact decision. Production authorization (Model A) creates the
    # ProductionExecutionAuthorization *after* the StrategyDecision, so the
    # probe runs the adapter's validation steps rather than ``adapt()``
    # (which additionally requires the authorization binding to exist).
    # The store write below is therefore the last mutating step: an invalid
    # decision raises before anything is persisted.
    try:
        persisted = strategy_decision_store.write(decision)
    except Exception as exc:  # noqa: BLE001 - store refusal is BLOCK
        raise ProductionStrategyDecisionError(
            f"STRATEGY_DECISION_PERSISTENCE_FAILED:{exc}"
        ) from exc
    return persisted


def _evidence_field(evidence: Any, name: str) -> Any:
    if isinstance(evidence, dict):
        return evidence.get(name)
    return getattr(evidence, name, None)


def _require_engine_economics_match(
    content: StrategyDecision,
    *,
    confidence: Decimal,
    economics: Any,
) -> None:
    expected_fields = (
        ("confidence", confidence),
        ("expected_gross_edge_bps", economics.expected_gross_edge_bps),
        ("expected_cost_bps", economics.expected_cost_bps),
        ("expected_net_edge_bps", economics.expected_net_edge_bps),
        ("net_edge_ci_low_bps", economics.net_edge_ci_low_bps),
        ("net_edge_ci_high_bps", economics.net_edge_ci_high_bps),
    )
    for field_name, expected in expected_fields:
        actual = getattr(content, field_name, None)
        if actual is None:
            raise ProductionStrategyDecisionError(
                f"STRATEGY_DECISION_ENGINE_ECONOMICS_MISSING:{field_name}"
            )
        if isinstance(actual, bool):
            raise ProductionStrategyDecisionError(
                f"STRATEGY_DECISION_ENGINE_ECONOMICS_UNCOMPARABLE:{field_name}"
            )
        try:
            actual_decimal = Decimal(str(actual))
        except (InvalidOperation, TypeError, ValueError, ArithmeticError) as exc:
            raise ProductionStrategyDecisionError(
                f"STRATEGY_DECISION_ENGINE_ECONOMICS_UNCOMPARABLE:{field_name}"
            ) from exc
        if not actual_decimal.is_finite():
            raise ProductionStrategyDecisionError(
                f"STRATEGY_DECISION_ENGINE_ECONOMICS_UNCOMPARABLE:{field_name}"
            )
        if actual_decimal != expected:
            raise ProductionStrategyDecisionError(
                f"STRATEGY_DECISION_ENGINE_ECONOMICS_MISMATCH:{field_name}"
            )


def _require_bound_evidence_identity(
    *,
    evidence: AlphaEvidence,
    evidence_identity: EvidenceIdentityV1,
    bound_evidence_package: BoundEvidencePackage,
    research_run: ResearchRun,
    canonical_sequence: CanonicalSequence,
    evidence_ledger: Any,
    mapping_store: Any | None,
    candidate: Candidate,
    certification_decision: CertificationDecision,
) -> str:
    """Verify the exact official trace/package/substrate/Candidate join.

    ``CertificationDecision.evidence_fingerprint`` identifies the sealed
    EvidencePackage; ``EvidenceIdentityV1.evidence_identity_fingerprint`` is a
    distinct identity. The canonical economic binding joins the package and
    trace IDs to the verified run/sequence/ledger. This function compares those
    existing contracts without equating their fingerprints or creating a new
    identity namespace.
    """
    if not isinstance(evidence, AlphaEvidence):
        raise ProductionStrategyDecisionError("ALPHA_EVIDENCE_NON_CANONICAL")
    if not isinstance(evidence_identity, EvidenceIdentityV1):
        raise ProductionStrategyDecisionError("EVIDENCE_IDENTITY_MISSING_OR_NON_CANONICAL")
    if not isinstance(bound_evidence_package, BoundEvidencePackage):
        raise ProductionStrategyDecisionError("BOUND_EVIDENCE_PACKAGE_MISSING_OR_NON_CANONICAL")
    if not isinstance(research_run, ResearchRun) or not isinstance(
        canonical_sequence, CanonicalSequence
    ):
        raise ProductionStrategyDecisionError("RESEARCH_SUBSTRATE_MISSING_OR_NON_CANONICAL")
    if not isinstance(candidate, Candidate):
        raise ProductionStrategyDecisionError("CANDIDATE_NON_CANONICAL")
    if not isinstance(certification_decision, CertificationDecision):
        raise ProductionStrategyDecisionError("CERTIFICATION_DECISION_NON_CANONICAL")

    package = bound_evidence_package.package
    binding = bound_evidence_package.binding
    if not isinstance(package, EvidencePackage) or not isinstance(
        binding, CanonicalEconomicBinding
    ):
        raise ProductionStrategyDecisionError("BOUND_EVIDENCE_PACKAGE_NON_CANONICAL")
    trace_id = str(
        (evidence.evidence_fingerprints or {}).get("validation_trace_id") or ""
    )
    if not trace_id:
        raise ProductionStrategyDecisionError("ALPHA_EVIDENCE_TRACE_MISSING")
    if (
        tuple(package.alpha_validation_trace_ids) != (trace_id,)
        or tuple(binding.validation_trace_ids) != (trace_id,)
        or tuple(evidence_identity.validation_trace_ids) != (trace_id,)
    ):
        raise ProductionStrategyDecisionError("TRACE_BINDING_MISMATCH")
    provenance = evidence.provenance if isinstance(evidence.provenance, dict) else {}
    if (
        evidence.evidence_gate_passed is not True
        or provenance.get("measurement_source") != "measured"
    ):
        raise ProductionStrategyDecisionError("ALPHA_EVIDENCE_NOT_MEASURED_OR_GATED")

    if (
        candidate.evidence_identity_ref != evidence_identity.identity_id
        or candidate.evidence_identity_fingerprint
        != evidence_identity.evidence_identity_fingerprint
    ):
        raise ProductionStrategyDecisionError("CANDIDATE_EVIDENCE_IDENTITY_MISMATCH")
    if candidate.candidate_id != package.candidate_id or certification_decision.candidate_id != candidate.candidate_id:
        raise ProductionStrategyDecisionError("EVIDENCE_PACKAGE_CANDIDATE_MISMATCH")
    if certification_decision.evidence_fingerprint != package.evidence_fingerprint:
        raise ProductionStrategyDecisionError("CERTIFICATION_EVIDENCE_PACKAGE_MISMATCH")
    if (
        evidence_identity.research_run_id != research_run.research_run_id
        or evidence_identity.run_fingerprint != research_run.run_fingerprint
        or evidence_identity.sequence_id != canonical_sequence.sequence_id
        or evidence_identity.sequence_fingerprint != canonical_sequence.sequence_fingerprint
        or evidence_identity.dataset_identity_fingerprint
        != research_run.dataset_identity.dataset_identity_fingerprint
        or evidence_identity.hypothesis_identity_fingerprint
        != research_run.hypothesis_identity.mapping_fingerprint
        or evidence_identity.production_hypothesis_id
        != research_run.hypothesis_identity.production_hypothesis_id
        or evidence_identity.economic_unit_version != research_run.economic_unit_version
        or evidence_identity.research_unit_ref != research_run.research_unit_ref
        or evidence_identity.lock_sha256 != research_run.lock_sha256
    ):
        raise ProductionStrategyDecisionError("EVIDENCE_IDENTITY_SUBSTRATE_MISMATCH")
    if (
        evidence.hypothesis_id != evidence_identity.production_hypothesis_id
        or candidate.hypothesis_ref != evidence_identity.production_hypothesis_id
        or certification_decision.hypothesis_id != evidence_identity.production_hypothesis_id
        or certification_decision.research_run_id != evidence_identity.research_run_id
        or package.research_run_id != evidence_identity.research_run_id
        or package.hypothesis_id != evidence_identity.production_hypothesis_id
        or package.dataset_fingerprint != evidence_identity.dataset_identity_fingerprint
        or package.horizon != evidence_identity.horizon
    ):
        raise ProductionStrategyDecisionError("EVIDENCE_PACKAGE_IDENTITY_MISMATCH")
    if (
        evidence.evidence_type != evidence_identity.evidence_type
        or evidence.sample_count != evidence_identity.sample_n
        or package.sample_count != evidence.sample_count
        or Decimal(str(package.net_edge_bps)) != Decimal(str(evidence.net_edge_bps))
        or Decimal(str(package.net_ci_low_bps)) != Decimal(str(evidence.ci_low))
    ):
        raise ProductionStrategyDecisionError("ALPHA_EVIDENCE_PACKAGE_MISMATCH")

    binding_identity_fields = (
        ("research_run_id", evidence_identity.research_run_id),
        ("run_fingerprint", evidence_identity.run_fingerprint),
        ("sequence_id", evidence_identity.sequence_id),
        ("sequence_fingerprint", evidence_identity.sequence_fingerprint),
        ("dataset_identity_fingerprint", evidence_identity.dataset_identity_fingerprint),
        ("hypothesis_identity_fingerprint", evidence_identity.hypothesis_identity_fingerprint),
        ("production_hypothesis_id", evidence_identity.production_hypothesis_id),
        ("execution_model_ref_fingerprint", evidence_identity.execution_model_ref_fingerprint),
        ("economic_unit_version", evidence_identity.economic_unit_version),
        ("evidence_type", evidence_identity.evidence_type),
        ("horizon", evidence_identity.horizon),
        ("validation_trace_ids", evidence_identity.validation_trace_ids),
        ("economic_sample_ids", evidence_identity.economic_sample_ids),
        ("net_bps_series", evidence_identity.net_bps_series),
        ("sample_n", evidence_identity.sample_n),
    )
    for field_name, expected in binding_identity_fields:
        if getattr(binding, field_name) != expected:
            raise ProductionStrategyDecisionError(
                f"EVIDENCE_IDENTITY_ECONOMIC_BINDING_MISMATCH:{field_name}"
            )
    if binding.evidence_fingerprint != package.evidence_fingerprint:
        raise ProductionStrategyDecisionError("ECONOMIC_BINDING_PACKAGE_MISMATCH")

    verdict = verify_canonical_economic_binding(
        binding=binding,
        package=package,
        run=research_run,
        sequence=canonical_sequence,
        ledger=evidence_ledger,
        mapping_store=mapping_store,
    )
    if not verdict.ok:
        raise ProductionStrategyDecisionError(
            "CANONICAL_ECONOMIC_BINDING_INVALID:" + ",".join(verdict.reasons)
        )
    _require_alpha_evidence_matches_trace(
        evidence=evidence,
        evidence_ledger=evidence_ledger,
        trace_id=trace_id,
        hypothesis_id=evidence_identity.production_hypothesis_id,
        horizon=evidence_identity.horizon,
    )
    return trace_id


def _require_alpha_evidence_matches_trace(
    *,
    evidence: AlphaEvidence,
    evidence_ledger: Any,
    trace_id: str,
    hypothesis_id: str,
    horizon: int,
) -> None:
    """Recompute the AlphaEvidence values from its unique measured ledger row."""
    try:
        rows = evidence_ledger.by_kind("alpha_validation") or []
    except Exception as exc:  # noqa: BLE001 - unreadable source is fail-closed
        raise ProductionStrategyDecisionError("ALPHA_EVIDENCE_LEDGER_UNREADABLE") from exc
    matches = [row for row in rows if str(row.get("trace_id") or "") == trace_id]
    if len(matches) != 1:
        reason = "MISSING" if not matches else "AMBIGUOUS"
        raise ProductionStrategyDecisionError(f"ALPHA_EVIDENCE_TRACE_{reason}")
    payload = matches[0].get("payload")
    if not isinstance(payload, dict):
        raise ProductionStrategyDecisionError("ALPHA_EVIDENCE_TRACE_PAYLOAD_INVALID")
    recomputed = validate_alpha_evidence(
        payload,
        hypothesis_id=hypothesis_id,
        expected_horizon=str(horizon),
        tca_bps=PRODUCTION_CONSERVATIVE_TCA_BPS,
    )
    if recomputed is None:
        raise ProductionStrategyDecisionError("ALPHA_EVIDENCE_TRACE_NOT_VALID")
    numeric_fields = (
        "edge_bps",
        "gross_edge_bps",
        "tca_bps",
        "net_edge_bps",
        "ci_low",
        "ci_high",
        "gross_ci_low_bps",
        "gross_ci_high_bps",
    )
    for field_name in numeric_fields:
        actual = getattr(evidence, field_name)
        expected = getattr(recomputed, field_name)
        if actual is None and expected is None:
            continue
        if actual is None or expected is None or Decimal(str(actual)) != Decimal(str(expected)):
            raise ProductionStrategyDecisionError(
                f"ALPHA_EVIDENCE_TRACE_VALUE_MISMATCH:{field_name}"
            )
    for field_name in (
        "alpha_ref",
        "hypothesis_id",
        "sample_count",
        "certified",
        "derivation",
        "provenance",
        "evidence_fingerprints",
        "evidence_gate_passed",
        "evidence_type",
    ):
        if getattr(evidence, field_name) != getattr(recomputed, field_name):
            raise ProductionStrategyDecisionError(
                f"ALPHA_EVIDENCE_TRACE_VALUE_MISMATCH:{field_name}"
            )


def _resolve_exact_active_authority(
    *,
    registry: ProductionStrategyRegistry | None,
    candidate: Candidate,
    certification_decision: CertificationDecision,
    strategy_definition: CanonicalStrategyDefinition,
    now: datetime,
) -> Any:
    if not isinstance(registry, ProductionStrategyRegistry):
        raise ProductionStrategyDecisionError("PRODUCTION_STRATEGY_REGISTRY_MISSING")
    if certification_decision.decision != "CERTIFIED":
        raise ProductionStrategyDecisionError("CERTIFICATION_NOT_CERTIFIED")
    if (
        certification_decision.computed_decision_id != certification_decision.decision_id
        or certification_decision.computed_decision_fingerprint
        != certification_decision.decision_fingerprint
    ):
        raise ProductionStrategyDecisionError("CERTIFICATION_DECISION_TAMPERED")
    try:
        record = registry.find_active(
            strategy_id="",
            strategy_identity=strategy_definition.strategy_identity,
            strategy_version=strategy_definition.strategy_version,
            candidate_id=candidate.candidate_id,
            certification_decision_ref=certification_decision.decision_id,
            certification_decision_fingerprint=certification_decision.decision_fingerprint,
            evidence_fingerprint=certification_decision.evidence_fingerprint,
            now=now,
        )
    except ProductionStrategyRegistryError as exc:
        raise ProductionStrategyDecisionError(f"AUTHORITY_RESOLUTION_FAILED:{exc}") from exc
    if record is None:
        raise ProductionStrategyDecisionError("AUTHORITY_NOT_ACTIVE")
    if not record.granted_by:
        raise ProductionStrategyDecisionError("AUTHORITY_GRANTOR_MISSING")
    return record


def produce_canonical_strategy_decision_from_evidence(
    content: StrategyDecision,
    *,
    evidence: AlphaEvidence | None,
    candidate: Candidate,
    certification_decision: CertificationDecision,
    strategy_definition: CanonicalStrategyDefinition,
    strategy_decision_store: Any,
    foundation_resolver: Any,
    canonical_adapter: Any,
    symbol: str,
    evidence_identity: EvidenceIdentityV1 | None = None,
    bound_evidence_package: BoundEvidencePackage | None = None,
    research_run: ResearchRun | None = None,
    canonical_sequence: CanonicalSequence | None = None,
    evidence_ledger: Any | None = None,
    mapping_store: Any | None = None,
    authority_registry: ProductionStrategyRegistry | None = None,
    authority: Any | None = None,
    clock: Callable[[], datetime] | None = None,
) -> StrategyDecision:
    """Validate bound Research evidence and Engine content, then persist canonically.

    The evidence trace is checked against the same EvidenceIdentityV1 and
    sealed EvidencePackage whose canonical economic binding is recomputed from
    the ResearchRun, CanonicalSequence and ledger. The distinct fingerprints
    are not equated. An exact-one active Authority is resolved from the registry.
    """
    if not isinstance(content, StrategyDecision):
        raise ProductionStrategyDecisionError("STRATEGY_DECISION_CONTENT_INVALID")
    if evidence is None:
        raise ProductionStrategyDecisionError("STRATEGY_DECISION_EVIDENCE_MISSING")
    if (
        evidence_identity is None
        or bound_evidence_package is None
        or research_run is None
        or canonical_sequence is None
        or evidence_ledger is None
    ):
        raise ProductionStrategyDecisionError("CANONICAL_EVIDENCE_BINDING_INPUT_MISSING")
    if not isinstance(symbol, str) or not symbol.strip():
        raise ProductionStrategyDecisionError("STRATEGY_DECISION_SYMBOL_MISSING")
    if not isinstance(strategy_definition, CanonicalStrategyDefinition):
        raise ProductionStrategyDecisionError("STRATEGY_DEFINITION_NON_CANONICAL")

    now = (clock or (lambda: datetime.now(timezone.utc)))()
    trace_id = _require_bound_evidence_identity(
        evidence=evidence,
        evidence_identity=evidence_identity,
        bound_evidence_package=bound_evidence_package,
        research_run=research_run,
        canonical_sequence=canonical_sequence,
        evidence_ledger=evidence_ledger,
        mapping_store=mapping_store,
        candidate=candidate,
        certification_decision=certification_decision,
    )
    resolved_authority = _resolve_exact_active_authority(
        registry=authority_registry,
        candidate=candidate,
        certification_decision=certification_decision,
        strategy_definition=strategy_definition,
        now=now,
    )
    if authority is not None and getattr(authority, "authority_id", None) != resolved_authority.authority_id:
        raise ProductionStrategyDecisionError("AUTHORITY_BINDING_MISMATCH")
    if content.candidate_id != candidate.candidate_id:
        raise ProductionStrategyDecisionError("ENGINE_CANDIDATE_MISMATCH")
    if content.evidence_id != trace_id:
        raise ProductionStrategyDecisionError("ENGINE_EVIDENCE_TRACE_MISMATCH")

    try:
        economics = produce_expected_economics(evidence)
        confidence = produce_canonical_confidence(
            ConfidenceSource(
                net_edge_bps=evidence.net_edge_bps,
                ci_low_bps=evidence.ci_low,
                sample_count=evidence.sample_count,
            )
        )
        _require_engine_economics_match(
            content,
            confidence=confidence,
            economics=economics,
        )
    except ProductionStrategyDecisionError:
        raise
    except Exception as exc:  # noqa: BLE001 - producer failure is fail-closed
        raise ProductionStrategyDecisionError(
            f"STRATEGY_DECISION_PRODUCER_FAILED:{exc}"
        ) from exc
    filled = replace(
        content,
        confidence=confidence,
        expected_gross_edge_bps=economics.expected_gross_edge_bps,
        expected_cost_bps=economics.expected_cost_bps,
        expected_net_edge_bps=economics.expected_net_edge_bps,
        net_edge_ci_low_bps=economics.net_edge_ci_low_bps,
        net_edge_ci_high_bps=economics.net_edge_ci_high_bps,
    )
    return produce_canonical_strategy_decision(
        filled,
        authority=resolved_authority,
        candidate=candidate,
        certification_decision=certification_decision,
        strategy_definition=strategy_definition,
        strategy_decision_store=strategy_decision_store,
        foundation_resolver=foundation_resolver,
        canonical_adapter=canonical_adapter,
        symbol=symbol,
        clock=lambda: now,
    )
