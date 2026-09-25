"""Build canonical research-only evidence from an explicit result identity.

P2/P3 note (RCS-15B, Human Decisions D-JEV-09-P2 / D-JEV-09-P3): this module is also
the canonical home of the DecisionArtifact ATTACHMENT seam.  A DecisionArtifact is
referenced by its decision fingerprint — never copied into the evidence, never
re-interpreted, and never allowed to create qualification or candidate semantics.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from sigforge.application.research_unit_resolver import (
    ResearchUnitResolutionError,
    resolve_research_unit,
)
from sigforge.contracts.decision_artifact_v1 import (
    DecisionArtifactV1,
    decision_fingerprint,
    observation_relative_path,
)
from sigforge.contracts.research_evidence import ResearchEvidence


class ResearchEvidenceBuildError(RuntimeError):
    """Research evidence cannot be built from the supplied provenance."""


class EvidenceAttachmentError(RuntimeError):
    """A DecisionArtifact cannot be attached as an evidence reference (fail closed).

    Codes (the message always starts with one of them):

        NOT_A_DECISION_ARTIFACT            not a canonical DecisionArtifact-v1
        DECISION_ARTIFACT_FINGERPRINT_REQUIRED
        FINGERPRINT_ROLE_CONFUSION         a request/response fingerprint used as identity
        DECISION_ARTIFACT_FINGERPRINT_MISMATCH   declared value != recomputed definition C
        DECISION_ARTIFACT_REF_MISMATCH     response_ref not derived from observation identity
        RESEARCH_UNIT_NOT_LOCKED           lock artifact unresolvable / not LOCKED
        EVIDENCE_UNIT_BINDING_MISMATCH     evidence unit ref != resolved LOCKED unit
        EVIDENCE_RESULT_ANCHOR_MISMATCH    evidence not anchored to one canonical result
        EVIDENCE_FINGERPRINT_CONFLICT      an existing attachment would be overwritten
        EVIDENCE_REBUILD_INVALID           the attached evidence failed re-validation
    """


#: attachment keys (free-form label -> value maps in the frozen M2 evidence contract)
DECISION_ARTIFACT_ATTACHMENT_KEY = "jev_decision_artifact"
DECISION_ARTIFACT_REF_KEY = "jev_decision_artifact_ref"


def attach_decision_artifact(
    evidence: ResearchEvidence,
    artifact: DecisionArtifactV1,
    *,
    declared_decision_fingerprint: str,
    research_unit_lock_path: str | Path,
    admission_path: str | Path | None = None,
    dataset_root: str | Path | None = None,
    decision_key: str = DECISION_ARTIFACT_ATTACHMENT_KEY,
) -> ResearchEvidence:
    """Attach one DecisionArtifact to one ResearchEvidence as a REFERENCE only.

    The returned evidence is a NEW canonical ResearchEvidence (the attachment is
    identity-bearing: it participates in ``canonical_payload``).  The original object
    is untouched.  Nothing is written to disk, no ResearchResult/LOCK is created, and
    no qualification, candidate, certification or authority semantics are produced.

    Identity is exact and corroborated: the caller's declared fingerprint must equal
    the artifact's own definition-C fingerprint, which is recomputed here from the
    artifact payload.  Legacy/definition-A values and request/response fingerprints
    are rejected rather than promoted.

    Precondition enforced here: the evidence's research unit must be a real LOCKED
    unit resolvable by the canonical resolver.  Without that, this fails closed.
    Callers should attach when the evidence is built, so its identity is created once.
    """
    if not isinstance(artifact, DecisionArtifactV1):
        raise EvidenceAttachmentError(
            f"NOT_A_DECISION_ARTIFACT:{type(artifact).__name__}"
        )
    if evidence.research_result_id != evidence.research_result_fingerprint:
        raise EvidenceAttachmentError(
            "EVIDENCE_RESULT_ANCHOR_MISMATCH: the evidence is not anchored to exactly "
            "one canonical ResearchResult"
        )

    declared = str(declared_decision_fingerprint or "").strip().lower()
    if not declared:
        raise EvidenceAttachmentError(
            "DECISION_ARTIFACT_FINGERPRINT_REQUIRED: the attachment identity must be "
            "declared explicitly (never inferred)"
        )
    role_fingerprints = {
        artifact.request_fingerprint.lower(),
        artifact.response_fingerprint.lower(),
    }
    if declared in role_fingerprints:
        raise EvidenceAttachmentError(
            "FINGERPRINT_ROLE_CONFUSION: a request/response fingerprint is not a "
            "DecisionArtifact identity"
        )
    computed = decision_fingerprint(artifact.fingerprint_payload())
    if declared != computed:
        raise EvidenceAttachmentError(
            "DECISION_ARTIFACT_FINGERPRINT_MISMATCH: declared "
            f"{declared[:16]} != recomputed {computed[:16]}"
        )

    expected_suffix = observation_relative_path(
        artifact.request_fingerprint, artifact.response_fingerprint
    )
    if not artifact.response_ref.endswith(expected_suffix):
        raise EvidenceAttachmentError(
            "DECISION_ARTIFACT_REF_MISMATCH: response_ref is not derived from the "
            "observation identity"
        )

    try:
        unit = resolve_research_unit(
            research_unit_lock_path,
            admission_path=admission_path,
            dataset_root=dataset_root,
        )
    except ResearchUnitResolutionError as exc:
        raise EvidenceAttachmentError(f"RESEARCH_UNIT_NOT_LOCKED:{exc}") from exc
    if unit.lifecycle_state != "LOCKED":
        raise EvidenceAttachmentError(
            f"RESEARCH_UNIT_NOT_LOCKED:{unit.lifecycle_state or 'UNKNOWN'}"
        )
    if evidence.research_unit_ref != unit.research_unit_ref:
        raise EvidenceAttachmentError(
            "EVIDENCE_UNIT_BINDING_MISMATCH: evidence unit "
            f"'{evidence.research_unit_ref}' != resolved LOCKED unit "
            f"'{unit.research_unit_ref}'"
        )

    ref_key = f"{decision_key}_ref"
    merged_fingerprints = dict(evidence.evidence_fingerprints)
    if merged_fingerprints.get(decision_key) not in (None, computed):
        raise EvidenceAttachmentError(
            "EVIDENCE_FINGERPRINT_CONFLICT: an attachment under "
            f"'{decision_key}' already exists with a different value"
        )
    merged_fingerprints[decision_key] = computed
    merged_refs = dict(evidence.oos_artifact_refs)
    if merged_refs.get(ref_key) not in (None, artifact.response_ref):
        raise EvidenceAttachmentError(
            f"EVIDENCE_FINGERPRINT_CONFLICT: an attachment under '{ref_key}' already "
            "exists with a different value"
        )
    merged_refs[ref_key] = artifact.response_ref

    payload = evidence.model_dump()
    payload["evidence_fingerprints"] = merged_fingerprints
    payload["oos_artifact_refs"] = merged_refs
    try:
        return ResearchEvidence(**payload)
    except Exception as exc:  # noqa: BLE001 - malformed merge is BLOCK
        raise EvidenceAttachmentError("EVIDENCE_REBUILD_INVALID") from exc


def build_research_evidence(
    research_result_id: str,
    *,
    result_store: Any,
    producer_identity: str,
    produced_at_utc: str = "",
) -> ResearchEvidence:
    """Resolve exactly one canonical ResearchResult, then project it."""
    if not str(research_result_id or "").strip():
        raise ResearchEvidenceBuildError("RESEARCH_RESULT_REF_MISSING")
    try:
        result = result_store.find_by_id(research_result_id)
    except Exception as exc:  # noqa: BLE001 - boundary is fail-closed
        raise ResearchEvidenceBuildError("RESEARCH_RESULT_UNRESOLVED") from exc
    if result.research_result_id != research_result_id:
        raise ResearchEvidenceBuildError("RESEARCH_RESULT_ID_MISMATCH")
    try:
        return ResearchEvidence.from_research_result(
            result,
            producer_identity=producer_identity,
            produced_at_utc=produced_at_utc,
        )
    except Exception as exc:  # noqa: BLE001 - malformed input is BLOCK
        raise ResearchEvidenceBuildError("RESEARCH_EVIDENCE_INVALID") from exc
