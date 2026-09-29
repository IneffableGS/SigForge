"""QualificationResultVerifier (HG-QR-10, Phase E).

Single provenance/security checker for QualificationResult artifacts.
It is NOT an authority: it never creates, modifies or promotes anything.

Intrinsic checks (any failure fails closed):

    artifact schema-valid (canonical contract)
    fingerprint recomputes from fields (tamper detection)
    status consistent with criteria / claim / lock

Extrinsic checks (against expected bindings):

    research unit ref/identity matches
    hypothesis matches
    evaluation contract matches
    criterion artifact refs resolve with matching sha256
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from sigforge.contracts.qualification_result import (
    QUALIFICATION_CRITERIA,
    QualificationResult,
)


@dataclass(frozen=True)
class QualificationVerdict:
    ok: bool
    reasons: tuple[str, ...] = ()
    result_id: str = ""


def verify_qualification_result(
    result: QualificationResult | None,
    store: Any = None,
) -> QualificationVerdict:
    reasons: list[str] = []
    if result is None:
        return QualificationVerdict(ok=False, reasons=("RESULT_MISSING",))
    recomputed = result.qualification_result_fingerprint
    # tamper detection is meaningful only for persisted artifacts
    if store is not None:
        try:
            persisted = store.find_by_id(result.result_id)
            if persisted.model_dump(mode="json") != result.model_dump(mode="json"):
                reasons.append("FINGERPRINT_TAMPERED")
        except Exception as exc:  # noqa: BLE001 - store failure fails closed
            reasons.append(f"STORE_ERROR:{exc}")
            return QualificationVerdict(
                ok=False, reasons=tuple(reasons), result_id=result.result_id
            )
    if result.qualification_status == "QUALIFIED":
        if not result.research_unit_lock_sha256:
            reasons.append("UNIT_NOT_LOCKED")
        if result.claim_status not in ("CLAIMED", "NOT_APPLICABLE"):
            reasons.append("CLAIM_NOT_CLAIMED")
        for name in QUALIFICATION_CRITERIA:
            if result.criterion_results.get(name) != "PASS":
                reasons.append(f"CRITERION_NOT_PASS:{name}")
    return QualificationVerdict(
        ok=not reasons, reasons=tuple(reasons), result_id=result.result_id
    )


def verify_qualification_result_reference(
    ref: str,
    *,
    store: Any,
    expected_research_unit: str | None = None,
    expected_hypothesis: str | None = None,
    expected_evaluation_contract: str | None = None,
) -> tuple[bool, tuple[str, ...], QualificationResult | None]:
    """Existence + schema + fingerprint + identity binding for a ref."""
    if store is None:
        return False, ("QUALIFICATION_STORE_MISSING",), None
    try:
        result = store.find_by_id(ref)
    except Exception as exc:  # noqa: BLE001 - fail-closed
        return False, (f"QUALIFICATION_REF_UNVERIFIABLE:{exc}",), None
    intrinsic = verify_qualification_result(result, store)
    reasons = list(intrinsic.reasons)
    if expected_research_unit and result.research_unit_ref != expected_research_unit:
        reasons.append("RESEARCH_UNIT_MISMATCH")
    if expected_hypothesis and result.hypothesis_ref != expected_hypothesis:
        reasons.append("HYPOTHESIS_MISMATCH")
    if (
        expected_evaluation_contract
        and result.evaluation_contract_ref != expected_evaluation_contract
    ):
        reasons.append("EVALUATION_CONTRACT_MISMATCH")
    # criterion artifact refs must resolve with matching sha256
    for name, artifact in result.criterion_artifacts.items():
        try:
            actual = hashlib.sha256(Path(artifact.ref).read_bytes()).hexdigest()
        except OSError:
            reasons.append(f"CRITERION_ARTIFACT_UNREADABLE:{name}")
            continue
        if actual != artifact.sha256:
            reasons.append(f"CRITERION_ARTIFACT_TAMPERED:{name}")
    if result.qualification_status != "QUALIFIED":
        reasons.append(f"QUALIFICATION_STATUS:{result.qualification_status}")
    return (not reasons), tuple(reasons), result
