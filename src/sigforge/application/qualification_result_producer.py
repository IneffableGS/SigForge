"""QualificationResult producer (HG-QR-02/04/05, Phase D).

Assembles the canonical QualificationResult from EXISTING research artifacts:

* research unit identity/lock (admission contract v1)
* ClaimVerdict provenance (claim plane)
* unit-level frozen evaluation contract reference
* OOS / robustness / replication / multiplicity artifacts (existence +
  integrity verified mechanically; missing -> NOT_RUN; integrity mismatch ->
  FAIL)

The producer has NO authority to invent alpha evidence, declare missing
artifacts PASS, or redefine statistical semantics. Overall status mapping
(HG-QR-05/06):

    QUALIFIED    = claim CLAIMED AND all four criteria PASS AND unit locked
    INSUFFICIENT = claim INSUFFICIENT (existing ClaimStatus semantics)
    NOT_QUALIFIED= everything else (NOT_CLAIMED / FALSIFIED / any FAIL / any
                   NOT_RUN / unlocked unit)
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from sigforge.contracts.qualification_result import (
    QUALIFICATION_CRITERIA,
    CriterionArtifactRef,
    QualificationResult,
)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_qualification_result(
    *,
    research_unit_ref: str,
    research_unit_identity_sha256: str,
    research_unit_lock_sha256: str = "",
    hypothesis_ref: str,
    evaluation_contract_ref: str,
    claim_verdict_fingerprint: str,
    claim_status: str,
    criterion_artifacts: dict[str, tuple[str, str]] | None = None,
    evidence_refs: dict[str, str] | None = None,
    multiplicity_governance: Any | None = None,
    producer_identity: str,
    produced_at_utc: str = "",
) -> QualificationResult | None:
    """Assemble + verify + bind; ``None`` on malformed fail-closed input."""
    artifacts = dict(criterion_artifacts or {})
    criterion_results: dict[str, str] = {}
    resolved: dict[str, CriterionArtifactRef] = {}
    for name in QUALIFICATION_CRITERIA:
        entry = artifacts.get(name)
        if entry is None:
            criterion_results[name] = "NOT_RUN"
            continue
        ref, declared_sha = str(entry[0]), str(entry[1])
        try:
            actual = _sha256_file(Path(ref))
        except OSError:
            criterion_results[name] = "NOT_RUN"
            continue
        if actual != declared_sha:
            criterion_results[name] = "FAIL"
            continue
        criterion_results[name] = "PASS"
        resolved[name] = CriterionArtifactRef(ref=ref, sha256=declared_sha)

    # RG-05 integration: a provided multiplicity governance object governs the
    # "multiplicity" criterion (VERIFIED/NOT_REQUIRED -> PASS; BLOCKED -> FAIL;
    # DECLARED/COMPUTED -> NOT_RUN until independently verified). Without it the
    # artifact-based behaviour is unchanged (fail-closed at the authority).
    if multiplicity_governance is not None:
        m_status = getattr(multiplicity_governance, "status", None)
        if m_status in ("VERIFIED", "NOT_REQUIRED"):
            criterion_results["multiplicity"] = "PASS"
        elif m_status == "BLOCKED":
            criterion_results["multiplicity"] = "FAIL"
        else:
            criterion_results["multiplicity"] = "NOT_RUN"

    claim = str(claim_status)
    if claim not in ("CLAIMED", "NOT_CLAIMED", "INSUFFICIENT", "FALSIFIED"):
        return None
    all_pass = all(criterion_results[name] == "PASS" for name in QUALIFICATION_CRITERIA)
    locked = bool(research_unit_lock_sha256)
    if claim == "CLAIMED" and all_pass and locked:
        status = "QUALIFIED"
    elif claim == "INSUFFICIENT":
        status = "INSUFFICIENT"
    else:
        status = "NOT_QUALIFIED"

    try:
        return QualificationResult(
            research_unit_ref=research_unit_ref,
            research_unit_identity_sha256=research_unit_identity_sha256,
            research_unit_lock_sha256=research_unit_lock_sha256,
            hypothesis_ref=hypothesis_ref,
            evaluation_contract_ref=evaluation_contract_ref,
            claim_verdict_fingerprint=claim_verdict_fingerprint,
            claim_status=claim,  # type: ignore[arg-type]
            criterion_artifacts=resolved,
            criterion_results=criterion_results,
            qualification_status=status,  # type: ignore[arg-type]
            evidence_refs=dict(evidence_refs or {}),
            producer_identity=producer_identity,
            produced_at_utc=produced_at_utc,
        )
    except Exception:
        return None
