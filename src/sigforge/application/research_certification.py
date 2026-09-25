"""Generic certification entry - unique final certification authority.

Produces an immutable CertificationDecision from a sealed research evidence
package. Statistical thresholds are NOT lowered: CI-low >= 22 bps,
n >= 50, expected net edge > 0, plus explicit OOS/Robustness/Replication/
Multiplicity/Evidence/Provenance criteria. Missing/invalid criteria,
fingerprints, or provenance never produce CERTIFIED.

Qualification tightening (DEC-CERTAUTH-2026-09-16 / CHG-2026-09-015):
qualification-backed criteria (oos/robustness/replication/multiplicity) can
never PASS from producer declaration alone - a missing/unverifiable
qualification_result_ref forces NOT_RUN; integrity criteria require
mechanical_checks (recomputed by the canonical EvidencePackage model).
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.canonical_serialization import fingerprint as canonical_fingerprint
from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
    PRODUCTION_MIN_EDGE_BPS,
)

DEFAULT_RULES_VERSION = "cert-v1"
DEFAULT_MIN_SAMPLES = 50

# Criteria that require a verifiable QualificationResult reference to be PASS.
_QUALIFICATION_BACKED_CRITERIA = ("oos", "robustness", "replication", "multiplicity")
# Criteria that require mechanically recomputed package checks to be PASS.
_MECHANICAL_CRITERIA = ("evidence_integrity", "provenance_integrity")

# HG-04 (Human Gate, APPROVED, H-1 = B): the economic evidence must be a
# declared DIRECTIONAL_TRADE_EDGE. The type is a *type identity*: it never
# replaces, relaxes or re-derives the economic thresholds (22 bps / n>=50 /
# net>0 stay byte-for-byte unchanged). Missing / unknown / other types FAIL.
_EVIDENCE_TYPE_CRITERION = "evidence_type_directional"


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(package: dict) -> str:
    return json.dumps(package, sort_keys=True, separators=(",", ":"))


def _criterion(package: dict, name: str) -> str:
    value = (package.get("criteria") or {}).get(name)
    return value if value in {"PASS", "FAIL", "NOT_RUN", "INVALID"} else "INVALID"


def evaluate_certification(
    package: dict,
    *,
    min_net_ci_low_bps: float = PRODUCTION_MIN_EDGE_BPS,
    min_samples: int = DEFAULT_MIN_SAMPLES,
    rules_version: str = DEFAULT_RULES_VERSION,
    evidence_type_verified: str | None = None,
) -> CertificationDecision:
    """Evaluate a sealed evidence package into an immutable decision.

    ``evidence_type_verified`` is an ALREADY-VERIFIED value supplied by the
    authority entry point (``evaluate_evidence_package``), which resolves it
    from the bound ledger evidence. It defaults to ``None``, i.e. fail-closed:
    a caller that does not supply a verified type can never PASS the economic
    evidence-type criterion (HG-04, Human Gate APPROVED).
    """
    fingerprint = package.get("evidence_fingerprint")
    if not fingerprint or len(fingerprint) != 64:
        return _invalid(package, "evidence_fingerprint missing or malformed")
    candidate_id = str(package.get("candidate_id") or "")
    research_run_id = str(package.get("research_run_id") or "")
    hypothesis_id = str(package.get("hypothesis_id") or "")
    if not (candidate_id and research_run_id and hypothesis_id):
        return _invalid(package, "candidate/research_run/hypothesis identity incomplete")

    # DEC-CERTAUTH-2026-09-16 / CHG-2026-09-015 (Human Gate, 2026-09-16):
    # qualification-backed criteria can never PASS on producer declaration.
    # A missing or unverifiable QualificationResult reference forces NOT_RUN,
    # which makes the decision NOT_CERTIFIED. Integrity criteria are only
    # accepted when the package carries mechanical checks (recomputed by the
    # canonical EvidencePackage model), never producer self-attestation.
    qualification_ref = str(package.get("qualification_result_ref") or "").strip()
    mechanical = package.get("mechanical_checks") or {}
    mechanical_ok = (
        isinstance(mechanical, dict)
        and len(mechanical) > 0
        and all(value is True for value in mechanical.values())
    )
    raw_criteria: dict[str, str] = {
        name: _criterion(package, name)
        for name in (
            "oos",
            "robustness",
            "replication",
            "multiplicity",
            "evidence_integrity",
            "provenance_integrity",
        )
    }
    criteria_results: dict[str, str] = {}
    for name, value in raw_criteria.items():
        if name in _QUALIFICATION_BACKED_CRITERIA and value == "PASS" and not qualification_ref:
            value = "NOT_RUN"
        if name in _MECHANICAL_CRITERIA and value == "PASS" and not mechanical_ok:
            value = "NOT_RUN"
        criteria_results[name] = value
    numbers = package.get("numbers") or {}
    net_ci_low = numbers.get("net_ci_low_bps")
    sample_count = numbers.get("sample_count")
    net_edge = numbers.get("net_edge_bps")
    ci_ok = isinstance(net_ci_low, (int, float)) and net_ci_low >= min_net_ci_low_bps
    n_ok = isinstance(sample_count, int) and sample_count >= min_samples
    net_ok = isinstance(net_edge, (int, float)) and net_edge > 0
    criteria_results["ci_low_ge_22bps"] = "PASS" if ci_ok else "FAIL"
    criteria_results["n_ge_50"] = "PASS" if n_ok else "FAIL"
    criteria_results["net_gt_0"] = "PASS" if net_ok else "FAIL"

    # HG-04 (Human Gate APPROVED): economic evidence must be a declared and
    # verified DIRECTIONAL_TRADE_EDGE. This is an ADDITIONAL, independent
    # criterion -- it neither replaces nor weakens ci_low_ge_22bps / n_ge_50 /
    # net_gt_0, whose values and comparison semantics are unchanged.
    criteria_results[_EVIDENCE_TYPE_CRITERION] = (
        "PASS" if evidence_type_verified == DIRECTIONAL_TRADE_EDGE else "FAIL"
    )

    reasons: list[str] = []
    for name, value in criteria_results.items():
        if value != "PASS":
            reasons.append(f"{name}={value}")
    decision = "CERTIFIED" if not reasons else "NOT_CERTIFIED"
    identity_payload = {
        "fingerprint_target": "certification_decision_v1",
        "candidate_id": candidate_id,
        "research_run_id": research_run_id,
        "hypothesis_id": hypothesis_id,
        "decision": decision,
        "decision_reason": "; ".join(reasons) if reasons else "all criteria PASS",
        "criteria_results": dict(sorted(criteria_results.items())),
        "evidence_fingerprint": fingerprint,
        "certification_rules_version": rules_version,
        "certification_input_fingerprint": _sha256_text(_canonical(package)),
    }
    decision_id = canonical_fingerprint(identity_payload)
    decision_fingerprint = canonical_fingerprint(
        {
            "fingerprint_target": "certification_decision_integrity_v1",
            "decision_id": decision_id,
            "decision": decision,
            "criteria_results": dict(sorted(criteria_results.items())),
        }
    )
    return CertificationDecision(
        candidate_id=candidate_id,
        research_run_id=research_run_id,
        hypothesis_id=hypothesis_id,
        decision=decision,
        decision_reason="; ".join(reasons) if reasons else "all criteria PASS",
        criteria_results=criteria_results,
        evidence_fingerprint=fingerprint,
        certification_rules_version=rules_version,
        decision_id=decision_id,
        decision_fingerprint=decision_fingerprint,
        decision_timestamp_utc=CertificationDecision.now_utc(),
        certification_input_fingerprint=_sha256_text(_canonical(package)),
    )


def _default_evidence_ledger():
    """The default evaluation ledger holding ``alpha_validation`` rows.

    Returns ``None`` when the ledger does not exist. ``EvaluationLedger``'s
    constructor creates the file, and this authority must stay side-effect
    free, so an absent ledger is reported as unresolvable (fail-closed) rather
    than created.
    """
    from pathlib import Path

    from sigforge.layer7_evolution.ledger import EvaluationLedger

    path = Path("data") / "sigforge_evaluation.db"
    if not path.is_file():
        return None
    return EvaluationLedger(path)


def _verified_evidence_type(package: Any, ledger: Any | None = None) -> str | None:
    """Resolve the declared ``evidence_type`` from the BOUND ledger evidence.

    HG-04 (Human Gate APPROVED): the authority must never trust a
    caller-supplied string. The type is read from the ``alpha_validation``
    ledger rows bound to this package through ``alpha_validation_trace_ids``.

    Fail-closed: no trace ids / no ledger / no matching row / empty declaration
    all return ``None``, which makes the economic evidence-type criterion FAIL
    and the decision NOT_CERTIFIED.
    """
    trace_ids = tuple(getattr(package, "alpha_validation_trace_ids", ()) or ())
    if not trace_ids:
        return None
    try:
        active = ledger if ledger is not None else _default_evidence_ledger()
        if active is None:
            return None
        rows = active.by_kind("alpha_validation") or []
    except Exception:  # noqa: BLE001 - fail-closed on any ledger error
        return None
    wanted = {str(value) for value in trace_ids}
    for row in rows:
        if str(row.get("trace_id") or "") not in wanted:
            continue
        payload = row.get("payload") or {}
        declared = str(payload.get("evidence_type") or "")
        if declared:
            return declared
    return None


def evaluate_evidence_package(
    package: "EvidencePackage",
    *,
    qualification_store: Any | None = None,
    evidence_ledger: Any | None = None,
) -> CertificationDecision:
    """Authority entry for a canonical sealed EvidencePackage.

    Binds the package's mechanically derived criteria/numbers into the
    authority payload. The EvidencePackage fingerprint target is locked by
    DEC-CERTAUTH-2026-09-16 (Human Gate): evidence_fingerprint ==
    SHA256(canonical sealed EvidencePackage payload).

    HG-QR-10 (2026-09-17): a non-empty ``qualification_result_ref`` is only
    honored when the referenced QualificationResult artifact verifies
    (existence + schema + fingerprint + research unit/hypothesis/evaluation
    contract binding + criterion artifacts). Any verification failure downgrades
    the reference to empty, which forces the qualification-backed criteria to
    NOT_RUN and the decision to NOT_CERTIFIED.

    HG-04 (Human Gate, APPROVED): the declared economic-evidence type is
    resolved from the bound ledger evidence (never from a caller-supplied
    string). Any resolution failure leaves it unverified, which FAILS the
    economic evidence-type criterion and the decision is NOT_CERTIFIED.
    """
    from sigforge.application.qualification_result_verifier import (
        verify_qualification_result_reference,
    )
    from sigforge.application.qualification_result_store import (
        QualificationResultStore,
    )

    authority = package.to_authority_package()
    ref = str(authority.get("qualification_result_ref") or "")
    if ref:
        store = (
            qualification_store
            if qualification_store is not None
            else QualificationResultStore.default()
        )
        ok, _reasons, _result = verify_qualification_result_reference(
            ref,
            store=store,
            expected_research_unit=package.research_unit_id or None,
            expected_hypothesis=package.hypothesis_id,
            expected_evaluation_contract=package.evaluation_contract_ref or None,
        )
        if not ok:
            authority["qualification_result_ref"] = ""
    evidence_type = _verified_evidence_type(package, evidence_ledger)
    return evaluate_certification(
        authority,
        min_net_ci_low_bps=PRODUCTION_MIN_EDGE_BPS,
        min_samples=DEFAULT_MIN_SAMPLES,
        evidence_type_verified=evidence_type,
    )


def min_samples_default() -> int:
    return DEFAULT_MIN_SAMPLES

def _invalid(package: dict, reason: str) -> CertificationDecision:
    fingerprint = package.get("evidence_fingerprint")
    if not isinstance(fingerprint, str) or len(fingerprint) != 64:
        fingerprint = "0" * 64
    rules_version = str(package.get("rules_version") or DEFAULT_RULES_VERSION)
    input_fingerprint = _sha256_text(_canonical(package))
    identity_payload = {
        "fingerprint_target": "certification_decision_v1",
        "candidate_id": str(package.get("candidate_id") or "unknown"),
        "research_run_id": str(package.get("research_run_id") or "unknown"),
        "hypothesis_id": str(package.get("hypothesis_id") or "unknown"),
        "decision": "INVALID",
        "decision_reason": reason,
        "criteria_results": {},
        "evidence_fingerprint": fingerprint,
        "certification_rules_version": rules_version,
        "certification_input_fingerprint": input_fingerprint,
    }
    decision_id = canonical_fingerprint(identity_payload)
    decision_fingerprint = canonical_fingerprint(
        {
            "fingerprint_target": "certification_decision_integrity_v1",
            "decision_id": decision_id,
            "decision": "INVALID",
            "criteria_results": {},
        }
    )
    decision = CertificationDecision(
        candidate_id=str(package.get("candidate_id") or "unknown"),
        research_run_id=str(package.get("research_run_id") or "unknown"),
        hypothesis_id=str(package.get("hypothesis_id") or "unknown"),
        decision="INVALID",
        decision_reason=reason,
        criteria_results={},
        evidence_fingerprint=fingerprint,
        certification_rules_version=rules_version,
        decision_id=decision_id,
        decision_fingerprint=decision_fingerprint,
        decision_timestamp_utc=CertificationDecision.now_utc(),
        certification_input_fingerprint=input_fingerprint,
    )
    return decision


def write_decision(decision: CertificationDecision, target: str | Path) -> Path:
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"refusing to overwrite decision artifact: {path}")
    path.write_text(decision.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_decision(path: str | Path) -> CertificationDecision:
    return CertificationDecision.model_validate_json(Path(path).read_text(encoding="utf-8"))
