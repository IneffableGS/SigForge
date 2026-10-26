from __future__ import annotations

from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace

import pytest

from sigforge.application.candidate_provenance import (
    CandidateProvenanceBinding,
    CandidateProvenanceBindingStore,
    verify_candidate_provenance_binding,
)
from sigforge.application.candidate_formation import form_candidate
from sigforge.application.candidate_registry import CandidateRegistry
from sigforge.application.decision_store import DecisionStore, DecisionStoreError
from sigforge.application.evidence_identity_store import EvidenceIdentityStore
from sigforge.application.foundation_assembly import assemble_foundation
from sigforge.application.foundation_provenance import FoundationProvenanceResolver
from sigforge.application.production_strategy_authority import ProductionStrategyAuthority
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.strategy_definition_registry import (
    StrategyDefinitionRegistry,
    StrategyDefinitionRegistryError,
)
from sigforge.application.strategy_decision_store import (
    StrategyDecisionStore,
    StrategyDecisionStoreError,
)
from sigforge.application.strategy_engine.contract import StrategyAction, StrategyDecision
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition


HEX = "a" * 64


def _definition() -> CanonicalStrategyDefinition:
    return CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-1",
        strategy_version="v1",
        decision_definition={"action": "hold"},
        parameters={"symbol": "BTC/USDT", "horizon": 6},
        feature_dependency_identity="feature-v1",
        model_dependency_identity="model-v1",
        source_hypothesis_ref="hyp-1",
    )


def _candidate() -> Candidate:
    return Candidate(
        research_unit_ref="unit-1",
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="d" * 64,
        hypothesis_ref="hyp-1",
        strategy_identity=_definition().strategy_identity,
        strategy_version="v1",
        evidence_identity_ref=HEX,
        evidence_identity_fingerprint="b" * 64,
    )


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
        economic_unit_version="econ-v1",
        evidence_type="DIRECTIONAL_TRADE_EDGE",
        horizon=6,
        sample_n=50,
    )


def _qualification(evidence: EvidenceIdentityV1) -> QualificationResult:
    return QualificationResult(
        research_unit_ref="unit-1",
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="d" * 64,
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


def _decision(candidate: Candidate) -> CertificationDecision:
    decision = CertificationDecision(
        candidate_id=candidate.candidate_id,
        research_run_id=HEX,
        hypothesis_id=candidate.hypothesis_ref,
        decision="CERTIFIED",
        decision_reason="all criteria PASS",
        criteria_results={"oos": "PASS"},
        evidence_fingerprint="c" * 64,
        certification_rules_version="cert-v1",
        decision_id="0" * 64,
        decision_fingerprint="0" * 64,
        decision_timestamp_utc=datetime(2026, 9, 21, tzinfo=timezone.utc),
    )
    decision = decision.model_copy(update={"decision_id": decision.computed_decision_id})
    return decision.model_copy(
        update={"decision_fingerprint": decision.computed_decision_fingerprint}
    )


def test_strategy_definition_registry_resolves_exactly_one_and_rejects_collision(tmp_path):
    registry = StrategyDefinitionRegistry(tmp_path / "definitions.jsonl")
    definition = _definition()
    assert registry.register(definition) == definition
    assert registry.register(definition) == definition
    assert registry.resolve(definition.strategy_version_ref) == definition
    with pytest.raises(StrategyDefinitionRegistryError):
        registry.resolve("f" * 64)
    tampered = definition.model_copy(
        update={"decision_definition": {"action": "open"}}
    )
    with registry._path.open("a", encoding="utf-8") as handle:
        import json

        handle.write(
            json.dumps(
                {
                    "kind": "strategy_definition",
                    "strategy_version_ref": definition.strategy_version_ref,
                    "definition": tampered.model_dump(mode="json"),
                }
            )
            + "\n"
        )
    with pytest.raises(StrategyDefinitionRegistryError):
        registry.register(definition)
    with pytest.raises(StrategyDefinitionRegistryError):
        registry.resolve(definition.strategy_version_ref)


def test_candidate_provenance_binding_is_external_and_fail_closed(tmp_path):
    candidate = _candidate()
    evidence = _evidence()
    qualification = _qualification(evidence)
    decision = _decision(candidate)
    binding = CandidateProvenanceBinding.build(
        candidate=candidate,
        qualification_result=qualification,
        evidence_identity=evidence,
        certification_decision=decision,
        strategy_definition=_definition(),
    )
    assert "qualification_result_ref" not in candidate.canonical_payload()
    assert "evidence_identity_ref" not in candidate.canonical_payload()
    store = CandidateProvenanceBindingStore(tmp_path / "bindings.jsonl")
    store.write(binding)
    verdict = verify_candidate_provenance_binding(
        candidate=candidate,
        binding=store.find_by_candidate_id(candidate.candidate_id),
        qualification_result=qualification,
        evidence_identity=evidence,
        certification_decision=decision,
        strategy_definition=_definition(),
    )
    assert verdict.ok
    tampered = verify_candidate_provenance_binding(
            candidate=candidate,
            binding=binding.model_copy(update={"candidate_id": "f" * 64}),
            qualification_result=qualification,
            evidence_identity=evidence,
            certification_decision=decision,
            strategy_definition=_definition(),
        )
    assert not tampered.ok


def test_decision_store_recomputes_supplied_identity(tmp_path):
    candidate = _candidate()
    decision = _decision(candidate)
    store = DecisionStore.from_root(tmp_path)
    with pytest.raises(DecisionStoreError):
        store.write(decision.model_copy(update={"decision_id": "f" * 64}), tmp_path / "decision.json")


def test_strategy_decision_identity_excludes_legacy_fields_and_timestamps():
    decision = StrategyDecision(
        action=StrategyAction.HOLD,
        authority_id=HEX,
        candidate_id=HEX,
        certification_decision_ref=HEX,
        certification_decision_fingerprint=HEX,
        strategy_identity=HEX,
        strategy_version="v1",
        strategy_id="legacy-a",
        model_version="legacy-model-a",
        feature_version="legacy-feature-a",
        evidence_id="legacy-evidence-a",
        evidence_identity_ref=HEX,
        decision_timestamp=datetime(2026, 9, 21, tzinfo=timezone.utc),
    )
    replay = StrategyDecision(
        **{
            **decision.__dict__,
            "strategy_id": "legacy-b",
            "model_version": "legacy-model-b",
            "feature_version": "legacy-feature-b",
            "evidence_id": "legacy-evidence-b",
            "evidence_identity_ref": "f" * 64,
            "decision_timestamp": datetime(2030, 1, 1, tzinfo=timezone.utc),
        }
    )
    assert replay.strategy_decision_id == decision.strategy_decision_id


def test_strategy_decision_store_requires_complete_resolver(tmp_path):
    decision = StrategyDecision(
        action=StrategyAction.HOLD,
        authority_id=HEX,
        strategy_identity=HEX,
        strategy_version="v1",
    )
    store = StrategyDecisionStore(tmp_path / "decisions.jsonl", provenance_resolver=lambda _: None)
    with pytest.raises(StrategyDecisionStoreError):
        store.write(decision)


def test_offline_foundation_chain_resolves_back_to_research(tmp_path):
    evidence = _evidence()
    qualification = _qualification(evidence)
    definition = _definition()
    qualification_store = QualificationResultStore.from_root(tmp_path / "qualification")
    qualification_store.write(qualification, tmp_path / "qualification" / "qualification_result.json")
    candidate = form_candidate(
        qualification,
        evidence_identity=evidence,
        strategy_definition=definition,
        qualification_store=qualification_store,
    )
    decision = _decision(candidate)
    candidate_registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    binding_store = CandidateProvenanceBindingStore(tmp_path / "bindings.jsonl")
    decision_store = DecisionStore.from_root(tmp_path / "decisions")
    authority = ProductionStrategyAuthority(tmp_path / "authority.json")
    definition_registry = StrategyDefinitionRegistry(tmp_path / "definitions.jsonl")
    definition_registry.register(definition)
    run = SimpleNamespace(
        research_run_id=evidence.research_run_id,
        run_fingerprint=evidence.run_fingerprint,
        # ResearchRun.admission defaults to None (no data layer admission binding);
        # verify_run_binding reads it since 1c2b07b.
        admission=None,
        sequence_ref=SimpleNamespace(
            sequence_id=evidence.sequence_id,
            sequence_fingerprint=evidence.sequence_fingerprint,
        ),
    )
    sequence = SimpleNamespace(
        is_canonical=True,
        sequence_id=evidence.sequence_id,
        sequence_fingerprint=evidence.sequence_fingerprint,
        research_run_id=evidence.research_run_id,
    )
    research_store = SimpleNamespace(
        find_run=lambda _: run,
        load_sequence=lambda _: sequence,
    )
    evidence_store_path = tmp_path / "evidence_identities.jsonl"
    evidence_store_path.write_text(
        json.dumps(
            {
                "kind": "evidence_identity",
                "version": 1,
                "identity_id": evidence.identity_id,
                "identity": evidence.model_dump(mode="json"),
            }
        )
        + "\n",
        encoding="utf-8",
    )
    resolver = FoundationProvenanceResolver(
        authority_registry=authority.registry,
        decision_store=decision_store,
        candidate_registry=candidate_registry,
        binding_store=binding_store,
        qualification_store=qualification_store,
        evidence_identities=EvidenceIdentityStore(evidence_store_path),
        research_run_store=research_store,
        strategy_definition_registry=definition_registry,
    )
    strategy_store = StrategyDecisionStore(
        tmp_path / "strategy_decisions.jsonl", provenance_resolver=resolver
    )
    # The resolver checks the authority window against the wall clock, so the
    # human grant window must contain "now" (a fixed calendar window expires).
    now = datetime.now(timezone.utc)
    result = assemble_foundation(
        qualification_result=qualification,
        evidence_identity=evidence,
        strategy_definition=definition,
        qualification_store=qualification_store,
        candidate_registry=candidate_registry,
        certification_decision=decision,
        decision_store=decision_store,
        binding_store=binding_store,
        authority=authority,
        strategy_decision_store=strategy_store,
        effective_from=now - timedelta(days=1),
        expires_at=now + timedelta(days=9),
        granted_by="offline-human",
    )
    resolved = resolver.resolve(result.strategy_decision)
    assert resolved.ok
    assert resolved.research_run.research_run_id == evidence.research_run_id
