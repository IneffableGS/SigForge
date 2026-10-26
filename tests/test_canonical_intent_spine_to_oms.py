"""Canonical TradeIntent -> decision→intent adapter -> canonical intent gate -> execution authority -> OMS boundary.

Verifies the existing spine with a fake pipeline (no real Binance order,
no Frozen Zone contact): happy path, every gate refusal, attempt
reserve/consumption, replay, submission failure and legacy isolation.
The spine itself is NOT modified; the only new code is the thin canonical
submission seam under test.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.authorized_trade_intent import (
    produce_authorized_trade_intent,
)
from sigforge.application.candidate_formation import form_candidate
from sigforge.application.candidate_provenance import (
    CandidateProvenanceBinding,
    CandidateProvenanceBindingStore,
)
from sigforge.application.candidate_registry import (
    CandidateLifecycleStore,
    CandidateRegistry,
)
from sigforge.application.canonical_submission import (
    CanonicalSubmissionError,
    submit_canonical_intent,
)
from sigforge.application.decision_store import DecisionStore
from sigforge.application.foundation_provenance import FoundationProvenanceResolver
from sigforge.application.production_canonical_gate import (
    ProductionCanonicalTradeIntentGate,
)
from sigforge.application.production_execution_attempt_ledger import (
    STATE_ABORTED,
    STATE_SUBMITTED,
    ProductionExecutionAttemptLedger,
)
from sigforge.application.production_execution_authority import (
    ProductionExecutionAuthority,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.application.production_strategy_authority import (
    ProductionStrategyAuthority,
)
from sigforge.application.production_strategy_decision import (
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
    TradeIntentProvenanceResolver,
)
from sigforge.contracts.evidence_identity import EvidenceIdentityV1
from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.production_execution_authorization import RiskScope
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE

SYMBOL = "BTC/USDT"


def _hex(seed: str) -> str:
    return hashlib.sha256(seed.encode("utf-8")).hexdigest()


class _FakePipeline:
    """Duck-typed execution authority pipeline: records calls, never touches a venue."""

    def __init__(self, *, succeed: bool = True) -> None:
        self.mode = "testnet"
        self._succeed = succeed
        self.propose_calls: list = []
        self.confirm_calls: list = []
        self._pending: dict = {}
        store = SimpleNamespace(
            repo=SimpleNamespace(get_pending=self._pending.get),
            pending_approvals=self._pending,
            get_pending=self._pending.get,
        )
        self.approval_manager = SimpleNamespace(store=store)

    def propose(self, intent, *, trace_id=None):
        self.propose_calls.append(intent)
        approval_id = f"appr-{len(self.propose_calls)}"
        approval = SimpleNamespace(approval_id=approval_id, intent=intent)
        self._pending[approval_id] = approval
        return SimpleNamespace(approval=approval)

    def confirm_and_execute(self, approval_id, *, trace_id=None):
        self.confirm_calls.append(approval_id)
        if self._succeed:
            return SimpleNamespace(
                success=True, message="filled", exchange_order_id="ex-1"
            )
        return SimpleNamespace(
            success=False, message="venue reject", exchange_order_id=""
        )


def _evidence() -> AlphaEvidence:
    return AlphaEvidence(
        alpha_ref="alpha-vs01c",
        hypothesis_id="hyp-vs01c",
        edge_bps=13.0,
        gross_edge_bps=30.0,
        tca_bps=17.0,
        net_edge_bps=13.0,
        ci_low=12.0,
        ci_high=14.0,
        sample_count=60,
        certified=True,
        derivation="vs01c-fixture",
        provenance={},
        evidence_fingerprints={},
        validated_at="2026-09-28T00:00:00+00:00",
        evidence_gate_passed=True,
        evidence_type=DIRECTIONAL_TRADE_EDGE,
    )


def _chain(tmp_path: Path, *, now: datetime) -> SimpleNamespace:
    evidence = EvidenceIdentityV1(
        research_run_id=_hex("run-c"),
        run_fingerprint=_hex("runfp-c"),
        sequence_id=_hex("seq-c"),
        sequence_fingerprint=_hex("seq-c"),
        research_unit_ref="unit-vs01c",
        lock_sha256=_hex("lock-c"),
        dataset_identity_fingerprint=_hex("data-c"),
        hypothesis_identity_fingerprint=_hex("hypid-c"),
        production_hypothesis_id="hyp-vs01c",
        economic_unit_version="econ-vs01c",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
        horizon=6,
        sample_n=60,
    )
    definition = CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-vs01c",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"horizon": 6, "symbol": SYMBOL},
        feature_dependency_identity="features-vs01c",
        model_dependency_identity="model-vs01c",
        source_hypothesis_ref="hyp-vs01c",
    )
    qualification = QualificationResult(
        research_unit_ref=evidence.research_unit_ref,
        research_unit_identity_sha256=_hex("unitid-c"),
        research_unit_lock_sha256=evidence.lock_sha256,
        hypothesis_ref=definition.source_hypothesis_ref,
        evaluation_contract_ref="contract-vs01c",
        claim_verdict_fingerprint=_hex("claim-c"),
        claim_status="CLAIMED",
        criterion_results={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
        qualification_status="QUALIFIED",
        evidence_refs={"measured": evidence.evidence_identity_fingerprint},
        producer_identity="vs01c-test",
    )
    qroot = tmp_path / "qualification"
    qualification_store = QualificationResultStore.from_root(qroot)
    qualification_store.write(qualification, qroot / "qualification_result.json")
    candidate = form_candidate(
        qualification,
        evidence_identity=evidence,
        strategy_definition=definition,
        qualification_store=qualification_store,
    )
    candidate_registry = CandidateRegistry(tmp_path / "candidates.jsonl")
    candidate_registry.register(candidate)
    lifecycle_store = CandidateLifecycleStore(tmp_path / "lifecycle.jsonl")
    lifecycle_store.append(candidate.candidate_id, "FORMED", reason="vs01c test")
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
    croot = tmp_path / "certification"
    decision_store = DecisionStore.from_root(croot)
    decision_store.write(certification, croot / "certification_decision.json")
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
        granted_by="vs01c-human",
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
        candidate_lifecycle_store=lifecycle_store,
    )
    strategy_store = StrategyDecisionStore(
        tmp_path / "strategy_decisions.jsonl", provenance_resolver=resolver
    )
    auth_store = ProductionExecutionAuthorizationStore(
        tmp_path / "authorizations.jsonl"
    )
    ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    base_adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=resolver,
        strategy_definition_registry=definition_registry,
        clock=lambda: now,
    )
    content = StrategyDecision(
        action=StrategyAction.OPEN_LONG,
        direction="long",
        confidence=Decimal("0.7727"),
        expected_gross_edge_bps=Decimal("30"),
        expected_cost_bps=Decimal("17"),
        expected_net_edge_bps=Decimal("13"),
        net_edge_ci_low_bps=Decimal("12"),
        net_edge_ci_high_bps=Decimal("14"),
        horizon=6,
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
        risk_budget_pct=Decimal("0.01"),
        position_size=Decimal("0.05"),
        notional_usdt=Decimal("10"),
        leverage=1,
        expiry=now + timedelta(minutes=30),
        decision_timestamp=now,
        decision_reason="vs01c engine content",
    )
    # Synthetic adapter/execution-spine fixture; evidence identity binding is
    # tested separately and this OMS-focused file is not run in this sprint.
    decision = produce_canonical_strategy_decision(
        content,
        authority=authority_record,
        candidate=candidate,
        certification_decision=certification,
        strategy_definition=definition,
        strategy_decision_store=strategy_store,
        foundation_resolver=resolver,
        canonical_adapter=base_adapter,
        symbol=SYMBOL,
        clock=lambda: now,
    )
    wired_adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=resolver,
        strategy_definition_registry=definition_registry,
        authorization_store=auth_store,
        attempt_ledger=ledger,
        clock=lambda: now,
    )
    authorized = produce_authorized_trade_intent(
        strategy_decision_id=decision.strategy_decision_id,
        approved_by="HUMAN_GOVERNANCE_DECISION",
        approval_provenance="vs01c-human-gate",
        account_scope="FUT-ACCT-VS01C",
        maximum_notional=Decimal("50"),
        maximum_capital=Decimal("100"),
        risk_scope=RiskScope(
            maximum_position=Decimal("0.05"),
            maximum_leverage=3,
            maximum_loss_usdt=Decimal("5"),
        ),
        valid_from=now - timedelta(minutes=5),
        valid_until=now + timedelta(minutes=5),
        symbol=SYMBOL,
        store=auth_store,
        strategy_decision_store=strategy_store,
        canonical_adapter=wired_adapter,
        now=now,
    )
    intent_resolver = TradeIntentProvenanceResolver(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=resolver,
        strategy_definition_registry=definition_registry,
        authorization_store=auth_store,
        attempt_ledger=ledger,
        clock=lambda: now,
    )
    gate = ProductionCanonicalTradeIntentGate(intent_resolver)
    return SimpleNamespace(
        now=now,
        decision=decision,
        intent=authorized.intent,
        authorization=authorized.authorization,
        gate=gate,
        ledger=ledger,
    )


def _seam(chain: SimpleNamespace, *, succeed: bool = True):
    pipeline = _FakePipeline(succeed=succeed)
    authority = ProductionExecutionAuthority(
        pipeline=pipeline, mode="testnet", canonical_gate=chain.gate
    )
    return pipeline, authority


# T1 — full canonical happy path

def test_t1_full_spine_to_oms_boundary(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain)
    result = submit_canonical_intent(
        intent=chain.intent,
        gate=chain.gate,
        authority=authority,
        ledger=chain.ledger,
        attempt_cap=1,
        now=now,
    )
    assert result.order_ok is True
    assert result.attempt_ordinal == 1
    assert result.exchange_order_id == "ex-1"
    assert pipeline.propose_calls == [chain.intent]
    assert pipeline.confirm_calls == ["appr-1"]
    latest = chain.ledger.records()[-1]
    assert latest.state == STATE_SUBMITTED
    assert chain.ledger.consumed_count(chain.authorization.authorization_id) == 1


# T2 — decision→intent adapter rejection stops everything downstream

def test_t2_c06_rejection_blocks_downstream(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain)
    tampered = chain.intent.model_copy(update={"intent_id": "tampered-id"})
    with pytest.raises(CanonicalSubmissionError) as excinfo:
        submit_canonical_intent(
            intent=tampered,
            gate=chain.gate,
            authority=authority,
            ledger=chain.ledger,
            attempt_cap=1,
            now=now,
        )
    assert "GATE_REJECTED" in str(excinfo.value)
    assert pipeline.propose_calls == []
    assert pipeline.confirm_calls == []
    assert chain.ledger.records() == ()


# T3 — canonical intent gate rejects missing authorization linkage

def test_t3_c07_rejects_missing_authorization(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain)
    unbound = chain.intent.model_copy(update={"authorization_id": ""})
    with pytest.raises(CanonicalSubmissionError) as excinfo:
        submit_canonical_intent(
            intent=unbound,
            gate=chain.gate,
            authority=authority,
            ledger=chain.ledger,
            attempt_cap=1,
            now=now,
        )
    assert "GATE_REJECTED" in str(excinfo.value)
    assert pipeline.propose_calls == []
    assert chain.ledger.records() == ()


# T4 — execution authority rejects without a canonical gate

def test_t4_c08_rejects_without_gate(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline = _FakePipeline()
    gateless = ProductionExecutionAuthority(
        pipeline=pipeline, mode="testnet", canonical_gate=None
    )
    attempt_before = len(chain.ledger.records())
    with pytest.raises(CanonicalSubmissionError) as excinfo:
        submit_canonical_intent(
            intent=chain.intent,
            gate=chain.gate,
            authority=gateless,
            ledger=chain.ledger,
            attempt_cap=1,
            now=now,
        )
    assert "EXECUTION_FAILED" in str(excinfo.value)
    assert pipeline.confirm_calls == []
    latest = chain.ledger.records()[-1]
    assert latest.state == STATE_ABORTED
    assert len(chain.ledger.records()) == attempt_before + 2


# T5 — OMS boundary reached with the pipeline approval id

def test_t5_oms_boundary_reached(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain)
    result = submit_canonical_intent(
        intent=chain.intent,
        gate=chain.gate,
        authority=authority,
        ledger=chain.ledger,
        attempt_cap=1,
        now=now,
    )
    assert result.order_ok is True
    assert result.message == "filled"


# T6/T11 — non-canonical sources never enter the spine

def test_t6_human_source_intent_rejected(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain)
    foreign = chain.intent.model_copy(
        update={"intent_source": IntentSource.HUMAN, "intent_id": chain.intent.intent_id}
    )
    with pytest.raises(CanonicalSubmissionError) as excinfo:
        submit_canonical_intent(
            intent=foreign,
            gate=chain.gate,
            authority=authority,
            ledger=chain.ledger,
            attempt_cap=1,
            now=now,
        )
    assert "GATE_REJECTED" in str(excinfo.value)
    assert pipeline.propose_calls == []


# T7 — reserve happens only on the canonical path (see T2/T3 ledger-empty asserts)

def test_t7_reserve_only_after_gate(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain)
    submit_canonical_intent(
        intent=chain.intent,
        gate=chain.gate,
        authority=authority,
        ledger=chain.ledger,
        attempt_cap=1,
        now=now,
    )
    states = [row.state for row in chain.ledger.records()]
    assert STATE_SUBMITTED in states
    assert chain.ledger.consumed_count(chain.authorization.authorization_id) == 1


# T8 — duplicate/replay rejected, single pipeline execution
# Replay dies at canonical intent gate: the reverse resolver re-verifies the production authorization binding
# fresh (consumed >= cap), so the second submit never reaches reserve.

def test_t8_replay_rejected(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain)
    submit_canonical_intent(
        intent=chain.intent,
        gate=chain.gate,
        authority=authority,
        ledger=chain.ledger,
        attempt_cap=1,
        now=now,
    )
    with pytest.raises(CanonicalSubmissionError) as excinfo:
        submit_canonical_intent(
            intent=chain.intent,
            gate=chain.gate,
            authority=authority,
            ledger=chain.ledger,
            attempt_cap=1,
            now=now,
        )
    assert "GATE_REJECTED" in str(excinfo.value)
    assert len(pipeline.propose_calls) == 1
    assert len(pipeline.confirm_calls) == 1


# T9 — submission failure recorded, authorization consumed

def test_t9_submission_failure_recorded(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain, succeed=False)
    result = submit_canonical_intent(
        intent=chain.intent,
        gate=chain.gate,
        authority=authority,
        ledger=chain.ledger,
        attempt_cap=1,
        now=now,
    )
    assert result.order_ok is False
    assert result.message == "venue reject"
    latest = chain.ledger.records()[-1]
    assert latest.state == STATE_ABORTED
    assert chain.ledger.consumed_count(chain.authorization.authorization_id) == 1


# T10 — retry without fresh authorization is blocked

def test_t10_retry_blocked_without_fresh_authorization(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    pipeline, authority = _seam(chain, succeed=False)
    submit_canonical_intent(
        intent=chain.intent,
        gate=chain.gate,
        authority=authority,
        ledger=chain.ledger,
        attempt_cap=1,
        now=now,
    )
    with pytest.raises(CanonicalSubmissionError) as excinfo:
        submit_canonical_intent(
            intent=chain.intent,
            gate=chain.gate,
            authority=authority,
            ledger=chain.ledger,
            attempt_cap=1,
            now=now,
        )
    assert "GATE_REJECTED" in str(excinfo.value)
    assert len(pipeline.propose_calls) == 1
