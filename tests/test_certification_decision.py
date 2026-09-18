"""M1: generic certification entry - single final certification truth."""

from __future__ import annotations

import pytest

from sigforge.application.research_certification import (
    evaluate_certification,
    load_decision,
    write_decision,
)
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)


def _package(**overrides):
    pkg = {
        "candidate_id": "cand-1",
        "research_run_id": "run-1",
        "hypothesis_id": "H-TEST",
        "evidence_fingerprint": "0" * 64,
        "qualification_result_ref": "qual-ref-1",
        "criteria": {
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
            "evidence_integrity": "PASS",
            "provenance_integrity": "PASS",
        },
        "numbers": {
            "net_ci_low_bps": 25.0,
            "sample_count": 100,
            "net_edge_bps": 40.0,
        },
        "mechanical_checks": {
            "fingerprints_valid": True,
            "evidence_refs_resolved": True,
            "provenance_complete": True,
            "evidence_gate_passed": True,
        },
    }
    pkg.update(overrides)
    return pkg


def test_certified_only_when_all_criteria_pass():
    decision = evaluate_certification(
        _package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE
    )
    assert decision.decision == "CERTIFIED"
    assert decision.criteria_results["ci_low_ge_22bps"] == "PASS"
    assert decision.criteria_results["n_ge_50"] == "PASS"
    assert decision.criteria_results["net_gt_0"] == "PASS"
    assert decision.criteria_results["evidence_type_directional"] == "PASS"


@pytest.mark.parametrize(
    "mutator",
    [
        lambda p: p.update({"numbers": {"net_ci_low_bps": 10.0, "sample_count": 100, "net_edge_bps": 40.0}}),
        lambda p: p.update({"numbers": {"net_ci_low_bps": 25.0, "sample_count": 10, "net_edge_bps": 40.0}}),
        lambda p: p.update({"numbers": {"net_ci_low_bps": 25.0, "sample_count": 100, "net_edge_bps": -5.0}}),
        lambda p: p["criteria"].update({"robustness": "FAIL"}),
        lambda p: p["criteria"].update({"replication": "NOT_RUN"}),
    ],
)
def test_not_certified_on_any_failure(mutator):
    pkg = _package()
    mutator(pkg)
    assert evaluate_certification(pkg).decision != "CERTIFIED"


def test_invalid_when_evidence_missing_or_identity_incomplete():
    assert evaluate_certification(_package(evidence_fingerprint="bad")).decision == "INVALID"
    assert evaluate_certification(_package(candidate_id="")).decision == "INVALID"


def test_deterministic_decision_id():
    a = evaluate_certification(_package())
    b = evaluate_certification(_package())
    assert a.decision_id == b.decision_id
    assert a.decision_fingerprint == b.decision_fingerprint


def test_tamper_changes_decision():
    a = evaluate_certification(_package())
    pkg = _package()
    pkg["numbers"]["net_edge_bps"] = 99.0
    b = evaluate_certification(pkg)
    assert a.decision_id != b.decision_id


def test_write_load_roundtrip_and_no_overwrite(tmp_path):
    decision = evaluate_certification(_package())
    target = tmp_path / "certification_decision.json"
    write_decision(decision, target)
    loaded = load_decision(target)
    assert loaded.decision_id == decision.decision_id
    with pytest.raises(FileExistsError):
        write_decision(decision, target)


# ---------------------------------------------------------------------------
# DEC-CERTAUTH-2026-09-16 / CHG-2026-09-015: qualification tightening (B2)
# ---------------------------------------------------------------------------


def test_missing_qualification_result_forces_not_run():
    pkg = _package()
    pkg["qualification_result_ref"] = ""
    decision = evaluate_certification(pkg)
    assert decision.decision == "NOT_CERTIFIED"
    for name in ("oos", "robustness", "replication", "multiplicity"):
        assert decision.criteria_results[name] == "NOT_RUN"
    assert "NOT_RUN" in decision.decision_reason


def test_producer_cannot_self_declare_qualification_pass():
    """A declared PASS without a verifiable ref must be coerced, never honored."""
    pkg = _package()
    pkg["qualification_result_ref"] = "   "
    decision = evaluate_certification(pkg)
    assert decision.decision == "NOT_CERTIFIED"
    assert decision.criteria_results["oos"] == "NOT_RUN"


def test_integrity_criteria_require_mechanical_checks():
    pkg = _package()
    pkg["mechanical_checks"] = {}
    decision = evaluate_certification(pkg)
    assert decision.decision == "NOT_CERTIFIED"
    assert decision.criteria_results["evidence_integrity"] == "NOT_RUN"
    assert decision.criteria_results["provenance_integrity"] == "NOT_RUN"


def test_failing_mechanical_check_forces_not_run():
    pkg = _package()
    pkg["mechanical_checks"]["evidence_gate_passed"] = False
    decision = evaluate_certification(pkg)
    assert decision.decision == "NOT_CERTIFIED"


def test_invalid_still_invalid_for_malformed_package():
    decision = evaluate_certification(_package(evidence_fingerprint="bad"))
    assert decision.decision == "INVALID"


def test_schema_rejects_bad_fingerprint():
    with pytest.raises(ValidationError := __import__("pydantic").ValidationError):
        CertificationDecision(
            candidate_id="c",
            research_run_id="r",
            hypothesis_id="h",
            decision="CERTIFIED",
            decision_reason="ok",
            criteria_results={},
            evidence_fingerprint="x" * 63,
            certification_rules_version="v1",
            decision_id="d",
            decision_fingerprint="0" * 64,
            decision_timestamp_utc=CertificationDecision.now_utc(),
        )
