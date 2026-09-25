"""Downstream mainline seams must stay fail-closed (development-sprint verification).

Only existing producers/semantics are exercised here — no new governance semantics, no
synthetic Candidate/Certification/Authority/StrategyDecision, no real funds.  Fixtures are
contract-level objects built in memory / tmp_path.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from sigforge.application.candidate_formation import (
    CandidateFormationError,
    form_candidate,
)
from sigforge.application.evidence_binding import produce_bound_evidence_package
from sigforge.application.production_strategy_authority import (
    ProductionStrategyAuthority,
    ProductionStrategyAuthorityError,
)
from sigforge.application.qualification_result_producer import (
    build_qualification_result,
)
from sigforge.application.strategy_decision_store import (
    StrategyDecisionStore,
    StrategyDecisionStoreError,
)
from tests.test_hg01_evidence_boundary import H1, UNIT, _mapping

CONTRACT_REF = "hgbm-economic-roundtrip-v1"
NOW = datetime(2026, 9, 25, 12, 0, tzinfo=timezone.utc)


def _qualification():
    return build_qualification_result(
        research_unit_ref=UNIT,
        research_unit_identity_sha256=H1,
        research_unit_lock_sha256=H1,
        hypothesis_ref=_mapping().research_hypothesis_ref,
        evaluation_contract_ref=CONTRACT_REF,
        claim_verdict_fingerprint="f" * 64,
        claim_status="CLAIMED",
        criterion_artifacts={},
        evidence_refs={},
        producer_identity="seam-test",
    )


class _NotCertifiedDecision:
    """Minimal duck-typed Stand-in: NOT a CertificationDecision artifact."""

    decision = "NOT_CERTIFIED"


class _IdlessDecision:
    strategy_decision_id = ""


def test_candidate_requires_a_qualification_result():
    with pytest.raises(CandidateFormationError, match="QUALIFICATION_RESULT_MISSING"):
        form_candidate(
            None,
            evidence_identity=None,
            strategy_definition=None,
            qualification_store=None,
        )


def test_candidate_requires_a_persisted_qualification_result():
    qualification = _qualification()
    assert qualification is not None
    assert qualification.qualification_status != "QUALIFIED"
    with pytest.raises(CandidateFormationError, match="QUALIFICATION_STORE_MISSING"):
        form_candidate(
            qualification,
            evidence_identity=None,
            strategy_definition=None,
            qualification_store=None,
        )


def test_evidence_package_refuses_without_candidate_and_run():
    assert (
        produce_bound_evidence_package(
            evidence=None,
            run=None,
            sequence=None,
            candidate_id="",
        )
        is None
    )


def test_authority_requires_an_explicit_human_grant_actor(tmp_path: Path):
    authority = ProductionStrategyAuthority(tmp_path / "authority.json")
    with pytest.raises(
        ProductionStrategyAuthorityError, match="AUTHORITY_GRANT_ACTOR_MISSING"
    ):
        authority.grant(
            candidate=None,
            decision=_NotCertifiedDecision(),
            strategy_definition=None,
            effective_from=NOW,
            expires_at=NOW + timedelta(days=30),
            granted_by="   ",
        )


def test_authority_refuses_a_non_certified_decision(tmp_path: Path):
    authority = ProductionStrategyAuthority(tmp_path / "authority.json")
    with pytest.raises(
        ProductionStrategyAuthorityError, match="CERTIFICATION_NOT_CERTIFIED"
    ):
        authority.grant(
            candidate=None,
            decision=_NotCertifiedDecision(),
            strategy_definition=None,
            effective_from=NOW,
            expires_at=NOW + timedelta(days=30),
            granted_by="human-operator",
        )


def test_strategy_decision_store_requires_a_real_identity(tmp_path: Path):
    store = StrategyDecisionStore(tmp_path / "decisions.jsonl")
    with pytest.raises(StrategyDecisionStoreError, match="STRATEGY_DECISION_ID_MISSING"):
        store.write(_IdlessDecision())


def test_real_qualification_output_never_authorizes_a_candidate():
    """The producer's own NOT_QUALIFIED output cannot become a Candidate."""
    qualification = _qualification()
    assert qualification.qualification_status in {"INSUFFICIENT", "NOT_QUALIFIED"}
    with pytest.raises(CandidateFormationError):
        form_candidate(
            qualification,
            evidence_identity=None,
            strategy_definition=None,
            qualification_store=None,
        )
