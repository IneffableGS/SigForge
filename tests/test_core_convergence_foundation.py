from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from sigforge.application.candidate_formation import (
    CandidateFormationError,
    form_candidate,
)
from sigforge.application.candidate_registry import (
    CandidateLifecycleStore,
    CandidateRegistry,
)
from sigforge.application.decision_store import DecisionStore
from sigforge.application.production_strategy_authority import (
    ProductionStrategyAuthority,
    ProductionStrategyAuthorityError,
)
from sigforge.application.research_certification import evaluate_certification
from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE


HEX = "a" * 64


def _evidence() -> EvidenceIdentityV1:
    return EvidenceIdentityV1(
        research_run_id=HEX,
        run_fingerprint="b" * 64,
        sequence_id="c" * 64,
        sequence_fingerprint="c" * 64,
        research_unit_ref="unit-1",
        lock_sha256="d" * 64,
        dataset_identity_fingerprint="e" * 64,
        hypothesis_identity_fingerprint="f" * 64,
        production_hypothesis_id="hyp-1",
        execution_model_ref_fingerprint="",
        economic_unit_version="econ-v1",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
        horizon=6,
        sample_n=50,
        validation_trace_ids=("trace-1",),
        economic_sample_ids=("sample-1",),
        net_bps_series=("25",),
    )


def _definition() -> CanonicalStrategyDefinition:
    return CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-1",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"horizon": 6, "symbol": "BTC/USDT"},
        feature_dependency_identity="feature-v1",
        model_dependency_identity="model-v1",
        source_hypothesis_ref="hyp-1",
    )


def _qualification(evidence: EvidenceIdentityV1) -> QualificationResult:
    return QualificationResult(
        research_unit_ref="unit-1",
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="2" * 64,
        hypothesis_ref="hyp-1",
        evaluation_contract_ref="contract-1",
        claim_verdict_fingerprint="3" * 64,
        claim_status="CLAIMED",
        criterion_results={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
        qualification_status="QUALIFIED",
        evidence_refs={"measured": evidence.evidence_identity_fingerprint},
        producer_identity="test",
    )


def test_evidence_identity_is_candidate_free_and_deterministic() -> None:
    identity = _evidence()
    payload = identity.canonical_payload()
    assert "candidate_id" not in payload
    assert "qualification_result_ref" not in payload
    assert identity.evidence_identity_fingerprint == identity.identity_id
    assert identity == EvidenceIdentityV1.model_validate(identity.model_dump())


def test_candidate_formation_requires_verified_persisted_qualification(tmp_path) -> None:
    evidence = _evidence()
    definition = _definition()
    result = _qualification(evidence)
    store = QualificationResultStore.from_root(tmp_path)
    store.write(result, tmp_path / "qualification_result.json")

    candidate = form_candidate(
        result,
        evidence_identity=evidence,
        strategy_definition=definition,
        qualification_store=store,
    )
    assert candidate.candidate_id == candidate.candidate_fingerprint
    assert candidate.strategy_identity == definition.strategy_identity
    assert candidate.strategy_version == "v1"

    with pytest.raises(CandidateFormationError):
        form_candidate(
            result.model_copy(update={"evidence_refs": {}}),
            evidence_identity=evidence,
            strategy_definition=definition,
            qualification_store=store,
        )


def test_candidate_registry_and_lifecycle_are_append_only(tmp_path) -> None:
    evidence = _evidence()
    result = _qualification(evidence)
    qual_store = QualificationResultStore.from_root(tmp_path / "qual")
    qual_store.write(result, tmp_path / "qual" / "qualification_result.json")
    candidate = form_candidate(
        result,
        evidence_identity=evidence,
        strategy_definition=_definition(),
        qualification_store=qual_store,
    )
    registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    assert registry.register(candidate) == candidate
    assert registry.register(candidate) == candidate
    assert registry.find_by_id(candidate.candidate_id) == candidate

    lifecycle = CandidateLifecycleStore(tmp_path / "lifecycle.jsonl")
    lifecycle.append(candidate.candidate_id, "FORMED", reason="formed")
    lifecycle.append(candidate.candidate_id, "RETIRED", reason="retired")
    assert lifecycle.current(candidate.candidate_id).status == "RETIRED"


def test_certification_store_rejects_same_id_different_payload(tmp_path) -> None:
    package = {
        "candidate_id": "candidate-1",
        "research_run_id": "run-1",
        "hypothesis_id": "hyp-1",
        "evidence_fingerprint": "0" * 64,
        "qualification_result_ref": "qual-1",
        "criteria": {
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
            "evidence_integrity": "PASS",
            "provenance_integrity": "PASS",
        },
        "numbers": {"net_ci_low_bps": 25.0, "sample_count": 50, "net_edge_bps": 30.0},
        "mechanical_checks": {"ok": True},
    }
    decision = evaluate_certification(
        package, evidence_type_verified=DIRECTIONAL_TRADE_EDGE
    )
    store = DecisionStore.from_root(tmp_path)
    target = tmp_path / "certification_decision.json"
    store.write(decision, target)
    changed = decision.model_copy(update={"decision_reason": "tampered"})
    with pytest.raises(FileExistsError):
        store.write(changed, target)


def test_authority_requires_explicit_grant_and_matches_identity(tmp_path) -> None:
    candidate = Candidate(
        research_unit_ref="unit-1",
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="2" * 64,
        hypothesis_ref="hyp-1",
        strategy_identity=_definition().strategy_identity,
        strategy_version="v1",
        evidence_identity_ref=_evidence().identity_id,
        evidence_identity_fingerprint=_evidence().evidence_identity_fingerprint,
    )
    decision = evaluate_certification(
        {
            "candidate_id": candidate.candidate_id,
            "research_run_id": "run-1",
            "hypothesis_id": "hyp-1",
            "evidence_fingerprint": "0" * 64,
            "qualification_result_ref": "qual-1",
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
                "sample_count": 50,
                "net_edge_bps": 30.0,
            },
            "mechanical_checks": {"ok": True},
        },
        evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
    )
    authority = ProductionStrategyAuthority(tmp_path / "authority.jsonl")
    record = authority.grant(
        candidate=candidate,
        decision=decision,
        strategy_definition=_definition(),
        effective_from=datetime.now(timezone.utc) - timedelta(minutes=1),
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        granted_by="human-1",
    )
    assert authority.resolve(
        candidate=candidate,
        decision=decision,
        strategy_definition=_definition(),
        now=datetime.now(timezone.utc),
    ) == record
    with pytest.raises(ProductionStrategyAuthorityError):
        authority.grant(
            candidate=candidate,
            decision=decision.model_copy(update={"candidate_id": "other"}),
            strategy_definition=_definition(),
            effective_from=record.effective_from,
            expires_at=record.expires_at,
            granted_by="human-1",
        )


def test_strategy_decision_identity_excludes_timestamps_and_persists(tmp_path) -> None:
    decision = StrategyDecision(
        action=StrategyAction.HOLD,
        authority_id="authority-1",
        candidate_id="candidate-1",
        certification_id="cert-1",
        certification_decision_ref="cert-1",
        certification_decision_fingerprint="a" * 64,
        strategy_identity="b" * 64,
        strategy_version="v1",
        evidence_identity_ref="c" * 64,
        evidence_id="c" * 64,
        decision_timestamp=datetime(2026, 9, 21, tzinfo=timezone.utc),
        decision_reason="hold",
    )
    replay = StrategyDecision(
        **{
            **decision.__dict__,
            "decision_timestamp": datetime(2030, 1, 1, tzinfo=timezone.utc),
        }
    )
    assert replay.strategy_decision_id == decision.strategy_decision_id
    store = StrategyDecisionStore(tmp_path / "decisions.jsonl")
    store.write(decision)
    assert store.find_by_id(decision.strategy_decision_id) == decision
