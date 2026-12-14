"""Persisted StrategyDecision -> production authorization -> canonical TradeIntent.

Proves the canonical authorization path and every refusal: expiry, wrong
decision/strategy/authority binding, replay, invalid authorization/decision
and no silent fallback. Decision/intent/execution admission chain/OMS are untouched; the adapter is only
consumed, never modified. No commit, no push, no Frozen Zone contact.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.authorized_trade_intent import (
    AuthorizedTradeIntentError,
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
from sigforge.application.decision_store import DecisionStore
from sigforge.application.foundation_provenance import FoundationProvenanceResolver
from sigforge.application.production_execution_attempt_ledger import (
    ProductionExecutionAttemptLedger,
    STATE_SUBMITTED,
)
from sigforge.application.production_execution_authorization_producer import (
    revoke_production_execution_authorization,
)
from sigforge.application.production_execution_authorization_store import (
    ProductionExecutionAuthorizationStore,
)
from sigforge.application.production_execution_authorization_verifier import (
    AuthorizationExpectation,
    verify_production_execution_authorization,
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
from sigforge.application.strategy_engine.intent_adapter import (
    strategy_decision_to_intent as legacy_strategy_decision_to_intent,
)
from sigforge.application.strategy_engine.strategy_decision_to_intent import (
    CanonicalTradeIntentError,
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


def _evidence(*, net: float = 13.0, gross: float = 30.0) -> AlphaEvidence:
    return AlphaEvidence(
        alpha_ref="alpha-vs01b",
        hypothesis_id="hyp-vs01b",
        edge_bps=net,
        gross_edge_bps=gross,
        tca_bps=17.0,
        net_edge_bps=net,
        ci_low=12.0,
        ci_high=14.0,
        sample_count=60,
        certified=True,
        derivation="vs01b-fixture",
        provenance={},
        evidence_fingerprints={},
        validated_at="2026-09-28T00:00:00+00:00",
        evidence_gate_passed=True,
        evidence_type=DIRECTIONAL_TRADE_EDGE,
    )


def _definition(*, tag: str = "", symbol: str = SYMBOL) -> CanonicalStrategyDefinition:
    return CanonicalStrategyDefinition(
        strategy_lineage_id=f"lineage-vs01b{tag}",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"horizon": 6, "symbol": symbol},
        feature_dependency_identity=f"features-vs01b{tag}",
        model_dependency_identity=f"model-vs01b{tag}",
        source_hypothesis_ref=f"hyp-vs01b{tag}",
    )


def _engine_content(*, now: datetime, expiry_minutes: int = 30) -> StrategyDecision:
    """Synthetic Engine content matching the isolated VS-01B evidence."""
    return StrategyDecision(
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
        expiry=now + timedelta(minutes=expiry_minutes),
        decision_timestamp=now,
        decision_reason="vs01b engine content",
    )


def _risk_scope() -> RiskScope:
    return RiskScope(
        maximum_position=Decimal("0.05"),
        maximum_leverage=3,
        maximum_loss_usdt=Decimal("5"),
    )


def _chain(tmp_path: Path, *, now: datetime, tag: str = "", symbol: str = SYMBOL,
           content: StrategyDecision | None = None) -> SimpleNamespace:
    evidence = EvidenceIdentityV1(
        research_run_id=_hex(f"run{tag}"),
        run_fingerprint=_hex(f"runfp{tag}"),
        sequence_id=_hex(f"seq{tag}"),
        sequence_fingerprint=_hex(f"seq{tag}"),
        research_unit_ref=f"unit-vs01b{tag}",
        lock_sha256=_hex(f"lock{tag}"),
        dataset_identity_fingerprint=_hex(f"data{tag}"),
        hypothesis_identity_fingerprint=_hex(f"hypid{tag}"),
        production_hypothesis_id=f"hyp-vs01b{tag}",
        economic_unit_version=f"econ-vs01b{tag}",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
        horizon=6,
        sample_n=60,
    )
    definition = _definition(tag=tag, symbol=symbol)
    qualification = QualificationResult(
        research_unit_ref=evidence.research_unit_ref,
        research_unit_identity_sha256=_hex(f"unitid{tag}"),
        research_unit_lock_sha256=evidence.lock_sha256,
        hypothesis_ref=definition.source_hypothesis_ref,
        evaluation_contract_ref=f"contract-vs01b{tag}",
        claim_verdict_fingerprint=_hex(f"claim{tag}"),
        claim_status="CLAIMED",
        criterion_results={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
        qualification_status="QUALIFIED",
        evidence_refs={"measured": evidence.evidence_identity_fingerprint},
        producer_identity="vs01b-test",
    )
    qroot = tmp_path / f"qualification{tag}"
    qualification_store = QualificationResultStore.from_root(qroot)
    qualification_store.write(qualification, qroot / "qualification_result.json")
    candidate = form_candidate(
        qualification,
        evidence_identity=evidence,
        strategy_definition=definition,
        qualification_store=qualification_store,
    )
    candidate_registry = CandidateRegistry(tmp_path / f"candidates{tag}.jsonl")
    candidate_registry.register(candidate)
    lifecycle_store = CandidateLifecycleStore(tmp_path / f"lifecycle{tag}.jsonl")
    lifecycle_store.append(candidate.candidate_id, "FORMED", reason="vs01b test")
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
    croot = tmp_path / f"certification{tag}"
    decision_store = DecisionStore.from_root(croot)
    decision_store.write(certification, croot / "certification_decision.json")
    binding_store = CandidateProvenanceBindingStore(tmp_path / f"bindings{tag}.jsonl")
    binding_store.write(
        CandidateProvenanceBinding.build(
            candidate=candidate,
            qualification_result=qualification,
            evidence_identity=evidence,
            certification_decision=certification,
            strategy_definition=definition,
        )
    )
    authority = ProductionStrategyAuthority(tmp_path / f"authority{tag}.json")
    definition_registry = StrategyDefinitionRegistry(tmp_path / f"definitions{tag}.jsonl")
    definition_registry.register(definition)
    authority_record = authority.grant(
        candidate=candidate,
        decision=certification,
        strategy_definition=definition,
        effective_from=now - timedelta(days=1),
        expires_at=now + timedelta(days=1),
        granted_by="vs01b-human",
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
        clock=lambda: now,
    )
    strategy_store = StrategyDecisionStore(
        tmp_path / f"strategy_decisions{tag}.jsonl", provenance_resolver=resolver
    )
    auth_store = ProductionExecutionAuthorizationStore(
        tmp_path / f"authorizations{tag}.jsonl"
    )
    ledger = ProductionExecutionAttemptLedger(tmp_path / f"attempts{tag}.jsonl")
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=resolver,
        strategy_definition_registry=definition_registry,
        authorization_store=auth_store,
        attempt_ledger=ledger,
        clock=lambda: now,
    )
    # Adapter-only isolated fixture; not a Research-evidence or production
    # StrategyEngine orchestration proof.
    decision = produce_canonical_strategy_decision(
        content or _engine_content(now=now),
        authority=authority_record,
        candidate=candidate,
        certification_decision=certification,
        strategy_definition=definition,
        strategy_decision_store=strategy_store,
        foundation_resolver=resolver,
        canonical_adapter=StrategyDecisionToTradeIntentAdapter(
            strategy_decision_store=strategy_store,
            foundation_provenance_resolver=resolver,
            strategy_definition_registry=definition_registry,
            clock=lambda: now,
        ),
        symbol=symbol,
        clock=lambda: now,
    )
    return SimpleNamespace(
        now=now,
        definition=definition,
        definition_registry=definition_registry,
        candidate=candidate,
        certification=certification,
        authority_record=authority_record,
        resolver=resolver,
        strategy_store=strategy_store,
        auth_store=auth_store,
        ledger=ledger,
        adapter=adapter,
        decision=decision,
    )


def _authorize(chain: SimpleNamespace, **overrides):
    values = dict(
        strategy_decision_id=chain.decision.strategy_decision_id,
        approved_by="HUMAN_GOVERNANCE_DECISION",
        approval_provenance="vs01b-human-gate",
        account_scope="FUT-ACCT-VS01B",
        maximum_notional=Decimal("50"),
        maximum_capital=Decimal("100"),
        risk_scope=_risk_scope(),
        valid_from=chain.now - timedelta(minutes=5),
        valid_until=chain.now + timedelta(minutes=5),
        symbol=SYMBOL,
        store=chain.auth_store,
        strategy_decision_store=chain.strategy_store,
        canonical_adapter=chain.adapter,
        now=chain.now,
    )
    values.update(overrides)
    return produce_authorized_trade_intent(**values)


def _auth_rows(chain: SimpleNamespace) -> int:
    path = chain.auth_store.path
    if not Path(path).is_file():
        return 0
    return len(
        [line for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    )


# T1 — valid path

def test_t1_valid_decision_d7_intent(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    result = _authorize(chain)
    intent, auth = result.intent, result.authorization
    assert auth.strategy_decision_id == chain.decision.strategy_decision_id
    assert intent.authorization_id == auth.authorization_id
    assert intent.symbol == auth.symbol == SYMBOL
    assert intent.decision_provenance.strategy_decision_id == chain.decision.strategy_decision_id
    assert intent.decision_provenance.authority_id == chain.authority_record.authority_id
    assert intent.decision_provenance.strategy_identity == chain.definition.strategy_identity
    assert intent.decision_provenance.strategy_version == chain.definition.strategy_version
    assert intent.intent_source is IntentSource.STRATEGY_DECISION
    assert intent.decision_provenance.is_canonical_strategy_decision is True
    # §12: canonical path is independent of the legacy strategy_source carrier.
    assert intent.strategy_source is None
    # Consumer-side decision→intent adapter compatibility: reverse resolution accepts the intent.
    resolver = TradeIntentProvenanceResolver(
        strategy_decision_store=chain.strategy_store,
        foundation_provenance_resolver=chain.resolver,
        strategy_definition_registry=chain.adapter.strategy_definition_registry
        if hasattr(chain, "definition_registry")
        else None,
        authorization_store=chain.auth_store,
        attempt_ledger=chain.ledger,
        clock=lambda: now,
    )
    resolver.resolve(intent)


# T2 — expired authorization rejected

def test_t2_expired_authorization_rejected(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    result = _authorize(chain)
    late_adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=chain.strategy_store,
        foundation_provenance_resolver=chain.resolver,
        strategy_definition_registry=chain.adapter.strategy_definition_registry,
        authorization_store=chain.auth_store,
        attempt_ledger=chain.ledger,
        clock=lambda: now + timedelta(minutes=10),
    )
    with pytest.raises(CanonicalTradeIntentError) as excinfo:
        late_adapter.adapt(chain.decision.strategy_decision_id, symbol=SYMBOL)
    assert "EXPIRED" in str(excinfo.value)
    assert result.intent.intent_id != ""


# T3 — wrong decision binding rejected

def test_t3_wrong_decision_binding_rejected(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    _authorize(chain)
    with pytest.raises(CanonicalTradeIntentError) as excinfo:
        chain.adapter.adapt("0" * 64, symbol=SYMBOL)
    assert "NOT_FOUND" in str(excinfo.value)


# T4 — wrong strategy binding rejected

def test_t4_wrong_strategy_binding_rejected(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain_a = _chain(tmp_path, now=now, tag="")
    chain_b = _chain(tmp_path, now=now, tag="-b")
    _authorize(chain_a)
    cross_adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=chain_b.strategy_store,
        foundation_provenance_resolver=chain_b.resolver,
        strategy_definition_registry=chain_b.adapter.strategy_definition_registry,
        authorization_store=chain_a.auth_store,
        attempt_ledger=chain_a.ledger,
        clock=lambda: now,
    )
    with pytest.raises(CanonicalTradeIntentError):
        cross_adapter.adapt(chain_b.decision.strategy_decision_id, symbol=SYMBOL)


# T5 — wrong authority rejected at the verifier

def test_t5_wrong_authority_rejected(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    result = _authorize(chain)
    verdict = verify_production_execution_authorization(
        result.authorization,
        expected=AuthorizationExpectation(authority_id="authority-other"),
        now=now,
    )
    assert verdict.ok is False
    assert any("authority_id" in reason for reason in verdict.reasons)


# T6 — replay rejected after consumption

def test_t6_replay_rejected_after_consumption(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    result = _authorize(chain)
    auth_id = result.authorization.authorization_id
    attempt = chain.ledger.reserve(
        authorization_id=auth_id,
        strategy_decision_id=chain.decision.strategy_decision_id,
        attempt_cap=1,
        trade_intent_id=result.intent.intent_id,
        now=now,
    )
    # The submission seam consumes the attempt; replay must then fail.
    chain.ledger.mark(attempt.attempt_id, STATE_SUBMITTED, now=now)
    with pytest.raises(CanonicalTradeIntentError) as excinfo:
        chain.adapter.adapt(chain.decision.strategy_decision_id, symbol=SYMBOL)
    assert "EXHAUSTED" in str(excinfo.value)


# T7 — invalid authorization rejected

def test_t7_revoked_authorization_rejected(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    result = _authorize(chain)
    revoke_production_execution_authorization(
        authorization_id=result.authorization.authorization_id,
        revoked_by="HUMAN_GOVERNANCE_DECISION",
        reason="vs01b test revocation",
        store=chain.auth_store,
        now=now,
    )
    with pytest.raises(CanonicalTradeIntentError) as excinfo:
        chain.adapter.adapt(chain.decision.strategy_decision_id, symbol=SYMBOL)
    assert "REVOKED" in str(excinfo.value)


def test_t7_missing_approval_fails_closed(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    with pytest.raises(AuthorizedTradeIntentError):
        _authorize(chain, approved_by="")
    assert _auth_rows(chain) == 0


# T8 — invalid decision rejected

def test_t8_unknown_decision_rejected(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    with pytest.raises(AuthorizedTradeIntentError):
        _authorize(chain, strategy_decision_id="0" * 64)
    assert _auth_rows(chain) == 0


# T9 — no silent fallback

def test_t9_missing_d7_store_fails_closed(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    naked = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=chain.strategy_store,
        foundation_provenance_resolver=chain.resolver,
        strategy_definition_registry=chain.adapter.strategy_definition_registry,
        clock=lambda: now,
    )
    with pytest.raises(CanonicalTradeIntentError) as excinfo:
        naked.adapt(chain.decision.strategy_decision_id, symbol=SYMBOL)
    assert "STORE_MISSING" in str(excinfo.value)


def test_t9_no_fallback_syntax_in_path() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge" / "application"
    for name in (
        "authorized_trade_intent.py",
        "strategy_engine/strategy_decision_to_intent.py",
    ):
        text = (root / name).read_text(encoding="utf-8")
        assert "or Decimal" not in text
        assert "or 0.5" not in text


# T10 — canonical producer uniqueness

def test_t10_legacy_adapter_is_not_canonical(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    assert (
        legacy_strategy_decision_to_intent(
            chain.decision,
            symbol=SYMBOL,
            intent_source=IntentSource.STRATEGY_DECISION,
        )
        is None
    )


def test_t10_canonical_intent_carries_linkage(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    result = _authorize(chain)
    provenance = result.intent.decision_provenance
    assert provenance.strategy_decision_fingerprint == (
        chain.decision.strategy_decision_fingerprint
    )
    assert provenance.certification_decision_ref == (
        chain.decision.certification_decision_ref
    )
    assert provenance.candidate_id == chain.decision.candidate_id




