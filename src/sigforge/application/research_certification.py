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

M02 LEGACY (Human Gate APPROVED): the numbers-based 22/net path below is legacy
compatibility only. Canonical Economic Truth is EconomicModel -> EconomicQualified;
when economic_qualified is supplied it owns ci_low_ge_22bps / net_gt_0.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.canonical_serialization import fingerprint as canonical_fingerprint, is_hex64
from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
    PRODUCTION_MIN_EDGE_BPS,
)

DEFAULT_RULES_VERSION = "cert-v1"
DEFAULT_MIN_SAMPLES = 50
# Sentinels: the authority entry resolves these itself unless a caller injects them.
_FROM_REGISTRY = object()
_FROM_FIRST_LIVE_RUNG = object()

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


def _eligibility_allows(candidate_eligibility) -> bool:
    """None preserves legacy evaluation (pre-migration compat)."""
    if candidate_eligibility is None:
        return True
    if isinstance(candidate_eligibility, bool):
        return bool(candidate_eligibility)
    if isinstance(candidate_eligibility, dict):
        return bool(candidate_eligibility.get("eligible")) is True
    return bool(getattr(candidate_eligibility, "eligible", False)) is True


def _eligibility_detail(candidate_eligibility) -> str:
    rq = getattr(candidate_eligibility, "research_verdict", "?")
    eq = getattr(candidate_eligibility, "economic_verdict", "?")
    ef = getattr(candidate_eligibility, "execution_verdict", "?")
    if isinstance(candidate_eligibility, dict):
        rq = candidate_eligibility.get("research_verdict", rq)
        eq = candidate_eligibility.get("economic_verdict", eq)
        ef = candidate_eligibility.get("execution_verdict", ef)
    return f"research={rq},economic={eq},execution={ef}"


def _not_certified_on_ineligible(package: dict, rules_version: str, detail: str):
    """Eligibility failure is NOT_CERTIFIED (never INVALID, never CERTIFIED)."""
    from sigforge.contracts.certification_decision import CertificationDecision as _CD
    fingerprint = package.get("evidence_fingerprint")
    if not isinstance(fingerprint, str) or len(fingerprint) != 64:
        fingerprint = "0" * 64
    reason = f"CANDIDATE_ELIGIBILITY_NOT_SATISFIED:{detail}"
    criteria_results = {"candidate_eligibility": "FAIL"}
    input_fingerprint = _sha256_text(_canonical(package))
    identity_payload = {
        "fingerprint_target": "certification_decision_v1",
        "candidate_id": str(package.get("candidate_id") or "unknown"),
        "research_run_id": str(package.get("research_run_id") or "unknown"),
        "hypothesis_id": str(package.get("hypothesis_id") or "unknown"),
        "decision": "NOT_CERTIFIED",
        "decision_reason": reason,
        "criteria_results": dict(sorted(criteria_results.items())),
        "evidence_fingerprint": fingerprint,
        "certification_rules_version": str(rules_version or DEFAULT_RULES_VERSION),
        "certification_input_fingerprint": input_fingerprint,
    }
    decision_id = canonical_fingerprint(identity_payload)
    decision_fingerprint = canonical_fingerprint(
        {
            "fingerprint_target": "certification_decision_integrity_v1",
            "decision_id": decision_id,
            "decision": "NOT_CERTIFIED",
            "criteria_results": dict(sorted(criteria_results.items())),
        }
    )
    return _CD(
        candidate_id=str(package.get("candidate_id") or "unknown"),
        research_run_id=str(package.get("research_run_id") or "unknown"),
        hypothesis_id=str(package.get("hypothesis_id") or "unknown"),
        decision="NOT_CERTIFIED",
        decision_reason=reason,
        criteria_results=criteria_results,
        evidence_fingerprint=fingerprint,
        certification_rules_version=str(rules_version or DEFAULT_RULES_VERSION),
        decision_id=decision_id,
        decision_fingerprint=decision_fingerprint,
        decision_timestamp_utc=_CD.now_utc(),
        certification_input_fingerprint=input_fingerprint,
    )


def evaluate_certification(
    package: dict,
    *,
    min_net_ci_low_bps: float = PRODUCTION_MIN_EDGE_BPS,
    min_samples: int = DEFAULT_MIN_SAMPLES,
    rules_version: str = DEFAULT_RULES_VERSION,
    evidence_type_verified: str | None = None,
    economic_qualified: Any | None = None,
    candidate_eligibility: Any | None = None,
    layered_economics: Any | None = None,
) -> CertificationDecision:
    """Evaluate a sealed evidence package into an immutable decision.

    ``layered_economics`` (a ``certification_standard.LayeredEconomics``) selects the
    layered certification standard (rules ``cert-v2``, CHG-2026-11-012): its criteria
    replace ``ci_low_ge_22bps`` / ``n_ge_50`` / ``net_gt_0``, and a supplied
    ``economic_qualified`` adds the criterion ``economic_qualified`` (its verdict) instead
    of owning the economic criteria. Without it the legacy numbers path (``cert-v1``)
    runs unchanged, for recomputing historical decisions.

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

    # M12-D1 (Human Gate APPROVED): CandidateEligible is a mandatory
    # precondition of canonical Certification. Supplied-and-ineligible
    # blocks CERTIFIED as NOT_CERTIFIED (never INVALID). None preserves
    # legacy evaluation for pre-migration callers (compat only).
    if not _eligibility_allows(candidate_eligibility):
        return _not_certified_on_ineligible(
            package, rules_version, _eligibility_detail(candidate_eligibility)
        )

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
    eq = economic_qualified
    eq_active = eq is not None
    if eq_active:
        # M05 canonical EQ reference binding (Human Gate APPROVED): PASS verdict
        # alone is never sufficient - verify EQ identity/lineage before criteria.
        eq_model_id = str(getattr(eq, 'economic_model_id', '') or '').strip()
        eq_model_version = str(getattr(eq, 'economic_model_version', '') or '').strip()
        eq_fingerprint = getattr(eq, 'economic_model_fingerprint', '')
        eq_evidence_ref = str(getattr(eq, 'evidence_ref', '') or '').strip()
        if not eq_model_id:
            return _invalid(package, 'EQ_MODEL_IDENTITY_MISSING:economic_model_id')
        if not eq_model_version:
            return _invalid(package, 'EQ_MODEL_IDENTITY_MISSING:economic_model_version')
        if not is_hex64(eq_fingerprint):
            return _invalid(package, 'EQ_MODEL_FINGERPRINT_MISSING_OR_MALFORMED')
        if not eq_evidence_ref:
            return _invalid(package, 'EQ_EVIDENCE_REF_MISSING')
    if layered_economics is not None:
        rules_version = str(getattr(layered_economics, "rules_version", "cert-v2"))
        for name, value in dict(getattr(layered_economics, "criteria", {}) or {}).items():
            # the decision contract's vocabulary: an UNKNOWN layered criterion was not evaluable
            criteria_results[str(name)] = (
                "NOT_RUN" if value == "UNKNOWN" else (value if value in {"PASS", "FAIL"} else "INVALID")
            )
        if not criteria_results.keys() & {"n_ge_50", "dsr_ge_0_95"}:
            return _invalid(package, "LAYERED_ECONOMICS_CRITERIA_MISSING")
        if eq_active:
            criteria_results["economic_qualified"] = (
                "PASS" if str(getattr(eq, "verdict", "UNKNOWN")) == "PASS" else "FAIL"
            )
    else:
        numbers = package.get("numbers") or {}
        net_ci_low = numbers.get("net_ci_low_bps")
        sample_count = numbers.get("sample_count")
        net_edge = numbers.get("net_edge_bps")
        if eq_active:
            eq_verdict = str(getattr(eq, "verdict", "UNKNOWN"))
            ci_ok = eq_verdict == "PASS"
            net_ok = eq_verdict == "PASS"
        else:
            ci_ok = isinstance(net_ci_low, (int, float)) and net_ci_low >= min_net_ci_low_bps
            net_ok = isinstance(net_edge, (int, float)) and net_edge > 0
        n_ok = isinstance(sample_count, int) and sample_count >= min_samples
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


def _default_hypothesis_mapping_store():
    """The default research -> production hypothesis mapping registry.

    ``HypothesisMappingStore``'s own declared convention is
    ``docs/registries/hypothesis_mappings.jsonl`` (``DEFAULT_REGISTRY_ROOT``).
    This authority adds no second root convention and creates nothing: an
    absent registry is simply an empty registry (fail-closed validation).
    """
    from sigforge.application.research_registry_store import (
        DEFAULT_REGISTRY_ROOT,
        HypothesisMappingStore,
    )

    return HypothesisMappingStore.from_root(DEFAULT_REGISTRY_ROOT)


def _resolve_canonical_substrate(
    package: Any,
    *,
    research_run_store: Any | None = None,
    run: Any | None = None,
    sequence: Any | None = None,
) -> tuple[Any | None, Any | None]:
    """Read-only resolution of the run/sequence the package must bind to.

    DEC-CERTAUTH section 10 (P0-6 Commit 1): the certification entry needs the
    HG-13 canonical economic substrate the sealed package claims to describe.
    Each canonical store keeps its OWN declared default root - this resolver
    invents no third convention and never falls back across roots:

    * run + sequence: ``ResearchRunStore`` default root ``data/research_runs``
      (``DEFAULT_RESEARCH_RUN_ROOT``)
    * hypothesis mapping: ``HypothesisMappingStore`` default root
      ``docs/registries`` (``DEFAULT_REGISTRY_ROOT``)
    * evidence ledger: ``data/sigforge_evaluation.db``
      (``_default_evidence_ledger``)

    A production composition root may inject the matching store instead. An
    unresolvable run or sequence returns ``None``, which the binding verifier
    reports as ``RESEARCH_RUN_MISSING`` / ``CANONICAL_SEQUENCE_MISSING`` - a
    fail-closed ``INVALID`` certification decision, never an accept.
    """
    if run is not None and sequence is not None:
        return run, sequence
    store = research_run_store
    if store is None:
        from sigforge.application.research_run_store import ResearchRunStore

        store = ResearchRunStore.default()
    if run is None:
        try:
            run = store.find_run(package.research_run_id)
        except Exception:  # noqa: BLE001 - an unresolvable run is fail-closed
            return None, None
    if sequence is None:
        try:
            sequence = store.load_sequence(run.sequence_ref.sequence_id)
        except Exception:  # noqa: BLE001 - an unresolvable sequence is fail-closed
            return run, None
    return run, sequence


def evaluate_evidence_package(
    package: "EvidencePackage",
    *,
    qualification_store: Any | None = None,
    evidence_ledger: Any | None = None,
    research_run_store: Any | None = None,
    mapping_store: Any | None = None,
    run: Any | None = None,
    sequence: Any | None = None,
    economic_qualified: Any | None = None,
    candidate_eligibility: Any | None = None,
    confirmatory_tests: Any = _FROM_REGISTRY,
    planned_notional_usdt: Any = _FROM_FIRST_LIVE_RUNG,
) -> CertificationDecision:
    """Authority entry for a canonical sealed EvidencePackage.

    Layered certification standard (CHG-2026-11-012): after the binding precondition,
    the COMPLETE samples of the bound sequence are judged by
    ``certification_standard.evaluate_layered_economics`` with the project's
    confirmatory test count (``docs/registries/confirmatory_tests.json``; an unreadable
    registry gives ``None`` -> UNKNOWN) and the first live rung's per-order cap. Both
    can be injected for tests.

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

    P0-6 Commit 1 (Human Gate (a) APPROVED): the canonical economic binding
    (``evidence_binding``, DEC-CERTAUTH section 10) is a PRECONDITION of the
    entry - not a criterion. The package must bind to the HG-13 canonical
    substrate (run / sequence / economic samples / dataset / hypothesis mapping
    / bound ``alpha_validation`` rows). Any verification failure returns
    ``INVALID`` and the certification criteria are never evaluated, so a
    binding failure can never become CERTIFIED through criteria PASS.

    ``run`` / ``sequence`` / ``mapping_store`` / ``research_run_store`` are
    read-only substrate injection points for a composition root (and for
    tests); none of them can override a verification failure, because the
    binding is always recomputed from the supplied substrate.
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

    # -- canonical economic binding PRECONDITION -----------------------------
    from sigforge.application.evidence_binding import (
        build_canonical_economic_binding,
        verify_canonical_economic_binding,
    )

    active_ledger = (
        evidence_ledger if evidence_ledger is not None else _default_evidence_ledger()
    )
    active_mapping_store = (
        mapping_store if mapping_store is not None else _default_hypothesis_mapping_store()
    )
    bound_run, bound_sequence = _resolve_canonical_substrate(
        package, research_run_store=research_run_store, run=run, sequence=sequence
    )
    binding = build_canonical_economic_binding(
        package=package,
        run=bound_run,
        sequence=bound_sequence,
        ledger=active_ledger,
        mapping_store=active_mapping_store,
    )
    verdict = verify_canonical_economic_binding(
        binding=binding,
        package=package,
        run=bound_run,
        sequence=bound_sequence,
        ledger=active_ledger,
        mapping_store=active_mapping_store,
    )
    if not verdict.ok:
        return _invalid(
            authority, "BINDING_VERIFICATION_FAILED:" + ",".join(verdict.reasons)
        )

    from sigforge.application.certification_standard import (
        evaluate_layered_economics,
        planned_order_notional_usdt,
    )
    from sigforge.layer7_evolution.research.confirmatory_registry import (
        ConfirmatoryRegistryError,
        confirmatory_test_count,
    )

    if confirmatory_tests is _FROM_REGISTRY:
        try:
            confirmatory_tests = confirmatory_test_count()
        except ConfirmatoryRegistryError:
            confirmatory_tests = None
    if planned_notional_usdt is _FROM_FIRST_LIVE_RUNG:
        planned_notional_usdt = planned_order_notional_usdt()
    layered = evaluate_layered_economics(
        tuple(getattr(bound_sequence, "samples", ()) or ()),
        confirmatory_tests=confirmatory_tests,
        planned_notional_usdt=planned_notional_usdt,
    )
    return evaluate_certification(
        authority,
        min_net_ci_low_bps=PRODUCTION_MIN_EDGE_BPS,
        min_samples=DEFAULT_MIN_SAMPLES,
        evidence_type_verified=evidence_type,
        economic_qualified=economic_qualified,
        candidate_eligibility=candidate_eligibility,
        layered_economics=layered,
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

CANONICAL_CERTIFICATION_REQUIRES_ELIGIBILITY = True


def evaluate_canonical_certification(package: dict, *, candidate_eligibility, **kwargs):
    """AC-02 canonical entry: CandidateEligible REQUIRED, never None.

    Legacy callers must use evaluate_certification / evaluate_evidence_package
    explicitly; those remain compatibility entries and must not be presented
    as canonical authority.
    """
    if candidate_eligibility is None:
        return _invalid(package, "AC02_CANONICAL_ELIGIBILITY_REQUIRED")
    return evaluate_certification(package, candidate_eligibility=candidate_eligibility, **kwargs)


def evaluate_canonical_evidence_package(package: "EvidencePackage", *, candidate_eligibility, **kwargs):
    """AC-02 canonical package entry: CandidateEligible REQUIRED, never None."""
    if candidate_eligibility is None:
        authority = package.to_authority_package() if hasattr(package, "to_authority_package") else {}
        return _invalid(authority if isinstance(authority, dict) else {}, "AC02_CANONICAL_ELIGIBILITY_REQUIRED")
    return evaluate_evidence_package(package, candidate_eligibility=candidate_eligibility, **kwargs)
