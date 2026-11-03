"""A-line gated integration — coordinator + evidence binding + real store/provenance.

Builds the full canonical foundation (authority registry, candidate registry,
provenance binding, certification decision store, qualification store,
definition registry, evidence identity map, run/sequence access) around the
economics-consistency world fixture, then drives the approved coordinator
through: success path (persist + read-back round-trip) and fail-closed paths.

Isolated: temp paths only; no OMS/venue; no production caller activation;
no production authorization is created (production authorization belongs after the StrategyDecision).
"""

from __future__ import annotations

from dataclasses import replace as dc_replace
from decimal import Decimal
from types import SimpleNamespace

import pytest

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
from sigforge.application.production_strategy_decision import (
    ProductionStrategyDecisionError,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.strategy_decision_coordinator import (
    orchestrate_canonical_strategy_decision,
    orchestrate_from_engine_context,
)
from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.application.strategy_definition_registry import StrategyDefinitionRegistry
from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    StrategyDecisionToTradeIntentAdapter,
)
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.contracts.qualification_result import QualificationResult
from tests.test_strategy_decision_economics_consistency import _world
from tests.test_evidence_binding import _fixture as _substrate_fixture
from sigforge.application.evidence_binding import (
    produce_bound_evidence_package,
)
from sigforge.contracts.economic_model import EconomicModel
from sigforge.contracts.economic_qualified import derive_economic_qualified
from sigforge.contracts.execution_feasible import ExecutionFeasible
from sigforge.application.production_strategy_registry import (
    ProductionStrategyRecord,
    ProductionStrategyRegistry,
)
from sigforge.application.canonical_confidence import (
    ConfidenceSource,
    produce_canonical_confidence,
)
from sigforge.application.canonical_expected_economics import (
    produce_expected_economics,
)
from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.layer7_evolution.alpha.evidence_validation import (
    validate_alpha_evidence,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.contracts.canonical_serialization import fingerprint
from hashlib import sha256
from datetime import datetime, timedelta, timezone


def _engine_decision(world):
    """World content enriched with the engine's risk/exit fields required by
    the canonical decision contract (``_validate_decision`` provenance set)."""
    return dc_replace(
        world["content"],
        expiry=world["now"] + timedelta(minutes=5),
        position_size=Decimal("0.05"),
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )


def _foundation(tmp_path, world):
    identity = world["identity"]
    definition = world["definition"]
    candidate = world["candidate"]
    qualification = QualificationResult(
        research_unit_ref=identity.research_unit_ref,
        research_unit_identity_sha256=candidate.research_unit_identity_sha256,
        research_unit_lock_sha256=identity.lock_sha256,
        hypothesis_ref=definition.source_hypothesis_ref,
        evaluation_contract_ref="contract-integration",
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
        producer_identity="integration-test",
    )
    qstore = QualificationResultStore.from_root(tmp_path / "qualification")
    qstore.write(
        qualification, tmp_path / "qualification" / "qualification_result.json"
    )
    cregistry = CandidateRegistry(tmp_path / "candidates.jsonl")
    cregistry.register(candidate)
    lifecycle = CandidateLifecycleStore(tmp_path / "candidate_lifecycle.jsonl")
    lifecycle.append(candidate.candidate_id, "FORMED", reason="integration test")
    dstore = DecisionStore.from_root(tmp_path / "certification")
    dstore.write(
        world["certification"],
        tmp_path / "certification" / "certification_decision.json",
    )
    binding = CandidateProvenanceBinding.build(
        candidate=candidate,
        qualification_result=qualification,
        evidence_identity=identity,
        certification_decision=world["certification"],
        strategy_definition=definition,
    )
    bstore = CandidateProvenanceBindingStore(tmp_path / "bindings.jsonl")
    bstore.write(binding)
    research_run_store = SimpleNamespace(
        find_run=lambda _rid: SimpleNamespace(
            research_run_id=identity.research_run_id,
            run_fingerprint=getattr(identity, "run_fingerprint", None),
            admission=None,
            sequence_ref=SimpleNamespace(
                sequence_id=identity.sequence_id,
                sequence_fingerprint=identity.sequence_fingerprint,
            ),
        ),
        load_sequence=lambda _sid: SimpleNamespace(
            is_canonical=True,
            sequence_id=identity.sequence_id,
            sequence_fingerprint=identity.sequence_fingerprint,
            research_run_id=identity.research_run_id,
        ),
    )
    dregistry = StrategyDefinitionRegistry(tmp_path / "definitions.jsonl")
    dregistry.register(definition)
    resolver = FoundationProvenanceResolver(
        authority_registry=world["registry"],
        decision_store=dstore,
        candidate_registry=cregistry,
        binding_store=bstore,
        qualification_store=qstore,
        evidence_identities={identity.identity_id: identity},
        research_run_store=research_run_store,
        strategy_definition_registry=dregistry,
        candidate_lifecycle_store=lifecycle,
    )
    store = StrategyDecisionStore(
        tmp_path / "strategy_decisions.jsonl", provenance_resolver=resolver
    )
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=store,
        foundation_provenance_resolver=resolver,
        strategy_definition_registry=dregistry,
        clock=lambda: world["now"],
    )
    return resolver, store, adapter


def _row_count(tmp_path) -> int:
    path = tmp_path / "strategy_decisions.jsonl"
    if not path.is_file():
        return 0
    return len(
        [x for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    )


def test_coordinator_persists_and_readback_roundtrip(tmp_path) -> None:
    world = _world(tmp_path)
    resolver, store, adapter = _foundation(tmp_path, world)
    persisted = orchestrate_canonical_strategy_decision(
        engine_decision=_engine_decision(world),
        evidence=world["evidence"],
        candidate=world["candidate"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        strategy_decision_store=store,
        foundation_resolver=resolver,
        canonical_adapter=adapter,
        symbol="SOL/USDT",
        evidence_identity=world["identity"],
        bound_evidence_package=world["bound"],
        research_run=world["run"],
        canonical_sequence=world["sequence"],
        evidence_ledger=world["ledger"],
        authority_registry=world["registry"],
        clock=lambda: world["now"],
    )
    assert persisted.strategy_decision_id
    assert persisted.authority_id == world["authority"].authority_id
    assert persisted.candidate_id == world["candidate"].candidate_id
    read_back = store.find_by_id(persisted.strategy_decision_id)
    assert read_back.strategy_decision_id == persisted.strategy_decision_id
    assert _row_count(tmp_path) == 1


def test_coordinator_missing_evidence_fails_before_persistence(tmp_path) -> None:
    world = _world(tmp_path)
    resolver, store, adapter = _foundation(tmp_path, world)
    with pytest.raises(ProductionStrategyDecisionError):
        orchestrate_canonical_strategy_decision(
            engine_decision=_engine_decision(world),
            evidence=None,
            candidate=world["candidate"],
            certification_decision=world["certification"],
            strategy_definition=world["definition"],
            strategy_decision_store=store,
            foundation_resolver=resolver,
            canonical_adapter=adapter,
            symbol="SOL/USDT",
            authority_registry=world["registry"],
            clock=lambda: world["now"],
        )
    assert _row_count(tmp_path) == 0


def test_coordinator_reject_short_circuit_real_store(tmp_path) -> None:
    world = _world(tmp_path)
    resolver, store, adapter = _foundation(tmp_path, world)
    content = world["content"]
    reject = StrategyDecision(
        **{**content.__dict__, "action": StrategyAction.REJECT, "direction": None}
    )
    result = orchestrate_canonical_strategy_decision(
        engine_decision=reject,
        evidence=world["evidence"],
        candidate=world["candidate"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        strategy_decision_store=store,
        foundation_resolver=resolver,
        canonical_adapter=adapter,
        symbol="SOL/USDT",
        authority_registry=world["registry"],
        clock=lambda: world["now"],
    )
    assert result.action == StrategyAction.REJECT
    assert _row_count(tmp_path) == 0


def _world_n(tmp_path, *, count: int = 60):
    """The economics `_world` chain parameterised by substrate sample count.

    Synthetic test data only (honestly labeled): exercises the real engine /
    gate / producer / store code paths at production-style sample floors."""

    run, sequence, seed_ledger, _ = _substrate_fixture(
        tmp_path / "substrate", count=count
    )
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


def test_coordinator_full_positive_path_real_engine_persists(tmp_path) -> None:
    """DEV-09 forward path: real Market/Risk context objects -> real engine
    run under the M06 gate -> real producer persistence -> store read-back.

    Synthetic test data at production-style sample floors (60 >= 50); this is
    fixture verification, not real-source or production evidence."""
    world = _world_n(tmp_path, count=60)
    from tests.test_strategy_decision_context_integration import _truth_set
    resolver, store, adapter = _foundation(tmp_path, world)
    eq, feas = _truth_set(world)

    from sigforge.application.strategy_engine.contract import (
        MarketContext as MC,
        RiskContext as RC,
    )

    market = MC(
        symbol="SOL/USDT",
        timestamp=world["now"],
        regime="trending",
        liquidity_usdt=Decimal("1000000"),
    )
    risk = RC(equity_usdt=Decimal("10000"))
    result = orchestrate_from_engine_context(
        canonical_candidate=world["candidate"],
        evidence=world["evidence"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        market=market,
        risk=risk,
        evidence_trace_id=world["trace_id"],
        evidence_identity=world["identity"],
        bound_evidence_package=world["bound"],
        research_run=world["run"],
        canonical_sequence=world["sequence"],
        evidence_ledger=world["ledger"],
        strategy_decision_store=store,
        foundation_resolver=resolver,
        canonical_adapter=adapter,
        symbol="SOL/USDT",
        authority_registry=world["registry"],
        economic_qualified=eq,
        execution_feasible=feas,
        now=world["now"],
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    assert result.action == StrategyAction.OPEN_LONG
    assert result.strategy_decision_id
    assert result.risk_budget_usdt == Decimal("5000")
    read_back = store.find_by_id(result.strategy_decision_id)
    assert read_back.strategy_decision_id == result.strategy_decision_id
    assert read_back.evidence_id == world["trace_id"]
    assert _row_count(tmp_path) == 1
