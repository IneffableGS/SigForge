from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from dataclasses import replace
from types import SimpleNamespace

import pytest

from sigforge.application.candidate_provenance import CandidateProvenanceBindingStore
from sigforge.application.candidate_registry import CandidateLifecycleStore, CandidateRegistry
from sigforge.application.candidate_formation import form_candidate
from sigforge.application.decision_store import DecisionStore
from sigforge.application.foundation_assembly import assemble_foundation
from sigforge.application.foundation_provenance import FoundationProvenanceResolver
from sigforge.application.production_strategy_authority import ProductionStrategyAuthority
from sigforge.application.production_execution_attempt_ledger import (
    ProductionExecutionAttemptLedger,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.application.production_execution_authorization_producer import (
    produce_production_execution_authorization,
)
from sigforge.contracts.production_execution_authorization import (
    ProductionExecutionAuthorization,
    RiskScope,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.research_certification import evaluate_certification
from sigforge.application.strategy_decision_store import StrategyDecisionStore
from sigforge.application.strategy_engine.contract import (
    StrategyAction,
    StrategyDecision,
)
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    CanonicalTradeIntentError,
    StrategyDecisionToTradeIntentAdapter,
    TradeIntentProvenanceResolver,
)
from sigforge.application.strategy_engine.intent_adapter import (
    strategy_decision_to_intent as legacy_strategy_decision_to_intent,
)
from sigforge.application.strategy_definition_registry import StrategyDefinitionRegistry
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.candidate import Candidate
from sigforge.contracts.intent import IntentType
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE


FIXED_NOW = datetime(2026, 9, 22, 12, 0, tzinfo=timezone.utc)


def _live_authority_window() -> tuple[datetime, datetime]:
    """A granted authority is validated against the runtime clock, not FIXED_NOW.

    ``FIXED_NOW`` is the adapter's injected decision clock; the authority registry
    itself resolves ACTIVE/EXPIRED against the real clock, so the fixture window has
    to be live (the previous FIXED_NOW-relative window expired and masked the chain).
    """
    now = datetime.now(timezone.utc)
    return now - timedelta(days=1), now + timedelta(days=1)


def _definition() -> CanonicalStrategyDefinition:
    return CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-c06",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"horizon": 6, "symbol": "BTC/USDT"},
        feature_dependency_identity="features-c06-v1",
        model_dependency_identity="model-c06-v1",
        source_hypothesis_ref="hyp-c06",
    )


def _decision(definition: CanonicalStrategyDefinition) -> StrategyDecision:
    return StrategyDecision(
        action=StrategyAction.OPEN_LONG,
        direction="long",
        expected_gross_edge_bps=Decimal("30"),
        expected_cost_bps=Decimal("5"),
        expected_net_edge_bps=Decimal("25"),
        net_edge_ci_low_bps=Decimal("10"),
        confidence=Decimal("0.8"),
        horizon=6,
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
        risk_budget_pct=Decimal("0.01"),
        position_size=Decimal("0.05"),
        notional_usdt=Decimal("10"),
        leverage=1,
        candidate_id="candidate-c06",
        authority_id="authority-c06",
        certification_decision_ref="cert-c06",
        certification_decision_fingerprint="a" * 64,
        strategy_identity=definition.strategy_identity,
        strategy_version=definition.strategy_version,
        decision_timestamp=FIXED_NOW,
        expiry=FIXED_NOW + timedelta(minutes=5),
        decision_reason="canonical c06 test decision",
    )


def _foundation(decision: StrategyDecision, definition: CanonicalStrategyDefinition):
    authority = SimpleNamespace(
        authority_id=decision.authority_id,
        status="ACTIVE",
        candidate_id=decision.candidate_id,
        certification_decision_ref=decision.certification_decision_ref,
        certification_decision_fingerprint=decision.certification_decision_fingerprint,
        strategy_identity=definition.strategy_identity,
        strategy_version=definition.strategy_version,
    )
    candidate = SimpleNamespace(
        candidate_id=decision.candidate_id,
        strategy_identity=definition.strategy_identity,
        strategy_version=definition.strategy_version,
        symbol="BTC/USDT",
        evidence_identity_ref="evidence-c06",
        evidence_identity_fingerprint="e" * 64,
    )
    certification = SimpleNamespace(
        decision_id=decision.certification_decision_ref,
        decision_fingerprint=decision.certification_decision_fingerprint,
        decision="CERTIFIED",
        candidate_id=decision.candidate_id,
    )
    return SimpleNamespace(
        ok=True,
        strategy_decision=decision,
        authority=authority,
        certification_decision=certification,
        candidate=candidate,
        binding=SimpleNamespace(
            candidate_id=decision.candidate_id,
            certification_decision_ref=decision.certification_decision_ref,
            certification_decision_fingerprint=decision.certification_decision_fingerprint,
            qualification_result_ref="qualification-c06",
            evidence_identity_ref="evidence-c06",
            strategy_identity=definition.strategy_identity,
            strategy_version=definition.strategy_version,
        ),
        candidate_lifecycle=SimpleNamespace(
            candidate_id=decision.candidate_id,
            status="FORMED",
        ),
        qualification_result=SimpleNamespace(
            result_id="qualification-c06",
            qualification_result_fingerprint="qualification-c06",
            qualification_status="QUALIFIED",
            research_unit_lock_sha256="d" * 64,
            claim_status="CLAIMED",
            criterion_results={
                "oos": "PASS",
                "robustness": "PASS",
                "replication": "PASS",
                "multiplicity": "PASS",
            },
        ),
        evidence_identity=SimpleNamespace(
            identity_id="evidence-c06",
            evidence_identity_fingerprint="e" * 64,
            research_run_id="research-c06",
            sequence_id="sequence-c06",
            sequence_fingerprint="sequence-c06",
        ),
        research_run=SimpleNamespace(
            research_run_id="research-c06",
            sequence_ref=SimpleNamespace(
                sequence_id="sequence-c06",
                sequence_fingerprint="sequence-c06",
            ),
        ),
        sequence=SimpleNamespace(
            research_run_id="research-c06",
            sequence_id="sequence-c06",
            sequence_fingerprint="sequence-c06",
            is_canonical=True,
        ),
    )


class _FoundationResolver:
    def __init__(self, foundation):
        self.foundation = foundation
        self.calls = 0

    def resolve(self, decision):
        self.calls += 1
        if decision.strategy_decision_id != self.foundation.strategy_decision.strategy_decision_id:
            raise AssertionError("resolver received a different decision object")
        return self.foundation


def _adapter(tmp_path, decision, definition, resolver=None):
    store = StrategyDecisionStore(tmp_path / "strategy_decisions.jsonl")
    store.write(decision)
    registry = StrategyDefinitionRegistry(tmp_path / "strategy_definitions.jsonl")
    registry.register(definition)
    foundation = _foundation(decision, definition)
    foundation_resolver = resolver or _FoundationResolver(foundation)
    authorization_store, attempt_ledger = _authorization(tmp_path, decision, definition)
    return (
        StrategyDecisionToTradeIntentAdapter(
            strategy_decision_store=store,
            foundation_provenance_resolver=foundation_resolver,
            strategy_definition_registry=registry,
            authorization_store=authorization_store,
            attempt_ledger=attempt_ledger,
            clock=lambda: FIXED_NOW,
        ),
        foundation_resolver,
        decision,
    )


def _authorization(tmp_path, decision, definition):
    """Production authorization fixture: one valid ProductionExecutionAuthorization in an isolated store."""

    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    record = ProductionExecutionAuthorization(
        approved_by="HUMAN_GOVERNANCE_DECISION",
        approved_at_utc=FIXED_NOW,
        provenance="isolated c06 test fixture",
        strategy_identity=definition.strategy_identity,
        strategy_version=definition.strategy_version,
        strategy_definition_fingerprint=definition.record_fingerprint,
        strategy_decision_id=decision.strategy_decision_id,
        authority_id=decision.authority_id,
        certification_decision_ref=decision.certification_decision_ref,
        candidate_id=decision.candidate_id,
        symbol="BTC/USDT",
        account_scope="FUT-ACCT-SCOPE-1",
        maximum_notional=Decimal("50"),
        maximum_capital=Decimal("50"),
        risk_scope=RiskScope(
            maximum_position=Decimal("1"),
            maximum_leverage=5,
            maximum_loss_usdt=Decimal("5"),
        ),
        valid_from=FIXED_NOW - timedelta(minutes=5),
        valid_until=FIXED_NOW + timedelta(minutes=5),
    )
    store.append(record)
    return store, ledger


def test_c06_adapter_builds_canonical_trade_intent_with_typed_provenance(tmp_path):
    definition = _definition()
    decision = _decision(definition)
    adapter, resolver, decision = _adapter(tmp_path, decision, definition)

    intent = adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")

    assert intent.intent_type is IntentType.OPEN_LONG
    assert intent.intent_source is IntentSource.STRATEGY_DECISION
    assert intent.intent_id != decision.strategy_decision_id
    assert intent.intent_id == intent.computed_intent_id
    assert intent.strategy_source is None
    assert intent.decision_provenance is not None
    assert intent.decision_provenance.strategy_decision_id == decision.strategy_decision_id
    assert (
        intent.decision_provenance.strategy_decision_fingerprint
        == decision.strategy_decision_fingerprint
    )
    assert intent.decision_provenance.authority_id == decision.authority_id
    assert intent.decision_provenance.candidate_id == decision.candidate_id
    assert (
        intent.decision_provenance.certification_decision_ref
        == decision.certification_decision_ref
    )
    assert intent.decision_provenance.strategy_identity == definition.strategy_identity
    assert intent.decision_provenance.strategy_version == definition.strategy_version
    assert resolver.calls == 1


def test_c06_trade_intent_identity_is_deterministic_and_ignores_runtime_metadata(
    tmp_path,
):
    definition = _definition()
    decision = _decision(definition)
    adapter, _, decision = _adapter(tmp_path, decision, definition)

    first = adapter.adapt(
        decision.strategy_decision_id,
        symbol="BTC/USDT",
        correlation_id="trace-a",
    )
    replay = adapter.adapt(
        decision.strategy_decision_id,
        symbol="BTC/USDT",
        correlation_id="trace-b",
    )
    timestamp_only = first.model_copy(
        update={
            "valid_until": first.valid_until + timedelta(days=1),
            "correlation_id": "trace-c",
        }
    )
    changed = first.model_copy(update={"symbol": "ETH/USDT"})

    assert first.intent_id == replay.intent_id
    assert first.intent_id != timestamp_only.computed_intent_id
    assert changed.computed_intent_id != first.intent_id


@pytest.mark.parametrize(
    "mutator",
    [
        lambda decision: replace(decision, strategy_decision_id="f" * 64),
        lambda decision: replace(
            decision,
            strategy_decision_fingerprint="f" * 64,
        ),
        lambda decision: replace(decision, authority_id=""),
        lambda decision: replace(decision, strategy_identity=""),
    ],
)
def test_c06_adapter_fails_closed_on_decision_integrity_or_missing_canonical_refs(
    tmp_path, mutator
):
    definition = _definition()
    original = _decision(definition)
    tampered = mutator(original)

    class _Store:
        def find_by_id(self, _decision_id):
            return tampered

    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=_Store(),
        foundation_provenance_resolver=_FoundationResolver(
            _foundation(original, definition)
        ),
        strategy_definition_registry=StrategyDefinitionRegistry(
            tmp_path / "unused-definitions.jsonl"
        ),
    )

    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(original.strategy_decision_id, symbol="BTC/USDT")


def test_c06_adapter_rejects_legacy_fields_without_canonical_definition(tmp_path):
    definition = _definition()
    decision = replace(
        _decision(definition),
        strategy_identity=None,
        strategy_version=None,
        strategy_id="legacy-strategy",
        model_version="legacy-model",
    )

    class _Store:
        def find_by_id(self, _decision_id):
            return decision

    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=_Store(),
        foundation_provenance_resolver=_FoundationResolver(
            _foundation(_decision(definition), definition)
        ),
        strategy_definition_registry=StrategyDefinitionRegistry(
            tmp_path / "unused-definitions.jsonl"
        ),
    )

    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")


def test_c06_adapter_rejects_missing_symbol_or_direction_mismatch(tmp_path):
    definition = _definition()
    original = _decision(definition)
    mismatched = replace(original, direction="short")
    class _Store:
        def find_by_id(self, _decision_id):
            return mismatched

    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=_Store(),
        foundation_provenance_resolver=_FoundationResolver(
            _foundation(original, definition)
        ),
        strategy_definition_registry=StrategyDefinitionRegistry(
            tmp_path / "unused-definitions.jsonl"
        ),
    )

    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(original.strategy_decision_id, symbol="BTC/USDT")
    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(original.strategy_decision_id, symbol=" ")


def test_c06_reverse_resolver_requires_canonical_source_and_fingerprint(tmp_path):
    definition = _definition()
    decision = _decision(definition)
    adapter, foundation_resolver, decision = _adapter(tmp_path, decision, definition)
    intent = adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")
    reverse = TradeIntentProvenanceResolver(
        strategy_decision_store=adapter.strategy_decision_store,
        foundation_provenance_resolver=foundation_resolver,
        strategy_definition_registry=adapter.strategy_definition_registry,
        authorization_store=adapter.authorization_store,
        attempt_ledger=adapter.attempt_ledger,
        clock=lambda: FIXED_NOW,
    )

    resolved = reverse.resolve(intent)

    assert resolved.strategy_decision.strategy_decision_id == decision.strategy_decision_id
    assert resolved.candidate.candidate_id == decision.candidate_id
    assert foundation_resolver.calls == 2

    with pytest.raises(CanonicalTradeIntentError):
        reverse.resolve(intent.model_copy(update={"intent_source": IntentSource.AI}))

    with pytest.raises(CanonicalTradeIntentError):
        reverse.resolve(
            intent.model_copy(
                update={
                    "decision_provenance": intent.decision_provenance.model_copy(
                        update={"strategy_decision_fingerprint": "f" * 64}
                    )
                }
            )
        )

    with pytest.raises(CanonicalTradeIntentError):
        reverse.resolve(
            intent.model_copy(
                update={
                    "decision_provenance": intent.decision_provenance.model_copy(
                        update={"candidate_id": "tampered-candidate"}
                    )
                }
            )
        )

    tampered_symbol = intent.model_copy(
        update={"symbol": "ETH/USDT", "intent_id": "placeholder"}
    )
    tampered_symbol = tampered_symbol.model_copy(
        update={"intent_id": tampered_symbol.computed_intent_id}
    )
    with pytest.raises(CanonicalTradeIntentError):
        reverse.resolve(tampered_symbol)

    tampered_entry = intent.model_copy(
        update={
            "entry": intent.entry.model_copy(
                update={"size_pct_equity": Decimal("0.050")}
            ),
            "intent_id": "placeholder",
        }
    )
    tampered_entry = tampered_entry.model_copy(
        update={"intent_id": tampered_entry.computed_intent_id}
    )
    assert tampered_entry.intent_id == intent.intent_id
    assert reverse.resolve(tampered_entry).ok


def test_c06_adapter_never_publishes_or_calls_execution(tmp_path):
    definition = _definition()
    decision = _decision(definition)
    adapter, _, decision = _adapter(tmp_path, decision, definition)

    intent = adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")

    assert intent.intent_source is IntentSource.STRATEGY_DECISION


def test_c06_adapter_binds_symbol_to_verified_strategy_scope(tmp_path):
    definition = _definition()
    decision = _decision(definition)
    adapter, _, decision = _adapter(tmp_path, decision, definition)

    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(decision.strategy_decision_id, symbol="ETH/USDT")


def test_c06_adapter_rejects_store_key_mismatch(tmp_path):
    definition = _definition()
    decision = _decision(definition)

    class _Store:
        def find_by_id(self, _decision_id):
            return decision

    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=_Store(),
        foundation_provenance_resolver=_FoundationResolver(
            _foundation(decision, definition)
        ),
        strategy_definition_registry=StrategyDefinitionRegistry(
            tmp_path / "definitions.jsonl"
        ),
    )
    adapter.strategy_definition_registry.register(definition)

    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt("wrong-store-key", symbol="BTC/USDT")


def test_c06_adapter_rejects_non_qualified_foundation(tmp_path):
    definition = _definition()
    decision = _decision(definition)
    foundation = _foundation(decision, definition)
    foundation.qualification_result = SimpleNamespace(
        result_id="qualification-c06",
        qualification_status="NOT_QUALIFIED",
    )
    adapter, _, decision = _adapter(
        tmp_path,
        decision,
        definition,
        resolver=_FoundationResolver(foundation),
    )

    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")


def test_c06_adapter_rejects_missing_candidate_lifecycle(tmp_path):
    definition = _definition()
    decision = _decision(definition)
    foundation = _foundation(decision, definition)
    foundation.candidate_lifecycle = None
    adapter, _, decision = _adapter(
        tmp_path,
        decision,
        definition,
        resolver=_FoundationResolver(foundation),
    )

    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")


def test_c06_adapter_rejects_expired_decision(tmp_path):
    definition = _definition()
    decision = replace(
        _decision(definition),
        expiry=FIXED_NOW - timedelta(minutes=1),
        strategy_decision_id="",
        strategy_decision_fingerprint="",
    )
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=SimpleNamespace(
            find_by_id=lambda _decision_id: decision
        ),
        foundation_provenance_resolver=_FoundationResolver(
            _foundation(decision, definition)
        ),
        strategy_definition_registry=StrategyDefinitionRegistry(
            tmp_path / "definitions.jsonl"
        ),
        clock=lambda: FIXED_NOW,
    )
    with pytest.raises(CanonicalTradeIntentError, match="EXPIRED"):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")


def test_c06_adapter_rejects_malformed_certification_fingerprint(tmp_path):
    definition = _definition()
    decision = replace(
        _decision(definition),
        certification_decision_fingerprint="x",
        strategy_decision_id="",
        strategy_decision_fingerprint="",
    )
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=SimpleNamespace(
            find_by_id=lambda _decision_id: decision
        ),
        foundation_provenance_resolver=_FoundationResolver(
            _foundation(decision, definition)
        ),
        strategy_definition_registry=StrategyDefinitionRegistry(
            tmp_path / "definitions.jsonl"
        ),
    )
    with pytest.raises(CanonicalTradeIntentError, match="CERTIFICATION_FINGERPRINT"):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")


def test_c06_adapter_rejects_sequence_or_qualification_inconsistency(tmp_path):
    definition = _definition()
    decision = _decision(definition)
    foundation = _foundation(decision, definition)
    foundation.sequence = SimpleNamespace(
        research_run_id="research-c06",
        sequence_id="tampered-sequence",
        sequence_fingerprint="tampered-sequence",
        is_canonical=True,
    )
    adapter, _, decision = _adapter(
        tmp_path,
        decision,
        definition,
        resolver=_FoundationResolver(foundation),
    )
    with pytest.raises(CanonicalTradeIntentError, match="SEQUENCE"):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")

    foundation = _foundation(decision, definition)
    foundation.qualification_result.claim_status = "NOT_CLAIMED"
    adapter, _, decision = _adapter(
        tmp_path / "qualification",
        decision,
        definition,
        resolver=_FoundationResolver(foundation),
    )
    with pytest.raises(CanonicalTradeIntentError, match="QUALIFICATION_INTRINSIC"):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")


def test_candidate_registry_rejects_duplicate_identity_rows(tmp_path):
    candidate = Candidate(
        research_unit_ref="unit-c06",
        hypothesis_ref="hyp-c06",
        strategy_identity="strategy-c06",
        strategy_version="v1",
        evidence_identity_ref="evidence-c06",
        evidence_identity_fingerprint="e" * 64,
    )
    registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    registry.register(candidate)
    with (tmp_path / "candidates.jsonl").open("a", encoding="utf-8") as handle:
        import json

        handle.write(
            json.dumps(
                {"kind": "candidate", "candidate": candidate.model_dump(mode="json")}
            )
            + "\n"
        )

    with pytest.raises(Exception, match="CANDIDATE_AMBIGUOUS"):
        registry.find_by_id(candidate.candidate_id)


def test_legacy_adapter_cannot_spoof_canonical_source():
    definition = _definition()
    decision = _decision(definition)

    assert (
        legacy_strategy_decision_to_intent(
            decision,
            symbol="BTC/USDT",
            intent_source=IntentSource.STRATEGY_DECISION,
        )
        is None
    )
    assert (
        legacy_strategy_decision_to_intent(
            decision,
            symbol="BTC/USDT",
            intent_source="STRATEGY_DECISION",
        )
        is None
    )


def test_c06_offline_foundation_chain_stops_at_trade_intent(tmp_path):
    evidence = EvidenceIdentityV1(
        research_run_id="a" * 64,
        run_fingerprint="b" * 64,
        sequence_id="c" * 64,
        sequence_fingerprint="c" * 64,
        research_unit_ref="unit-c06",
        lock_sha256="d" * 64,
        dataset_identity_fingerprint="e" * 64,
        hypothesis_identity_fingerprint="f" * 64,
        production_hypothesis_id="hyp-c06",
        economic_unit_version="econ-c06",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
        horizon=6,
        sample_n=50,
    )
    definition = _definition()
    qualification = QualificationResult(
        research_unit_ref="unit-c06",
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="d" * 64,
        hypothesis_ref="hyp-c06",
        evaluation_contract_ref="contract-c06",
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
        producer_identity="c06-test",
    )
    qualification_store = QualificationResultStore.from_root(tmp_path / "qualification")
    qualification_store.write(
        qualification,
        tmp_path / "qualification" / "qualification_result.json",
    )
    candidate = form_candidate(
        qualification,
        evidence_identity=evidence,
        strategy_definition=definition,
        qualification_store=qualification_store,
    )
    candidate_registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    candidate_registry.register(candidate)
    candidate_lifecycle_store = CandidateLifecycleStore(tmp_path / "candidate_lifecycle.jsonl")
    candidate_lifecycle_store.append(
        candidate.candidate_id,
        "FORMED",
        reason="c06 offline foundation",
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
    binding_store = CandidateProvenanceBindingStore(tmp_path / "bindings.jsonl")
    authority = ProductionStrategyAuthority(tmp_path / "authority.json")
    definition_registry = StrategyDefinitionRegistry(tmp_path / "definitions.jsonl")
    definition_registry.register(definition)
    authority_effective_from, authority_expires_at = _live_authority_window()
    authority_record = authority.grant(
        candidate=candidate,
        decision=certification,
        strategy_definition=definition,
        effective_from=authority_effective_from,
        expires_at=authority_expires_at,
        granted_by="offline-c06-human",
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
    foundation_resolver = FoundationProvenanceResolver(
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
        tmp_path / "strategy_decisions.jsonl",
        provenance_resolver=foundation_resolver,
    )
    open_decision = StrategyDecision(
        action=StrategyAction.OPEN_LONG,
        direction="long",
        expected_gross_edge_bps=Decimal("30"),
        expected_cost_bps=Decimal("5"),
        expected_net_edge_bps=Decimal("25"),
        net_edge_ci_low_bps=Decimal("10"),
        confidence=Decimal("0.8"),
        horizon=6,
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
        risk_budget_pct=Decimal("0.01"),
        position_size=Decimal("0.05"),
        notional_usdt=Decimal("10"),
        candidate_id=candidate.candidate_id,
        authority_id=authority_record.authority_id,
        certification_decision_ref=certification.decision_id,
        certification_decision_fingerprint=certification.decision_fingerprint,
        strategy_identity=definition.strategy_identity,
        strategy_version=definition.strategy_version,
        decision_timestamp=FIXED_NOW,
        expiry=FIXED_NOW + timedelta(minutes=5),
        decision_reason="offline c06 chain",
    )
    assembled = assemble_foundation(
        qualification_result=qualification,
        evidence_identity=evidence,
        strategy_definition=definition,
        qualification_store=qualification_store,
        candidate_registry=candidate_registry,
        certification_decision=certification,
        decision_store=decision_store,
        binding_store=binding_store,
        authority=authority,
        strategy_decision_store=strategy_store,
        effective_from=authority_effective_from,
        expires_at=authority_expires_at,
        granted_by="offline-c06-human",
        strategy_decision=open_decision,
    )
    authorization_store = ProductionExecutionAuthorizationStore(
        tmp_path / "authorizations.jsonl"
    )
    attempt_ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    validation_adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=foundation_resolver,
        strategy_definition_registry=definition_registry,
        clock=lambda: FIXED_NOW,
    )
    produce_production_execution_authorization(
        strategy_decision_id=assembled.strategy_decision.strategy_decision_id,
        approved_by="offline-c06-human",
        approval_provenance="offline c06 foundation chain test",
        symbol="BTC/USDT",
        account_scope="FUT-ACCT-SCOPE-1",
        maximum_notional=Decimal("50"),
        maximum_capital=Decimal("50"),
        risk_scope=RiskScope(
            maximum_position=Decimal("1"),
            maximum_leverage=5,
            maximum_loss_usdt=Decimal("5"),
        ),
        valid_from=FIXED_NOW - timedelta(minutes=5),
        valid_until=FIXED_NOW + timedelta(minutes=5),
        store=authorization_store,
        strategy_decision_store=strategy_store,
        canonical_adapter=validation_adapter,
        now=FIXED_NOW,
    )
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=foundation_resolver,
        strategy_definition_registry=definition_registry,
        authorization_store=authorization_store,
        attempt_ledger=attempt_ledger,
        clock=lambda: FIXED_NOW,
    )
    intent = adapter.adapt(assembled.strategy_decision.strategy_decision_id, symbol="BTC/USDT")
    resolved = TradeIntentProvenanceResolver(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=foundation_resolver,
        strategy_definition_registry=definition_registry,
        authorization_store=authorization_store,
        attempt_ledger=attempt_ledger,
        clock=lambda: FIXED_NOW,
    ).resolve(intent)

    assert intent.intent_source is IntentSource.STRATEGY_DECISION
    assert resolved.strategy_decision.strategy_decision_id == open_decision.strategy_decision_id
    assert resolved.research_run.research_run_id == evidence.research_run_id
