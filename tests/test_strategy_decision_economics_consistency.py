from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from hashlib import sha256

import pytest

import sigforge.application.production_strategy_decision as producer
from sigforge.application.canonical_confidence import ConfidenceSource, produce_canonical_confidence
from sigforge.application.canonical_expected_economics import produce_expected_economics
from sigforge.application.evidence_binding import produce_bound_evidence_package
from sigforge.application.production_strategy_decision import (
    ProductionStrategyDecisionError,
    produce_canonical_strategy_decision_from_evidence,
)
from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.application.production_strategy_registry import (
    ProductionStrategyRecord,
    ProductionStrategyRegistry,
)
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.canonical_serialization import fingerprint
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.application.strategy_engine.contract import StrategyAction, StrategyDecision
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
from sigforge.layer7_evolution.ledger import EvaluationLedger
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import sys

_evidence_binding_tests_spec = spec_from_file_location(
    "sigforge_test_evidence_binding_fixture",
    Path(__file__).with_name("test_evidence_binding.py"),
)
assert _evidence_binding_tests_spec is not None
_evidence_binding_tests = module_from_spec(_evidence_binding_tests_spec)
sys.modules[_evidence_binding_tests_spec.name] = _evidence_binding_tests
assert _evidence_binding_tests_spec.loader is not None
_evidence_binding_tests_spec.loader.exec_module(_evidence_binding_tests)
_canonical_substrate_fixture = _evidence_binding_tests._fixture


def _world(tmp_path):
    # This fixture uses the test_evidence_binding contract builders for typed
    # ResearchRun/CanonicalSequence and a synthetic, isolated ledger.
    run, sequence, seed_ledger, _ = _canonical_substrate_fixture(tmp_path, count=31)
    seed_row = seed_ledger.by_kind("alpha_validation")[0]
    trace_id = str(seed_row["trace_id"])
    payload = dict(seed_row["payload"])
    payload["timestamp"] = datetime.now(timezone.utc).isoformat()
    ledger = EvaluationLedger(tmp_path / "producer-alpha-validation.db")
    ledger.append(
        trace_id=trace_id,
        symbol="SOL/USDT",
        kind="alpha_validation",
        payload=payload,
    )
    evidence = validate_alpha_evidence(
        payload,
        hypothesis_id=run.hypothesis_identity.production_hypothesis_id,
        tca_bps=17.0,
        expected_horizon=str(6),
    )
    assert evidence is not None
    from sigforge.application.research_run_store import verify_run_binding

    identity = EvidenceIdentityV1.from_substrate(
        verify=verify_run_binding,
        run=run,
        sequence=sequence,
        evidence_type=evidence.evidence_type,
        horizon=6,
        validation_trace_ids=(trace_id,),
    )
    definition = CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-bound-evidence-test",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"symbol": "SOL/USDT", "horizon": identity.horizon},
        feature_dependency_identity="features-bound-evidence-test",
        model_dependency_identity="model-bound-evidence-test",
        source_hypothesis_ref=identity.production_hypothesis_id,
    )
    candidate = Candidate(
        research_unit_ref=identity.research_unit_ref,
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256=identity.lock_sha256,
        hypothesis_ref=identity.production_hypothesis_id,
        strategy_identity=definition.strategy_identity,
        strategy_version=definition.strategy_version,
        evidence_identity_ref=identity.identity_id,
        evidence_identity_fingerprint=identity.evidence_identity_fingerprint,
        economic_unit_version=identity.economic_unit_version,
        symbol="SOL/USDT",
        horizon=identity.horizon,
        direction="long",
        regime_scope="all",
    )
    bound = produce_bound_evidence_package(
        evidence=evidence,
        run=run,
        sequence=sequence,
        candidate_id=candidate.candidate_id,
        ledger=ledger,
        horizon=identity.horizon,
        research_unit_id=identity.research_unit_ref,
        preregistration_lock_sha256=identity.lock_sha256,
        window_returns_source=str(payload["window_returns_source"]),
        producer_identity="unit-test-only",
    )
    assert bound is not None
    criteria = {
        "oos": "PASS",
        "robustness": "PASS",
        "replication": "PASS",
        "multiplicity": "PASS",
        "evidence_integrity": "PASS",
        "provenance_integrity": "PASS",
    }
    input_fp = sha256(candidate.candidate_id.encode("utf-8")).hexdigest()
    cert_payload = {
        "fingerprint_target": "certification_decision_v1",
        "candidate_id": candidate.candidate_id,
        "research_run_id": identity.research_run_id,
        "hypothesis_id": identity.production_hypothesis_id,
        "decision": "CERTIFIED",
        "decision_reason": "isolated test fixture only",
        "criteria_results": dict(sorted(criteria.items())),
        "evidence_fingerprint": bound.package.evidence_fingerprint,
        "certification_rules_version": "unit-test-v1",
        "certification_input_fingerprint": input_fp,
    }
    decision_id = fingerprint(cert_payload)
    decision_fingerprint = fingerprint(
        {
            "fingerprint_target": "certification_decision_integrity_v1",
            "decision_id": decision_id,
            "decision": "CERTIFIED",
            "criteria_results": dict(sorted(criteria.items())),
        }
    )
    certification = CertificationDecision(
        candidate_id=candidate.candidate_id,
        research_run_id=identity.research_run_id,
        hypothesis_id=identity.production_hypothesis_id,
        decision="CERTIFIED",
        decision_reason="isolated test fixture only",
        criteria_results=criteria,
        evidence_fingerprint=bound.package.evidence_fingerprint,
        certification_rules_version="unit-test-v1",
        decision_id=decision_id,
        decision_fingerprint=decision_fingerprint,
        decision_timestamp_utc=datetime.now(timezone.utc),
        certification_input_fingerprint=input_fp,
    )
    now = datetime.now(timezone.utc).replace(microsecond=0)
    registry = ProductionStrategyRegistry(tmp_path / "production-registry.json")
    authority = registry.upsert(
        ProductionStrategyRecord(
            strategy_id="",
            strategy_identity=definition.strategy_identity,
            strategy_version=definition.strategy_version,
            candidate_id=candidate.candidate_id,
            certification_decision_ref=certification.decision_id,
            certification_decision_fingerprint=certification.decision_fingerprint,
            evidence_fingerprint=certification.evidence_fingerprint,
            status="ACTIVE",
            effective_from=(now - timedelta(hours=1)).isoformat(),
            expires_at=(now + timedelta(days=1)).isoformat(),
            granted_by="unit-test-only",
        )
    )
    economics = produce_expected_economics(evidence)
    confidence = produce_canonical_confidence(
        ConfidenceSource(
            net_edge_bps=evidence.net_edge_bps,
            ci_low_bps=evidence.ci_low,
            sample_count=evidence.sample_count,
        )
    )
    content = StrategyDecision(
        action=StrategyAction.OPEN_LONG,
        direction="long",
        candidate_id=candidate.candidate_id,
        evidence_id=trace_id,
        confidence=confidence,
        expected_gross_edge_bps=economics.expected_gross_edge_bps,
        expected_cost_bps=economics.expected_cost_bps,
        expected_net_edge_bps=economics.expected_net_edge_bps,
        net_edge_ci_low_bps=economics.net_edge_ci_low_bps,
        net_edge_ci_high_bps=economics.net_edge_ci_high_bps,
        horizon=identity.horizon,
    )
    return {
        "run": run,
        "sequence": sequence,
        "ledger": ledger,
        "evidence": evidence,
        "trace_id": trace_id,
        "identity": identity,
        "bound": bound,
        "definition": definition,
        "candidate": candidate,
        "certification": certification,
        "registry": registry,
        "authority": authority,
        "content": content,
        "now": now,
    }


def _produce(world, content=None, evidence=None, **overrides):
    values = {
        "content": content or world["content"],
        "evidence": world["evidence"] if evidence is None else evidence,
        "evidence_identity": world["identity"],
        "bound_evidence_package": world["bound"],
        "research_run": world["run"],
        "canonical_sequence": world["sequence"],
        "evidence_ledger": world["ledger"],
        "authority_registry": world["registry"],
        "candidate": world["candidate"],
        "certification_decision": world["certification"],
        "strategy_definition": world["definition"],
        "strategy_decision_store": object(),
        "foundation_resolver": object(),
        "canonical_adapter": object(),
        "symbol": "SOL/USDT",
        "clock": lambda: world["now"],
    }
    values.update(overrides)
    return produce_canonical_strategy_decision_from_evidence(**values)


def test_verified_evidence_identity_and_exact_economics_reach_canonical_producer(
    tmp_path, monkeypatch
) -> None:
    world = _world(tmp_path)
    calls = []
    decision_path = tmp_path / "decision-store.jsonl"
    decision_store = StrategyDecisionStore(decision_path)
    authority_rows_before = world["registry"].records()

    def capture(content, **kwargs):
        calls.append((content, kwargs))
        return content

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", capture)
    result = _produce(world, strategy_decision_store=decision_store)

    assert len(calls) == 1
    assert calls[0][1]["authority"].authority_id == world["authority"].authority_id
    assert calls[0][0].expected_net_edge_bps == world["content"].expected_net_edge_bps
    assert result.strategy_decision_id == world["content"].strategy_decision_id
    assert not decision_path.exists()
    assert world["registry"].records() == authority_rows_before
    assert not {"authorization_store", "attempt_ledger", "oms", "venue"}.intersection(
        calls[0][1]
    )


def test_engine_economics_mismatch_fails_before_canonical_producer(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    content = replace(
        world["content"], expected_gross_edge_bps=world["content"].expected_gross_edge_bps + 1
    )
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(
        ProductionStrategyDecisionError,
        match="ENGINE_ECONOMICS_MISMATCH:expected_gross_edge_bps",
    ):
        _produce(world, content=content)
    assert called is False


def test_missing_engine_economics_fails_before_canonical_producer(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    content = replace(world["content"], confidence=None)
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(
        ProductionStrategyDecisionError,
        match="ENGINE_ECONOMICS_MISSING:confidence",
    ):
        _produce(world, content=content)
    assert called is False


def test_alpha_evidence_trace_must_match_candidate_identity(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    bad_evidence = replace(
        world["evidence"], evidence_fingerprints={"validation_trace_id": "trace-substituted"}
    )
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(ProductionStrategyDecisionError, match="TRACE_BINDING_MISMATCH"):
        _produce(world, evidence=bad_evidence)
    assert called is False


def test_multiple_matching_active_authorities_fail_closed(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    duplicate = replace(
        world["authority"],
        authority_id="",
        record_fingerprint="",
        expires_at=(world["now"] + timedelta(days=2)).isoformat(),
    )
    world["registry"].upsert(duplicate)
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(ProductionStrategyDecisionError, match="AMBIGUOUS"):
        _produce(world)
    assert called is False




def test_candidate_must_reference_the_same_evidence_identity(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    bad_candidate = world["candidate"].model_copy(
        update={"evidence_identity_fingerprint": "0" * 64}
    )
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(
        ProductionStrategyDecisionError, match="CANDIDATE_EVIDENCE_IDENTITY_MISMATCH"
    ):
        _produce(world, candidate=bad_candidate)
    assert called is False


def test_certification_must_bind_the_same_sealed_evidence_package(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    bad_certification = world["certification"].model_copy(
        update={"evidence_fingerprint": "0" * 64}
    )
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(
        ProductionStrategyDecisionError, match="CERTIFICATION_EVIDENCE_PACKAGE_MISMATCH"
    ):
        _produce(world, certification_decision=bad_certification)
    assert called is False


def test_strategy_engine_result_must_carry_bound_candidate_and_trace(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    content = replace(world["content"], evidence_id="trace-substituted")
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(ProductionStrategyDecisionError, match="ENGINE_EVIDENCE_TRACE_MISMATCH"):
        _produce(world, content=content)
    assert called is False


def test_alpha_economics_are_recomputed_from_the_bound_trace(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    bad_evidence = replace(
        world["evidence"],
        gross_edge_bps=world["evidence"].gross_edge_bps + 1.0,
    )
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(
        ProductionStrategyDecisionError,
        match="ALPHA_EVIDENCE_TRACE_VALUE_MISMATCH:gross_edge_bps",
    ):
        _produce(world, evidence=bad_evidence)
    assert called is False


def test_candidate_evidence_identity_mismatch_fails_closed(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    bad_candidate = world["candidate"].model_copy(
        update={"evidence_identity_fingerprint": "0" * 64}
    )
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(
        ProductionStrategyDecisionError, match="CANDIDATE_EVIDENCE_IDENTITY_MISMATCH"
    ):
        _produce(world, candidate=bad_candidate)
    assert called is False


def test_certification_fingerprint_must_bind_the_same_package(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    bad_certification = world["certification"].model_copy(
        update={"evidence_fingerprint": "0" * 64}
    )
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(
        ProductionStrategyDecisionError, match="CERTIFICATION_EVIDENCE_PACKAGE_MISMATCH"
    ):
        _produce(world, certification_decision=bad_certification)
    assert called is False


def test_engine_trace_must_match_bound_candidate_evidence(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    content = replace(world["content"], evidence_id="trace-substituted")
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(ProductionStrategyDecisionError, match="ENGINE_EVIDENCE_TRACE_MISMATCH"):
        _produce(world, content=content)
    assert called is False


def test_cost_assumption_is_rederived_from_the_bound_trace(tmp_path, monkeypatch) -> None:
    world = _world(tmp_path)
    bad_evidence = replace(world["evidence"], tca_bps=world["evidence"].tca_bps + 1.0)
    called = False

    def forbidden(_content, **_kwargs):
        nonlocal called
        called = True
        raise AssertionError("canonical producer must not be called")

    monkeypatch.setattr(producer, "produce_canonical_strategy_decision", forbidden)
    with pytest.raises(
        ProductionStrategyDecisionError,
        match="ALPHA_EVIDENCE_TRACE_VALUE_MISMATCH:tca_bps",
    ):
        _produce(world, evidence=bad_evidence)
    assert called is False


def test_real_producer_resolver_and_decision_store_integrate_in_one_call(tmp_path):
    """Synthetic, isolated typed evidence reaches the real canonical store path."""
    from datetime import timedelta

    from sigforge.application.candidate_provenance import (
        CandidateProvenanceBinding,
        CandidateProvenanceBindingStore,
    )
    from sigforge.application.candidate_registry import (
        CandidateLifecycleStore,
        CandidateRegistry,
    )
    from sigforge.application.decision_store import DecisionStore
    from sigforge.application.foundation_provenance import FoundationProvenanceResolver
    from sigforge.application.qualification_result_store import QualificationResultStore
    from sigforge.application.research_run_store import ResearchRunStore
    from sigforge.application.strategy_decision_store import StrategyDecisionStore
    from sigforge.application.strategy_definition_registry import StrategyDefinitionRegistry
    from sigforge.application.strategy_engine.strategy_decision_to_intent import (
        StrategyDecisionToTradeIntentAdapter,
    )
    from sigforge.contracts.qualification_result import QualificationResult

    world = _world(tmp_path)
    identity = world["identity"]
    candidate = world["candidate"]
    certification = world["certification"]
    definition = world["definition"]

    # All records below are test-only and scoped to pytest's temporary directory.
    qualification = QualificationResult(
        research_unit_ref=identity.research_unit_ref,
        research_unit_identity_sha256=candidate.research_unit_identity_sha256,
        research_unit_lock_sha256=identity.lock_sha256,
        hypothesis_ref=identity.production_hypothesis_id,
        evaluation_contract_ref="canonical-integration-test-contract",
        claim_verdict_fingerprint="3" * 64,
        claim_status="CLAIMED",
        criterion_results={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
        qualification_status="QUALIFIED",
        evidence_refs={"measured": identity.evidence_identity_fingerprint},
        producer_identity="isolated-integration-test-only",
    )
    qualification_root = tmp_path / "qualification"
    qualification_store = QualificationResultStore.from_root(qualification_root)
    qualification_store.write(
        qualification, qualification_root / "qualification_result.json"
    )

    candidate_registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    candidate_registry.register(candidate)
    lifecycle_store = CandidateLifecycleStore(tmp_path / "candidate-lifecycle.jsonl")
    lifecycle_store.append(candidate.candidate_id, "FORMED", reason="isolated test")
    certification_store = DecisionStore.from_root(tmp_path / "certifications")
    certification_store.write(
        certification,
        tmp_path / "certifications" / "certification_decision.json",
    )
    binding_store = CandidateProvenanceBindingStore(tmp_path / "candidate-bindings.jsonl")
    binding_store.write(
        CandidateProvenanceBinding.build(
            candidate=candidate,
            qualification_result=qualification,
            evidence_identity=identity,
            certification_decision=certification,
            strategy_definition=definition,
        )
    )
    definition_registry = StrategyDefinitionRegistry(tmp_path / "definitions.jsonl")
    definition_registry.register(definition)
    research_run_store = ResearchRunStore.from_root(tmp_path / "research-runs")
    research_run_store.save_run(world["run"], world["sequence"])

    resolver = FoundationProvenanceResolver(
        authority_registry=world["registry"],
        decision_store=certification_store,
        candidate_registry=candidate_registry,
        binding_store=binding_store,
        qualification_store=qualification_store,
        evidence_identities={identity.identity_id: identity},
        research_run_store=research_run_store,
        strategy_definition_registry=definition_registry,
        candidate_lifecycle_store=lifecycle_store,
    )
    decision_path = tmp_path / "canonical-decisions.jsonl"
    strategy_store = StrategyDecisionStore(decision_path, provenance_resolver=resolver)
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=resolver,
        strategy_definition_registry=definition_registry,
        clock=lambda: world["now"],
    )
    content = replace(
        world["content"],
        expiry=world["now"] + timedelta(minutes=5),
        decision_timestamp=world["now"],
        decision_reason="isolated canonical integration test",
        position_size=Decimal("0.05"),
        notional_usdt=Decimal("10"),
        leverage=1,
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
        risk_budget_pct=Decimal("0.01"),
    )

    persisted = _produce(
        world,
        content=content,
        strategy_decision_store=strategy_store,
        foundation_resolver=resolver,
        canonical_adapter=adapter,
    )

    loaded = strategy_store.find_by_id(persisted.strategy_decision_id)
    foundation = resolver.resolve(loaded)
    assert loaded.canonical_payload() == persisted.canonical_payload()
    assert foundation.ok is True
    assert foundation.evidence_identity.identity_id == identity.identity_id
    assert foundation.certification_decision.decision_id == certification.decision_id
    assert len(decision_path.read_text(encoding="utf-8").splitlines()) == 1

    repeated = _produce(
        world,
        content=content,
        strategy_decision_store=strategy_store,
        foundation_resolver=resolver,
        canonical_adapter=adapter,
    )
    assert repeated.strategy_decision_id == persisted.strategy_decision_id
    assert len(decision_path.read_text(encoding="utf-8").splitlines()) == 1
