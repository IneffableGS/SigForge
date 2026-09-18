"""K8/K11: CertifiedCandidateFactory fail-closed matrix."""

from __future__ import annotations

from sigforge.application.certified_candidate import (
    certified_candidate_from_decision,
)
from sigforge.application.research_certification import evaluate_certification
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)
from tests.certauth_helpers import hex64, seed_decision, valid_authority_package


def _evidence_like():
    """Runtime-shaped AlphaEvidence stand-in with matching provenance."""
    from types import SimpleNamespace

    return SimpleNamespace(
        evidence_gate_passed=True,
        sample_count=100,
        net_edge_bps=40.0,
        ci_low=25.0,
        ci_high=40.0,
        gross_edge_bps=57.0,
        tca_bps=17.0,
        evidence_fingerprints={"validation_trace_id": "trace-1"},
        alpha_ref="",
    )


def _package(dataset_fp: str | None = None, claims: dict | None = None):
    from sigforge.contracts.evidence_package import EvidencePackage

    return EvidencePackage(
        research_run_id="run-1",
        hypothesis_id="H-1",
        candidate_id="cand-1",
        measurement_source="measured",
        window_returns_source="research:unit-test",
        alpha_validation_trace_ids=("trace-1",),
        dataset_fingerprint=dataset_fp or hex64("dataset"),
        evidence_gate_passed=True,
        sample_count=100,
        net_edge_bps=40.0,
        net_ci_low_bps=25.0,
        horizon=6,
        qualification_result_ref="qual-1",
        qualification_criteria_claims=claims
        or {
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
        producer_identity="test",
        produced_at_utc="2026-09-16T00:00:00Z",
    )


def _decision_for(package):
    return evaluate_certification(
        package.to_authority_package(),
        evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
    )


def test_factory_produces_certified_candidate_with_decision_refs(tmp_path) -> None:
    pkg = _package(hex64("evidence"))
    decision = _decision_for(pkg)
    candidate = certified_candidate_from_decision(
        package=pkg,
        decision=decision,
        evidence=_evidence_like(),
        symbol="BTC/USDT",
        direction="long",
    )
    assert candidate is not None
    assert candidate.certified is True
    assert candidate.certification_decision_ref == decision.decision_id
    assert candidate.certification_decision_fingerprint == decision.decision_fingerprint
    assert candidate.evidence_fingerprint == decision.evidence_fingerprint
    assert candidate.evidence_gate_passed is True


def test_not_certified_decision_never_produces_candidate() -> None:
    """K8: evidence-pass without certification must not create a candidate."""
    pkg = _package(hex64("evidence"))
    authority_pkg = pkg.to_authority_package()
    authority_pkg["qualification_result_ref"] = ""
    decision = evaluate_certification(authority_pkg)
    assert decision.decision == "NOT_CERTIFIED"
    assert (
        certified_candidate_from_decision(
            package=pkg,
            decision=decision,
            evidence=_evidence_like(),
            symbol="BTC/USDT",
        )
        is None
    )


def test_evidence_gate_failure_never_produces_candidate() -> None:
    pkg = _package(hex64("evidence"))
    decision = _decision_for(pkg)
    evidence = _evidence_like()
    evidence.evidence_gate_passed = False
    assert (
        certified_candidate_from_decision(
            package=pkg,
            decision=decision,
            evidence=evidence,
            symbol="BTC/USDT",
        )
        is None
    )


def test_package_decision_fingerprint_mismatch_never_produces_candidate() -> None:
    pkg = _package()
    other_pkg = _package(dataset_fp=hex64("other-dataset"))
    decision = _decision_for(other_pkg)
    assert (
        certified_candidate_from_decision(
            package=pkg,
            decision=decision,
            evidence=_evidence_like(),
            symbol="BTC/USDT",
        )
        is None
    )


def test_evidence_trace_mismatch_never_produces_candidate() -> None:
    pkg = _package(hex64("evidence"))
    decision = _decision_for(pkg)
    evidence = _evidence_like()
    evidence.evidence_fingerprints = {"validation_trace_id": "trace-OTHER"}
    assert (
        certified_candidate_from_decision(
            package=pkg,
            decision=decision,
            evidence=evidence,
            symbol="BTC/USDT",
        )
        is None
    )


def test_numbers_mismatch_never_produces_candidate() -> None:
    pkg = _package(hex64("evidence"))
    decision = _decision_for(pkg)
    evidence = _evidence_like()
    evidence.sample_count = 999
    assert (
        certified_candidate_from_decision(
            package=pkg,
            decision=decision,
            evidence=evidence,
            symbol="BTC/USDT",
        )
        is None
    )


def test_factory_does_not_exist_as_a_second_authority() -> None:
    """K11: the factory can never upgrade a NOT_CERTIFIED decision."""
    from sigforge.contracts.certification_decision import CertificationDecision
    from datetime import datetime, timezone

    pkg = _package(hex64("evidence"))
    bad = CertificationDecision(
        candidate_id="cand-1",
        research_run_id="run-1",
        hypothesis_id="H-1",
        decision="NOT_CERTIFIED",
        decision_reason="unit test",
        criteria_results={},
        evidence_fingerprint=pkg.evidence_fingerprint,
        certification_rules_version="cert-v1",
        decision_id=hex64("id"),
        decision_fingerprint=hex64("fp"),
        decision_timestamp_utc=datetime.now(timezone.utc),
    )
    assert (
        certified_candidate_from_decision(
            package=pkg,
            decision=bad,
            evidence=_evidence_like(),
            symbol="BTC/USDT",
        )
        is None
    )
    assert valid_authority_package()  # sanity: helper intact
