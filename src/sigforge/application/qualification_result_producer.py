"""QualificationResult producer (HG-QR-02/04/05, Phase D).

Assembles the canonical QualificationResult from EXISTING research artifacts:

* research unit identity/lock (admission contract v1)
* ClaimVerdict provenance (claim plane)
* unit-level frozen evaluation contract reference
* OOS / robustness / replication / multiplicity artifacts (existence +
  integrity verified mechanically; missing -> NOT_RUN; integrity mismatch ->
  FAIL)

Criterion status also follows the adopted qualification wiring policy
(DEC-VS02I-CRITERION-WIRING-POLICY-2026-10-01, Option B + the explicit `oos`
ownership clause):

    oos           the claim verdict owns it: PASS only for claim CLAIMED plus
                  artifact integrity; otherwise NOT_RUN
    robustness    artifact integrity + a declared `criterion_status` + a
                  positive, source-bound verification record
    multiplicity  the MultiplicityGovernance status plus a positive
                  verification record
    replication   artifact integrity + a declared `criterion_status` + a
                  positive, source-bound verification record

No contract, schema, fingerprint, identity or threshold is changed here; the
policy is applied at the consumer layer only.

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
import json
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
    criterion_verifications: dict[str, str] | None = None,
    evidence_refs: dict[str, str] | None = None,
    multiplicity_governance: Any | None = None,
    producer_identity: str,
    produced_at_utc: str = "",
) -> QualificationResult | None:
    """Assemble + verify + bind; ``None`` on malformed fail-closed input."""
    claim = str(claim_status)
    if claim not in ("CLAIMED", "NOT_CLAIMED", "INSUFFICIENT", "FALSIFIED"):
        return None

    from sigforge.application.qualification_result_verifier import (
        MULTIPLICITY_VERIFICATION_KIND,
        REPLICATION_VERIFICATION_KIND,
        ROBUSTNESS_VERIFICATION_KIND,
        CriterionVerificationError,
        load_criterion_verification,
    )

    artifacts = dict(criterion_artifacts or {})
    verifications = dict(criterion_verifications or {})
    criterion_results: dict[str, str] = {}
    resolved: dict[str, CriterionArtifactRef] = {}

    def _integrity(name: str) -> tuple[str, str, str]:
        """(status, ref, declared_sha256) for the artifact supplied for ``name``."""
        entry = artifacts.get(name)
        if entry is None:
            return "NOT_RUN", "", ""
        ref, declared_sha = str(entry[0]), str(entry[1])
        try:
            actual = _sha256_file(Path(ref))
        except OSError:
            return "NOT_RUN", ref, declared_sha
        if actual != declared_sha:
            return "FAIL", ref, declared_sha
        return "PASS", ref, declared_sha

    def _declared_verdict(ref: str) -> tuple[str | None, str]:
        """(declared criterion_status, artifact content_fingerprint)."""
        try:
            payload = json.loads(Path(ref).read_text(encoding="utf-8"))
        except Exception:  # noqa: BLE001 - unreadable artifact carries no verdict
            return None, ""
        if not isinstance(payload, dict):
            return None, ""
        declared = payload.get("criterion_status")
        status = str(declared) if declared in ("PASS", "FAIL", "NOT_RUN") else None
        return status, str(payload.get("content_fingerprint") or "")

    def _verification_positive(
        ref: str | None, kind: str, *, source_fingerprint: str | None = None
    ) -> bool:
        if not ref:
            return False
        try:
            record = load_criterion_verification(ref)
        except CriterionVerificationError:
            return False
        if str(record.get("kind") or "") != kind:
            return False
        if str((record.get("comparison") or {}).get("outcome") or "") != "VERIFIED":
            return False
        if source_fingerprint is not None:
            return str(record.get("source_content_fingerprint") or "") == source_fingerprint
        return True

    for name in QUALIFICATION_CRITERIA:
        status, ref, declared_sha = _integrity(name)

        if name == "replication":
            # R2 temporal replication (VS-02T2 U4 A5). Same fail-closed shape as `robustness`:
            # the artifact must declare its verdict AND a positive verification record must be
            # bound to that artifact's content fingerprint. Wiring the capability is NOT evidence
            # of the criterion: a missing artifact, a legacy artifact (no `criterion_status`), a
            # missing/mismatched record or an integrity failure all fall back to NOT_RUN / FAIL.
            if status != "PASS":
                criterion_results[name] = status
                continue
            declared, fingerprint = _declared_verdict(ref)
            if declared is None:
                criterion_results[name] = "NOT_RUN"
            elif declared == "FAIL":
                criterion_results[name] = "FAIL"
            elif declared != "PASS":
                criterion_results[name] = "NOT_RUN"
            elif _verification_positive(
                verifications.get(name),
                REPLICATION_VERIFICATION_KIND,
                source_fingerprint=fingerprint,
            ):
                criterion_results[name] = "PASS"
                resolved[name] = CriterionArtifactRef(ref=ref, sha256=declared_sha)
            else:
                criterion_results[name] = "NOT_RUN"
            continue

        if name == "oos":
            # Ownership clause: the claim verdict owns `oos`; the measurement artifact is evidence.
            if claim != "CLAIMED":
                criterion_results[name] = "NOT_RUN"
                continue
            criterion_results[name] = status
            if status == "PASS":
                resolved[name] = CriterionArtifactRef(ref=ref, sha256=declared_sha)
            continue

        if name == "robustness":
            if status != "PASS":
                criterion_results[name] = status
                continue
            declared, fingerprint = _declared_verdict(ref)
            if declared is None:
                criterion_results[name] = "NOT_RUN"
            elif declared == "FAIL":
                criterion_results[name] = "FAIL"
            elif declared != "PASS":
                criterion_results[name] = "NOT_RUN"
            elif _verification_positive(
                verifications.get(name),
                ROBUSTNESS_VERIFICATION_KIND,
                source_fingerprint=fingerprint,
            ):
                criterion_results[name] = "PASS"
                resolved[name] = CriterionArtifactRef(ref=ref, sha256=declared_sha)
            else:
                criterion_results[name] = "NOT_RUN"
            continue

        if name == "multiplicity":
            m_status = (
                getattr(multiplicity_governance, "status", None)
                if multiplicity_governance is not None
                else None
            )
            if m_status == "BLOCKED":
                criterion_results[name] = "FAIL"
            elif m_status not in ("VERIFIED", "NOT_REQUIRED"):
                criterion_results[name] = "NOT_RUN"
            elif _verification_positive(
                verifications.get(name), MULTIPLICITY_VERIFICATION_KIND
            ):
                criterion_results[name] = "PASS"
                if status == "PASS":
                    resolved[name] = CriterionArtifactRef(ref=ref, sha256=declared_sha)
            else:
                criterion_results[name] = "NOT_RUN"
            continue

        criterion_results[name] = "NOT_RUN"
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
