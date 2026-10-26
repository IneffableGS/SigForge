"""Canonical StrategyDecision producer (confidence + expected economics).

Proves behavior, not schema: a real canonical Research evidence envelope
produces a bounded deterministic confidence and Research-owned expected
economics, and the canonical producer persists only fully validated
decisions. Nothing here touches decision/intent/execution admission chain, production authorization, certification criteria,
REAL_TRADING_ELIGIBLE or any Frozen Zone path.
"""

from __future__ import annotations

import ast
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.application.canonical_confidence import (
    CANONICAL_CONFIDENCE_VERSION,
    ConfidenceSource,
    CanonicalConfidenceError,
    confidence_provenance,
    produce_canonical_confidence,
)
from sigforge.application.canonical_expected_economics import (
    EXPECTED_COST_SOURCE_CLASS,
    EXPECTED_ECONOMICS_OWNER,
    EXPECTED_ECONOMICS_VERSION,
    CanonicalEconomicsError,
    produce_expected_economics,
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
from sigforge.application.production_strategy_authority import (
    ProductionStrategyAuthority,
)
from sigforge.application.production_strategy_decision import (
    ProductionStrategyDecisionError,
    produce_canonical_strategy_decision,
    produce_canonical_strategy_decision_from_evidence,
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
from sigforge.contracts.qualification_result import QualificationResult
from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE

SYMBOL = "BTC/USDT"


def _evidence() -> AlphaEvidence:
    return AlphaEvidence(
        alpha_ref="alpha-vs01",
        hypothesis_id="hyp-vs01",
        edge_bps=13.0,
        gross_edge_bps=30.0,
        tca_bps=17.0,
        net_edge_bps=13.0,
        ci_low=12.0,
        ci_high=14.0,
        sample_count=60,
        certified=True,
        derivation="vs01-fixture",
        provenance={},
        evidence_fingerprints={},
        validated_at="2026-09-28T00:00:00+00:00",
        evidence_gate_passed=True,
        evidence_type=DIRECTIONAL_TRADE_EDGE,
    )


def _definition() -> CanonicalStrategyDefinition:
    return CanonicalStrategyDefinition(
        strategy_lineage_id="lineage-vs01",
        strategy_version="v1",
        decision_definition={"action": "directional_edge"},
        parameters={"horizon": 6, "symbol": SYMBOL},
        feature_dependency_identity="features-vs01",
        model_dependency_identity="model-vs01",
        source_hypothesis_ref="hyp-vs01",
    )


def _engine_content(*, now: datetime) -> StrategyDecision:
    """Synthetic Engine content matching this test's canonical evidence."""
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
        expiry=now + timedelta(minutes=5),
        decision_timestamp=now,
        decision_reason="vs01 engine content",
    )


def _chain(tmp_path: Path, *, now: datetime) -> SimpleNamespace:
    evidence = EvidenceIdentityV1(
        research_run_id="a" * 64,
        run_fingerprint="b" * 64,
        sequence_id="c" * 64,
        sequence_fingerprint="c" * 64,
        research_unit_ref="unit-vs01",
        lock_sha256="d" * 64,
        dataset_identity_fingerprint="e" * 64,
        hypothesis_identity_fingerprint="f" * 64,
        production_hypothesis_id="hyp-vs01",
        economic_unit_version="econ-vs01",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
        horizon=6,
        sample_n=60,
    )
    definition = _definition()
    qualification = QualificationResult(
        research_unit_ref=evidence.research_unit_ref,
        research_unit_identity_sha256="1" * 64,
        research_unit_lock_sha256="d" * 64,
        hypothesis_ref=definition.source_hypothesis_ref,
        evaluation_contract_ref="contract-vs01",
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
        producer_identity="vs01-test",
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
    lifecycle_store = CandidateLifecycleStore(tmp_path / "candidate_lifecycle.jsonl")
    lifecycle_store.append(candidate.candidate_id, "FORMED", reason="vs01 test")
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
        granted_by="vs01-human",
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
    adapter = StrategyDecisionToTradeIntentAdapter(
        strategy_decision_store=strategy_store,
        foundation_provenance_resolver=resolver,
        strategy_definition_registry=definition_registry,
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
        adapter=adapter,
    )


def _store_row_count(tmp_path: Path) -> int:
    path = tmp_path / "strategy_decisions.jsonl"
    if not path.is_file():
        return 0
    return len([line for line in path.read_text(encoding="utf-8").splitlines() if line.strip()])


# T1 — confidence exists from valid canonical research input

def test_t1_confidence_exists() -> None:
    evidence = _evidence()
    confidence = produce_canonical_confidence(
        ConfidenceSource(
            net_edge_bps=evidence.net_edge_bps,
            ci_low_bps=evidence.ci_low,
            sample_count=evidence.sample_count,
        )
    )
    assert confidence is not None
    assert Decimal("0") < confidence < Decimal("1")
    assert CANONICAL_CONFIDENCE_VERSION == "vs01-confidence-v1"


# T2 — confidence bounded on extremes

@pytest.mark.parametrize(
    "ci_low,sample_count,low,high",
    [
        (500.0, 200, Decimal("0.90"), Decimal("0.95")),
        (-500.0, 200, Decimal("0.05"), Decimal("0.10")),
        (22.0, 50, Decimal("0.90"), Decimal("0.95")),
        (0.0, 50, Decimal("0.49"), Decimal("0.51")),
    ],
)
def test_t2_confidence_bounded(ci_low, sample_count, low, high) -> None:
    confidence = produce_canonical_confidence(
        ConfidenceSource(net_edge_bps=10.0, ci_low_bps=ci_low, sample_count=sample_count)
    )
    assert low <= confidence <= high


# T3 — determinism

def test_t3_confidence_deterministic() -> None:
    source = ConfidenceSource(net_edge_bps=13.0, ci_low_bps=12.0, sample_count=60)
    first = produce_canonical_confidence(source)
    second = produce_canonical_confidence(source)
    assert first == second
    assert confidence_provenance(source, value=first) == confidence_provenance(
        source, value=second
    )


# T4 — no silent fallback

@pytest.mark.parametrize(
    "source",
    [
        ConfidenceSource(net_edge_bps=None, ci_low_bps=12.0, sample_count=60),
        ConfidenceSource(net_edge_bps=13.0, ci_low_bps=None, sample_count=60),
        ConfidenceSource(net_edge_bps=13.0, ci_low_bps=12.0, sample_count=None),
        ConfidenceSource(net_edge_bps=13.0, ci_low_bps=12.0, sample_count=0),
        ConfidenceSource(net_edge_bps=float("nan"), ci_low_bps=12.0, sample_count=60),
    ],
)
def test_t4_missing_source_fails_closed(source) -> None:
    with pytest.raises(CanonicalConfidenceError):
        produce_canonical_confidence(source)


def test_t4_no_fallback_syntax_in_producer() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge" / "application"
    text = (root / "canonical_confidence.py").read_text(encoding="utf-8")
    assert "or Decimal" not in text
    assert "or 0.5" not in text


# T5 — expected economics carried from Research evidence

def test_t5_expected_economics() -> None:
    economics = produce_expected_economics(_evidence())
    assert economics.expected_gross_edge_bps == Decimal("30")
    assert economics.expected_cost_bps == Decimal("17")
    assert economics.expected_net_edge_bps == Decimal("13")
    assert economics.net_edge_ci_low_bps == Decimal("12")
    assert economics.net_edge_ci_high_bps == Decimal("14")
    assert EXPECTED_ECONOMICS_OWNER == "Research"
    assert EXPECTED_COST_SOURCE_CLASS == "CONSERVATIVE_MODEL"
    assert EXPECTED_ECONOMICS_VERSION == "vs01-expected-economics-v1"


def test_t5_inconsistent_evidence_rejected() -> None:
    evidence = _evidence()
    broken = evidence.__class__(**{**evidence.to_dict(), "net_edge_bps": 99.0})
    with pytest.raises(CanonicalEconomicsError):
        produce_expected_economics(broken)


# T6 — Research/realized boundary: no execution inputs by construction

def test_t6_producer_has_no_execution_imports() -> None:
    root = Path(__file__).resolve().parents[1] / "src" / "sigforge" / "application"
    tree = ast.parse(
        (root / "canonical_expected_economics.py").read_text(encoding="utf-8")
    )
    modules = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    forbidden = ("economic_lifecycle", "layer5", "oms", "binance", "fills", "live_preflight")
    assert not [name for name in modules for token in forbidden if token in name]


def test_t6_dict_evidence_sufficient() -> None:
    economics = produce_expected_economics(
        {
            "gross_edge_bps": 30.0,
            "tca_bps": 17.0,
            "net_edge_bps": 13.0,
            "ci_low": 12.0,
            "ci_high": 14.0,
        }
    )
    assert economics.expected_cost_bps == Decimal("17")


# T7 — invalid decisions never reach the store

def test_t7_invalid_content_not_persisted(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    content = _engine_content(now=now)
    rejected = StrategyDecision(
        **{**content.__dict__, "action": StrategyAction.HOLD, "direction": None}
    ) if hasattr(content, "__dict__") else content
    with pytest.raises(ProductionStrategyDecisionError):
        produce_canonical_strategy_decision(
            rejected,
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
    assert _store_row_count(tmp_path) == 0


def test_t7_missing_evidence_not_persisted(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    with pytest.raises(ProductionStrategyDecisionError):
        produce_canonical_strategy_decision_from_evidence(
            _engine_content(now=now),
            evidence=None,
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
    assert _store_row_count(tmp_path) == 0


# T8 — unbound AlphaEvidence is rejected before canonical persistence.

def test_t8_unbound_research_evidence_not_persisted(tmp_path) -> None:
    now = datetime.now(timezone.utc).replace(microsecond=0)
    chain = _chain(tmp_path, now=now)
    with pytest.raises(
        ProductionStrategyDecisionError,
        match="CANONICAL_EVIDENCE_BINDING_INPUT_MISSING",
    ):
        produce_canonical_strategy_decision_from_evidence(
            _engine_content(now=now),
            evidence=_evidence(),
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
    assert _store_row_count(tmp_path) == 0
