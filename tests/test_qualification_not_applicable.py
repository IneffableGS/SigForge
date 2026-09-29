"""C Implementation — claim_status NOT_APPLICABLE (focused tests)."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from sigforge.application.qualification_result_verifier import (
    verify_qualification_result,
)
from sigforge.contracts.qualification_result import QualificationResult

H64 = "a" * 64


def _result(**overrides):
    args = {
        "research_unit_ref": "U",
        "research_unit_identity_sha256": H64,
        "research_unit_lock_sha256": H64,
        "hypothesis_ref": "H",
        "evaluation_contract_ref": "test-contract",
        "claim_verdict_fingerprint": "",
        "claim_status": "NOT_APPLICABLE",
        "criterion_results": {"oos": "PASS", "robustness": "PASS",
                              "replication": "PASS", "multiplicity": "PASS"},
        "qualification_status": "QUALIFIED",
        "evidence_refs": {},
        "producer_identity": "test",
    }
    args.update(overrides)
    return QualificationResult(**args)


def test_not_applicable_constructible():
    r = _result()
    assert r.claim_status == "NOT_APPLICABLE"


def test_not_applicable_in_fingerprint():
    r = _result()
    assert "NOT_APPLICABLE" in r.canonical_payload()["claim_status"]
    assert r.result_id == r.qualification_result_fingerprint
    other = _result(claim_status="NOT_CLAIMED")
    assert other.result_id != r.result_id


def test_qualified_not_applicable_passes_verifier():
    verdict = verify_qualification_result(_result(), store=None)
    assert verdict.ok, verdict.reasons
    assert "CLAIM_NOT_CLAIMED" not in verdict.reasons


def test_qualified_not_claimed_still_blocked():
    verdict = verify_qualification_result(_result(claim_status="NOT_CLAIMED"),
                                          store=None)
    assert not verdict.ok
    assert "CLAIM_NOT_CLAIMED" in verdict.reasons


def test_old_values_still_accepted():
    for status in ("CLAIMED", "NOT_CLAIMED", "INSUFFICIENT", "FALSIFIED"):
        assert _result(claim_status=status).claim_status == status


def test_arbitrary_value_rejected():
    with pytest.raises(ValidationError):
        _result(claim_status="WHATEVER")
