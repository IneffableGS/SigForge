"""Provenance/security checker for MeasurementQualificationResult artifacts.

Intrinsic checks: schema-valid contract, fingerprint recomputation, tamper
detection against the persisted artifact.

Extrinsic checks: the artifact must still resolve against the real canonical
stores (ResearchEvidence / ResearchResult / ResearchRun + CanonicalSequence) and
keep the measurement-only boundaries — claim-plane criteria NOT_APPLICABLE, no
ClaimVerdict, no ``QUALIFIED`` without an authorized threshold.

It is NOT an authority: it never creates, modifies or promotes anything, and it
never feeds Candidate or Certification.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sigforge.contracts.measurement_qualification_result import (
    CLAIM_PLANE_CRITERIA,
    MeasurementQualificationResult,
)


@dataclass(frozen=True)
class MeasurementQualificationVerdict:
    ok: bool
    reasons: tuple[str, ...] = ()
    measurement_qualification_result_id: str = ""


def verify_measurement_qualification_result(
    result: MeasurementQualificationResult | None,
    store: Any = None,
) -> MeasurementQualificationVerdict:
    """Intrinsic verification (schema is already enforced by the contract)."""
    if result is None:
        return MeasurementQualificationVerdict(ok=False, reasons=("RESULT_MISSING",))
    reasons: list[str] = []
    if result.measurement_qualification_result_id != result.qualification_fingerprint:
        reasons.append("FINGERPRINT_MISMATCH")
    if store is not None:
        try:
            persisted = store.find_by_id(result.measurement_qualification_result_id)
            if persisted.model_dump(mode="json") != result.model_dump(mode="json"):
                reasons.append("FINGERPRINT_TAMPERED")
        except Exception as exc:  # noqa: BLE001 - store failure fails closed
            return MeasurementQualificationVerdict(
                ok=False,
                reasons=(f"STORE_ERROR:{exc}",),
                measurement_qualification_result_id=result.measurement_qualification_result_id,
            )
    # the claim plane is never referenced, never claimed and never substitutable
    for name in CLAIM_PLANE_CRITERIA:
        if result.criterion_results.get(name) != "NOT_APPLICABLE":
            reasons.append(f"CLAIM_PLANE_CRITERION_NOT_NOT_APPLICABLE:{name}")
    if result.qualification_status == "QUALIFIED" and not result.threshold_authority:
        reasons.append("QUALIFIED_WITHOUT_AUTHORIZED_THRESHOLD")
    return MeasurementQualificationVerdict(
        ok=not reasons,
        reasons=tuple(reasons),
        measurement_qualification_result_id=result.measurement_qualification_result_id,
    )


def verify_measurement_qualification_reference(
    ref: str,
    *,
    store: Any,
    evidence_store: Any,
    result_store: Any,
    run_store: Any,
    expected_research_unit: str | None = None,
    expected_hypothesis: str | None = None,
    expected_dataset_identity_fingerprint: str | None = None,
) -> tuple[bool, tuple[str, ...], MeasurementQualificationResult | None]:
    """Existence + schema + fingerprint + full upstream binding for one ref."""
    if store is None:
        return False, ("MEASUREMENT_QUALIFICATION_STORE_MISSING",), None
    try:
        result = store.find_by_id(ref)
    except Exception as exc:  # noqa: BLE001 - fail-closed
        return False, (f"MEASUREMENT_QUALIFICATION_REF_UNVERIFIABLE:{exc}",), None
    intrinsic = verify_measurement_qualification_result(result, store)
    reasons = list(intrinsic.reasons)
    if expected_research_unit and result.research_unit_ref != expected_research_unit:
        reasons.append("RESEARCH_UNIT_MISMATCH")
    if expected_hypothesis and result.hypothesis_ref != expected_hypothesis:
        reasons.append("HYPOTHESIS_MISMATCH")
    if (
        expected_dataset_identity_fingerprint
        and result.dataset_identity_fingerprint != expected_dataset_identity_fingerprint
    ):
        reasons.append("DATASET_IDENTITY_MISMATCH")
    try:
        evidence = evidence_store.find_by_id(result.research_evidence_id)
        upstream_result = result_store.find_by_id(result.research_result_id)
        run = run_store.find_run(result.research_run_id)
    except Exception as exc:  # noqa: BLE001 - unresolved upstream fails closed
        return False, (*reasons, f"UPSTREAM_UNRESOLVED:{exc}"), result
    if evidence.research_result_id != upstream_result.research_result_id:
        reasons.append("EVIDENCE_RESULT_MISMATCH")
    if evidence.dataset_identity_fingerprint != result.dataset_identity_fingerprint:
        reasons.append("EVIDENCE_DATASET_MISMATCH")
    if upstream_result.research_run_id != result.research_run_id:
        reasons.append("RESULT_RUN_MISMATCH")
    if upstream_result.dataset_identity_fingerprint != result.dataset_identity_fingerprint:
        reasons.append("RESULT_DATASET_MISMATCH")
    if run.research_unit_ref != result.research_unit_ref:
        reasons.append("RUN_UNIT_MISMATCH")
    if run.hypothesis_identity.mapping_fingerprint != result.hypothesis_mapping_fingerprint:
        reasons.append("RUN_HYPOTHESIS_MAPPING_MISMATCH")
    if run.dataset_identity.dataset_identity_fingerprint != (
        result.dataset_identity_fingerprint
    ):
        reasons.append("RUN_DATASET_MISMATCH")
    if run.sequence_ref.sequence_id != result.measurement_observation_identity:
        reasons.append("OBSERVATION_IDENTITY_MISMATCH")
    return (not reasons), tuple(reasons), result
