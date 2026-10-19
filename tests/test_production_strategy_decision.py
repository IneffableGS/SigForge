"""Canonical production StrategyDecision producer (CORE-CONVERGENCE-R2 SG-03).

The chain below is a TEST-ONLY fixture: it lives entirely in ``tmp_path`` and
writes no production registry, canonical root or authority artifact.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.candidate_formation import form_candidate
from sigforge.application.production_execution_attempt_ledger import (
    ProductionExecutionAttemptLedger,
)
from sigforge.application.production_execution_authorization_producer import (
    produce_production_execution_authorization,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.contracts.production_execution_authorization import RiskScope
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
from sigforge.application.production_strategy_authority import (
    ProductionStrategyAuthority,
)
from sigforge.application.production_strategy_decision import (
    ProductionStrategyDecisionError,
    produce_canonical_strategy_decision,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.research_certification import evaluate_certification
from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.application.strategy_definition_registry import StrategyDefinitionRegistry
from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    StrategyDecisionToTradeIntentAdapter,
)
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE

SYMBOL = "BTC/USDT"


def _definition() -> CanonicalStrategyDefinition:
    return CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-production-decision",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"horizon": 6, "symbol": SYMBOL},
        feature_dependency_identity="features-production-decision-v1",
        model_dependency_identity="model-production-decision-v1",
        source_hypothesis_ref="hyp-production-decision",
    )


def _content(*, now: datetime, **overrides) -> StrategyDecision:
    values = dict(
        action=StrategyAction.OPEN_LONG,
        direction="long",
        expected_gross_edge_bps=Decimal("30"),
        expected_cost_bps=Decimal("5"),
        expected_net_edge_bps=Decimal("25"),
        net_edge_ci_low_bps=Decimal("28"),
        confidence=Decimal("0.8"),
        horizon=6,
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
        risk_budget_pct=Decimal("0.01"),
        position_size=Decimal("0.05"),
        notional_usdt=Decimal("10"),
        leverage=1,
        expiry=now + timedelta(minutes=5),
        decision_timestamp=now,
        decision_reason="production decision fixture",
    )
    values.update(overrides)
    return StrategyDecision(**values)  # type: ignore[arg-type]


def _chain(tmp_path, *, now: datetime):
    evidence = EvidenceIdentityV1(
        research_run_id="a" * 64,
        run_fingerprint="b" * 64,
        sequence_id="c" * 64,
        sequence_fingerprint="c" * 64,
        research_unit_ref="unit-production-decision",
        lock_sha256="d" * 64,
        dataset_identity_fingerprint="e" * 64,
        hypothesis_identity_fingerprint="f" * 64,
        production_hypothesis_id="hyp-production-decision",
        economic_unit_version="econ-production-decision",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
        horizon=6,
        sample_n=50,
    )
    definition = _definition()
    qualification = QualificationResult(
        research_unit_ref=evidence.research_unit_ref,
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="d" * 64,
        hypothesis_ref=definition.source_hypothesis_ref,
        evaluation_contract_ref="contract-production-decision",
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
        producer_identity="production-decision-test",
    )
    qualification_store = QualificationResultStore.from_root(tmp_path / "qualification")
    qualification_store.write(
        qualification, tmp_path / "qualification" / "qualification_result.json"
    )
    candidate = form_candidate(
        qualification,
        evidence_identity=evidence,
        strategy_definition=definition,
        qualification_store=qualification_store,
    )
    candidate_registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    candidate_registry.register(candidate)
    candidate_lifecycle_store = CandidateLifecycleStore(
        tmp_path / "candidate_lifecycle.jsonl"
    )
    candidate_lifecycle_store.append(
        candidate.candidate_id, "FORMED", reason="production-decision test"
    )
    certification = evaluate_certification(
        {
            "candidate_id": candidate.candidate_id,
            "research_run_id": evidence.research_run_id,
            "hypothesis_id": candidate.hypothesis_ref,
            "evidence_fingerprint": "0" * 64,
            "qualification_result_ref": qualification.result_id,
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
    decision_store = DecisionStore.from_root(tmp_path / "certification")
    decision_store.write(
        certification, tmp_path / "certification" / "certification_decision.json"
    )
    binding_store = CandidateProvenanceBindingStore(tmp_path / "bindings.jsonl")
    binding_store.write(
        CandidateProvenanceBinding.build(
            candidate=candidate,
            qualification_result=qualification,
            evidence_identity=evidence,
            certification_decision=certification,
            strategy_definition=definition,
        )
    )
    authority = ProductionStrategyAuthority(tmp_path / "authority.json")
    definition_registry = StrategyDefinitionRegistry(tmp_path / "definitions.jsonl")
    definition_registry.register(definition)
    authority_record = authority.grant(
        candidate=candidate,
        decision=certification,
        strategy_definition=definition,
        effective_from=now - timedelta(days=1),
        expires_at=now + timedelta(days=1),
        granted_by="production-decision-human",
    )
    research_store = SimpleNamespace(
        find_run=lambda _: SimpleNamespace(
            research_run_id=evidence.research_run_id,
            run_fingerprint=evidence.run_fingerprint,
            admission=None,
            sequence_ref=SimpleNamespace(
                sequence_id=evidence.sequence_id,
                sequence_fingerprint=evidence.sequence_fingerprint,
            ),
        ),
        load_sequence=lambda _: SimpleNamespace(
            is_canonical=True,
            sequence_id=evidence.sequence_id,
            sequence_fingerprint=evidence.sequence_fingerprint,
            research_run_id=evidence.research_run_id,
        ),
    )
    resolver = FoundationProvenanceResolver(
        authority_registry=authority.registry,
        decision_store=decision_store,
        candidate_registry=candidate_registry,
        binding_store=binding_store,
        qualification_store=qualification_store,
        evidence_identities={evidence.identity_id: evidence},
        research_run_store=research_store,
        strategy_definition_registry=definition_registry,
        candidate_lifecycle_store=candidate_lifecycle_store,
    )
    strategy_store = StrategyDecisionStore(
        tmp_path / "strategy_decisions.jsonl", provenance_resolver=resolver
    )
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=resolver,
        strategy_definition_registry=definition_registry,
        clock=lambda: now,
    )
    return SimpleNamespace(
        now=now,
        evidence=evidence,
        definition=definition,
        definition_registry=definition_registry,
        candidate=candidate,
        certification=certification,
        authority_record=authority_record,
        resolver=resolver,
        strategy_store=strategy_store,
        adapter=adapter,
    )


def _produce(tmp_path, *, overrides=None, symbol=SYMBOL, chain=None):
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = chain or _chain(tmp_path, now=now)
    return produce_canonical_strategy_decision(
        _content(now=chain.now, **(overrides or {})),
        authority=chain.authority_record,
        candidate=chain.candidate,
        certification_decision=chain.certification,
        strategy_definition=chain.definition,
        strategy_decision_store=chain.strategy_store,
        foundation_resolver=chain.resolver,
        canonical_adapter=chain.adapter,
        symbol=symbol,
        clock=lambda: chain.now,
    )


def test_complete_provenance_is_accepted_and_persisted(tmp_path) -> None:
    decision = _produce(tmp_path)

    assert decision.authority_id
    assert decision.candidate_id
    assert decision.certification_decision_ref
    assert decision.certification_decision_fingerprint
    assert decision.strategy_identity
    assert decision.strategy_version == "v1"

    store = StrategyDecisionStore(tmp_path / "strategy_decisions.jsonl")
    persisted = store.find_by_id(decision.strategy_decision_id)
    assert persisted.canonical_payload() == decision.canonical_payload()


def test_decision_id_is_the_canonical_payload_fingerprint(tmp_path) -> None:
    from sigforge.contracts.canonical_serialization import fingerprint

    decision = _produce(tmp_path)
    assert decision.strategy_decision_id == fingerprint(decision.canonical_payload())
    assert decision.strategy_decision_fingerprint == decision.strategy_decision_id
    # the content-only identity from the strategy engine must not survive
    assert decision.strategy_decision_id != _content(now=decision.decision_timestamp).strategy_decision_id


def test_recording_timestamp_does_not_change_identity(tmp_path) -> None:
    chain = _chain(tmp_path, now=datetime.now(timezone.utc).replace(microsecond=0))
    first = _produce(tmp_path, chain=chain)
    second_content = _content(now=chain.now)
    second = produce_canonical_strategy_decision(
        second_content,
        authority=chain.authority_record,
        candidate=chain.candidate,
        certification_decision=chain.certification,
        strategy_definition=chain.definition,
        strategy_decision_store=chain.strategy_store,
        foundation_resolver=chain.resolver,
        canonical_adapter=chain.adapter,
        symbol=SYMBOL,
        clock=lambda: chain.now,
    )
    assert first.strategy_decision_id == second.strategy_decision_id


def test_produced_decision_is_consumable_by_the_c06_seam(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    decision = _produce(tmp_path, chain=chain)
    # a fresh store + adapter over the same durable graph, independent of the
    # instances the producer used
    fresh_store = StrategyDecisionStore(
        tmp_path / "strategy_decisions.jsonl",
        provenance_resolver=chain.resolver,
    )
    authorization_store = ProductionExecutionAuthorizationStore(
        tmp_path / "authorizations.jsonl"
    )
    attempt_ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    authorization = produce_production_execution_authorization(
        strategy_decision_id=decision.strategy_decision_id,
        approved_by="HUMAN_GOVERNANCE_DECISION",
        approval_provenance="production strategy decision test fixture",
        symbol=SYMBOL,
        account_scope="FUT-ACCT-SCOPE-1",
        maximum_notional=Decimal("50"),
        maximum_capital=Decimal("50"),
        risk_scope=RiskScope(
            maximum_position=Decimal("1"),
            maximum_leverage=5,
            maximum_loss_usdt=Decimal("5"),
        ),
        valid_from=now - timedelta(minutes=5),
        valid_until=now + timedelta(minutes=5),
        store=authorization_store,
        strategy_decision_store=fresh_store,
        canonical_adapter=StrategyDecisionToTradeIntentAdapter(
            strategy_decision_store=fresh_store,
            foundation_provenance_resolver=chain.resolver,
            strategy_definition_registry=chain.definition_registry,
            clock=lambda: now,
        ),
        now=now,
    )
    fresh_adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=fresh_store,
        foundation_provenance_resolver=chain.resolver,
        strategy_definition_registry=chain.definition_registry,
        authorization_store=authorization_store,
        attempt_ledger=attempt_ledger,
        clock=lambda: now,
    )
    intent = fresh_adapter.adapt(decision.strategy_decision_id, symbol=SYMBOL)
    assert intent.intent_source is IntentSource.STRATEGY_DECISION
    assert intent.authorization_id == authorization.authorization_id


def test_content_that_already_carries_provenance_is_refused(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    canonical_content = _content(
        now=now, authority_id="authority-already", strategy_identity="identity-already"
    )
    with pytest.raises(ProductionStrategyDecisionError, match="ALREADY_CANONICAL"):
        produce_canonical_strategy_decision(
            canonical_content,
            authority=chain.authority_record,
            candidate=chain.candidate,
            certification_decision=chain.certification,
            strategy_definition=chain.definition,
            strategy_decision_store=chain.strategy_store,
            foundation_resolver=chain.resolver,
            canonical_adapter=chain.adapter,
            symbol=SYMBOL,
            clock=lambda: now,
        )


def test_non_active_authority_is_refused(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    inactive = SimpleNamespace(
        **{**vars(chain.authority_record), "status": "SUPERSEDED"}
    )
    with pytest.raises(ProductionStrategyDecisionError, match="AUTHORITY_NOT_ACTIVE"):
        produce_canonical_strategy_decision(
            _content(now=now),
            authority=inactive,
            candidate=chain.candidate,
            certification_decision=chain.certification,
            strategy_definition=chain.definition,
            strategy_decision_store=chain.strategy_store,
            foundation_resolver=chain.resolver,
            canonical_adapter=chain.adapter,
            symbol=SYMBOL,
            clock=lambda: now,
        )


def test_wrong_candidate_is_refused(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    with pytest.raises(ProductionStrategyDecisionError, match="AUTHORITY_CANDIDATE_MISMATCH"):
        produce_canonical_strategy_decision(
            _content(now=now),
            authority=chain.authority_record,
            candidate=SimpleNamespace(candidate_id="candidate-other"),
            certification_decision=chain.certification,
            strategy_definition=chain.definition,
            strategy_decision_store=chain.strategy_store,
            foundation_resolver=chain.resolver,
            canonical_adapter=chain.adapter,
            symbol=SYMBOL,
            clock=lambda: now,
        )


def test_wrong_certification_is_refused(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    foreign = chain.certification.model_copy(
        update={
            "decision_id": "9" * 64,
            "decision_fingerprint": "9" * 64,
        }
    )
    with pytest.raises(ProductionStrategyDecisionError, match="PROVENANCE_INVALID"):
        produce_canonical_strategy_decision(
            _content(now=now),
            authority=chain.authority_record,
            candidate=chain.candidate,
            certification_decision=foreign,
            strategy_definition=chain.definition,
            strategy_decision_store=chain.strategy_store,
            foundation_resolver=chain.resolver,
            canonical_adapter=chain.adapter,
            symbol=SYMBOL,
            clock=lambda: now,
        )


def test_direction_mismatch_is_refused(tmp_path) -> None:
    with pytest.raises(ProductionStrategyDecisionError) as exc:
        _produce(tmp_path, overrides={"direction": "short"})
    assert "PROVENANCE_INVALID" in str(exc.value)


def test_expired_decision_is_refused(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    with pytest.raises(ProductionStrategyDecisionError) as exc:
        _produce(tmp_path, chain=chain, overrides={"expiry": now - timedelta(minutes=1)})
    assert "STRATEGY_DECISION_EXPIRED" in str(exc.value)


def test_symbol_mismatch_is_refused(tmp_path) -> None:
    with pytest.raises(ProductionStrategyDecisionError, match="SYMBOL_MISMATCH"):
        _produce(tmp_path, symbol="ETH/USDT")


def test_missing_symbol_is_refused(tmp_path) -> None:
    with pytest.raises(ProductionStrategyDecisionError, match="SYMBOL_MISSING"):
        _produce(tmp_path, symbol="")
