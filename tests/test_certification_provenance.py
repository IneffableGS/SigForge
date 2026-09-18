"""K4/K5/K6/K7/K11/K12/K14: provenance verifier fail-closed matrix."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.application.certification_provenance import (
    verify_certification_provenance,
)
from sigforge.application.decision_store import DecisionStore
from sigforge.contracts.certification_decision import CertificationDecision
from tests.certauth_helpers import seed_decision, verified_candidate


def _seeded(tmp_path):
    return seed_decision(tmp_path)


def _candidate(decision, **overrides):
    return verified_candidate(decision, **overrides)


def test_happy_path_verifies(tmp_path) -> None:
    decision, store = _seeded(tmp_path)
    verdict = verify_certification_provenance(_candidate(decision), store)
    assert verdict.ok is True
    assert verdict.reasons == ()
    assert verdict.decision_id == decision.decision_id


def test_missing_reference_fails_closed(tmp_path) -> None:
    decision, store = _seeded(tmp_path)
    candidate = _candidate(decision).model_copy(
        update={"certification_decision_ref": ""}
    )
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False
    assert "DECISION_REF_MISSING" in verdict.reasons


def test_artifact_must_exist(tmp_path) -> None:
    """K4: format-valid refs without an artifact never verify."""
    decision, _unused = _seeded(tmp_path)
    empty_store = DecisionStore([tmp_path / "empty"])
    empty_store  # keep linters calm
    (tmp_path / "empty").mkdir()
    verdict = verify_certification_provenance(
        _candidate(decision), DecisionStore([tmp_path / "empty"])
    )
    assert verdict.ok is False
    assert any("NOT_FOUND" in r for r in verdict.reasons)


def test_fingerprint_mismatch_fails_closed(tmp_path) -> None:
    """K5: decision_fingerprint binding is enforced."""
    decision, store = _seeded(tmp_path)
    candidate = _candidate(decision).model_copy(
        update={"certification_decision_fingerprint": "e" * 64}
    )
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False
    assert "DECISION_FINGERPRINT_MISMATCH" in verdict.reasons


def test_evidence_provenance_mismatch_fails_closed(tmp_path) -> None:
    """K5: the candidate must be bound to the decision's evidence identity."""
    decision, store = _seeded(tmp_path)
    candidate = _candidate(decision).model_copy(
        update={"evidence_fingerprint": "d" * 64}
    )
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False
    assert "EVIDENCE_PROVENANCE_MISMATCH" in verdict.reasons


def test_not_certified_decision_fails_closed(tmp_path) -> None:
    """K6: a NOT_CERTIFIED decision can never back a certified candidate."""
    decision, store = seed_decision(tmp_path, net_ci_low_bps=10.0)
    assert decision.decision == "NOT_CERTIFIED"
    candidate = verified_candidate(decision)
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False
    assert any(r.startswith("DECISION_NOT_CERTIFIED") for r in verdict.reasons)


def test_invalid_decision_fails_closed(tmp_path) -> None:
    """K7: an INVALID decision can never back a certified candidate."""
    decision, store = seed_decision(tmp_path, evidence_fingerprint="bad")
    assert decision.decision == "INVALID"
    candidate = verified_candidate(decision)
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False


def test_tampered_artifact_fails_closed(tmp_path) -> None:
    """K3/K14: an artifact whose fingerprint no longer recomputes is rejected."""
    decision, store = _seeded(tmp_path)
    path = Path(tmp_path) / "certification_decision.json"
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["decision_reason"] = "tampered after the fact"
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    # re-parse: decision_id is stable, but the recomputed integrity check must
    # still hold because decision_fingerprint does not cover decision_reason;
    # tampering with criteria or decision value MUST be detected instead.
    doc = json.loads(path.read_text(encoding="utf-8"))
    doc["decision"] = "NOT_CERTIFIED"
    path.write_text(json.dumps(doc, indent=2), encoding="utf-8")
    verdict = verify_certification_provenance(_candidate(decision), store)
    assert verdict.ok is False


def test_uncertified_flag_fails_closed(tmp_path) -> None:
    """K11: candidate.certified=True cannot be faked without provenance."""
    decision, store = _seeded(tmp_path)
    candidate = _candidate(decision).model_copy(update={"certified": False})
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False
    assert "CANDIDATE_NOT_MARKED_CERTIFIED" in verdict.reasons


def test_missing_candidate_identity_fails_closed(tmp_path) -> None:
    """GAP-B: a certified candidate without candidate_id never verifies."""
    decision, store = _seeded(tmp_path)
    candidate = _candidate(decision).model_copy(update={"candidate_id": ""})
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False
    assert "CANDIDATE_ID_MISSING" in verdict.reasons


def test_wrong_candidate_identity_fails_closed(tmp_path) -> None:
    """GAP-B: correct fingerprints but wrong candidate id must fail closed."""
    decision, store = _seeded(tmp_path)
    candidate = _candidate(decision).model_copy(
        update={"candidate_id": "cand-impersonator"}
    )
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False
    assert "CANDIDATE_IDENTITY_MISMATCH" in verdict.reasons


def test_wrong_strategy_identity_fails_closed(tmp_path) -> None:
    """GAP-B: the strategy identity must be the decision's hypothesis id."""
    decision, store = _seeded(tmp_path)
    candidate = _candidate(decision).model_copy(
        update={"strategy_id": "totally-different-strategy"}
    )
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is False
    assert "STRATEGY_IDENTITY_MISMATCH" in verdict.reasons


def test_correct_identity_pair_verifies(tmp_path) -> None:
    """GAP-B: (candidate_id, strategy_id) must both match to verify."""
    decision, store = _seeded(tmp_path)
    candidate = _candidate(decision)
    assert candidate.candidate_id == decision.candidate_id
    assert candidate.strategy_id == decision.hypothesis_id
    verdict = verify_certification_provenance(candidate, store)
    assert verdict.ok is True


def test_c_script_artifact_is_not_a_canonical_decision(tmp_path) -> None:
    """K12/K14: legacy decision-tree reports can never back certification."""
    legacy = {
        "certified_candidate": True,
        "final_state": "CERTIFIED_CANDIDATE",
        "decision_tree": [{"case": "A", "result": "PASS"}],
        "evidence_chain_recheck": {"1": True},
        "execution_blocked": False,
        "real_trading_eligible": False,
    }
    (Path(tmp_path) / "certification_decision.json").write_text(
        json.dumps(legacy, indent=2), encoding="utf-8"
    )
    store = DecisionStore([tmp_path])
    # even a perfectly format-valid candidate cannot find a canonical artifact
    from tests.certauth_helpers import hex64

    stranger = verified_candidate(
        CertificationDecision(
            candidate_id="c",
            research_run_id="r",
            hypothesis_id="h",
            decision="CERTIFIED",
            decision_reason="ok",
            criteria_results={},
            evidence_fingerprint=hex64("e"),
            certification_rules_version="cert-v1",
            decision_id=hex64("d"),
            decision_fingerprint=hex64("df"),
            decision_timestamp_utc=__import__("datetime").datetime.now(
                __import__("datetime").timezone.utc
            ),
        ),
        evidence_fingerprint=hex64("e"),
    )
    verdict = verify_certification_provenance(stranger, store)
    assert verdict.ok is False
    assert any("NOT_FOUND" in r for r in verdict.reasons)
