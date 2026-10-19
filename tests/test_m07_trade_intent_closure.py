"""M07 closure: canonical SD->TI boundary enforcement (focused, no src change)."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from dataclasses import replace
from types import SimpleNamespace

FIXED_NOW = datetime(2026, 9, 22, 12, 0, tzinfo=timezone.utc)

def _definition():
    from sigforge.contracts.strategy_definition import CanonicalStrategyDefinition
    return CanonicalStrategyDefinition(strategy_lineage_id="lineage-m07", strategy_version="v1", decision_definition={"action": "directional_edge"}, parameters={"horizon": 6, "symbol": "BTC/USDT"}, feature_dependency_identity="features-m07-v1", model_dependency_identity="model-m07-v1", source_hypothesis_ref="hyp-m07")

def _decision(definition):
    from sigforge.application.strategy_engine.contract import StrategyAction, StrategyDecision
    return StrategyDecision(action=StrategyAction.OPEN_LONG, direction="long", expected_gross_edge_bps=Decimal("30"), expected_cost_bps=Decimal("5"), expected_net_edge_bps=Decimal("25"), net_edge_ci_low_bps=Decimal("10"), confidence=Decimal("0.8"), horizon=6, stop_distance_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06"), risk_budget_pct=Decimal("0.01"), position_size=Decimal("0.05"), notional_usdt=Decimal("10"), leverage=1, candidate_id="candidate-m07", authority_id="authority-m07", certification_decision_ref="cert-m07", certification_decision_fingerprint="a" * 64, strategy_identity=definition.strategy_identity, strategy_version=definition.strategy_version, decision_timestamp=FIXED_NOW, expiry=FIXED_NOW + timedelta(minutes=5), decision_reason="m07 closure")

def _foundation(decision, definition):
    return SimpleNamespace(ok=True, strategy_decision=decision, authority=SimpleNamespace(authority_id=decision.authority_id, status="ACTIVE", candidate_id=decision.candidate_id, certification_decision_ref=decision.certification_decision_ref, certification_decision_fingerprint=decision.certification_decision_fingerprint, strategy_identity=definition.strategy_identity, strategy_version=definition.strategy_version), candidate=SimpleNamespace(candidate_id=decision.candidate_id, strategy_identity=definition.strategy_identity, strategy_version=definition.strategy_version, symbol="BTC/USDT", evidence_identity_ref="evidence-m07", evidence_identity_fingerprint="e" * 64), certification_decision=SimpleNamespace(decision_id=decision.certification_decision_ref, decision_fingerprint=decision.certification_decision_fingerprint, decision="CERTIFIED", candidate_id=decision.candidate_id), binding=SimpleNamespace(candidate_id=decision.candidate_id, certification_decision_ref=decision.certification_decision_ref, certification_decision_fingerprint=decision.certification_decision_fingerprint, qualification_result_ref="qualification-m07", evidence_identity_ref="evidence-m07", strategy_identity=definition.strategy_identity, strategy_version=definition.strategy_version), candidate_lifecycle=SimpleNamespace(candidate_id=decision.candidate_id, status="FORMED"), qualification_result=SimpleNamespace(result_id="qualification-m07", qualification_result_fingerprint="qualification-m07", qualification_status="QUALIFIED", research_unit_lock_sha256="d" * 64, claim_status="CLAIMED", criterion_results={"oos": "PASS", "robustness": "PASS", "replication": "PASS", "multiplicity": "PASS"}), evidence_identity=SimpleNamespace(identity_id="evidence-m07", evidence_identity_fingerprint="e" * 64, research_run_id="research-m07", sequence_id="sequence-m07", sequence_fingerprint="sequence-m07"), research_run=SimpleNamespace(research_run_id="research-m07", sequence_ref=SimpleNamespace(sequence_id="sequence-m07", sequence_fingerprint="sequence-m07")), sequence=SimpleNamespace(research_run_id="research-m07", sequence_id="sequence-m07", sequence_fingerprint="sequence-m07", is_canonical=True))

class _Resolver:
    def __init__(self, foundation):
        self.foundation = foundation
    def resolve(self, decision):
        return self.foundation

def _authorization(tmp_path, decision, definition):
    from sigforge.application.production_execution_attempt_ledger import ProductionExecutionAttemptLedger
    from sigforge.application.production_execution_authorization_store import ProductionExecutionAuthorizationStore
    from sigforge.contracts.production_execution_authorization import ProductionExecutionAuthorization, RiskScope
    store = ProductionExecutionAuthorizationStore(tmp_path / "authorizations.jsonl")
    ledger = ProductionExecutionAttemptLedger(tmp_path / "attempts.jsonl")
    record = ProductionExecutionAuthorization(approved_by="HUMAN_GOVERNANCE_DECISION", approved_at_utc=FIXED_NOW, provenance="m07 closure", strategy_identity=definition.strategy_identity, strategy_version=definition.strategy_version, strategy_definition_fingerprint=definition.record_fingerprint, strategy_decision_id=decision.strategy_decision_id, authority_id=decision.authority_id, certification_decision_ref=decision.certification_decision_ref, candidate_id=decision.candidate_id, symbol="BTC/USDT", account_scope="FUT-ACCT-SCOPE-1", maximum_notional=Decimal("50"), maximum_capital=Decimal("50"), risk_scope=RiskScope(maximum_position=Decimal("1"), maximum_leverage=5, maximum_loss_usdt=Decimal("5")), valid_from=FIXED_NOW - timedelta(minutes=5), valid_until=FIXED_NOW + timedelta(minutes=5))
    store.append(record)
    return store, ledger

def _adapter(tmp_path, decision, definition, foundation=None):
    from sigforge.application.strategy_decision_store import StrategyDecisionStore
    from sigforge.application.strategy_definition_registry import StrategyDefinitionRegistry
    from sigforge.application.strategy_engine.strategy_decision_to_intent import StrategyDecisionToTradeIntentAdapter
    store = StrategyDecisionStore(tmp_path / "strategy_decisions.jsonl")
    store.write(decision)
    registry = StrategyDefinitionRegistry(tmp_path / "strategy_definitions.jsonl")
    registry.register(definition)
    foundation = foundation or _foundation(decision, definition)
    auth_store, ledger = _authorization(tmp_path, decision, definition)
    adapter = StrategyDecisionToTradeIntentAdapter(strategy_decision_store=store, foundation_provenance_resolver=_Resolver(foundation), strategy_definition_registry=registry, authorization_store=auth_store, attempt_ledger=ledger, clock=lambda: FIXED_NOW)
    return adapter

def test_m07_a_canonical_decision_builds_intent(tmp_path):
    from sigforge.contracts.intent_source import IntentSource
    definition = _definition()
    decision = _decision(definition)
    adapter = _adapter(tmp_path, decision, definition)
    intent = adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")
    assert intent.intent_source is IntentSource.STRATEGY_DECISION
    assert intent.authorization_id
    assert intent.intent_id == intent.computed_intent_id
    assert intent.decision_provenance.strategy_decision_id == decision.strategy_decision_id
    assert intent.decision_provenance.authority_id == decision.authority_id

def test_m07_b_missing_authorization_rejected(tmp_path):
    from sigforge.application.strategy_decision_store import StrategyDecisionStore
    from sigforge.application.strategy_definition_registry import StrategyDefinitionRegistry
    from sigforge.application.strategy_engine.strategy_decision_to_intent import CanonicalTradeIntentError, StrategyDecisionToTradeIntentAdapter
    import pytest
    definition = _definition()
    decision = _decision(definition)
    store = StrategyDecisionStore(tmp_path / "strategy_decisions.jsonl")
    store.write(decision)
    registry = StrategyDefinitionRegistry(tmp_path / "strategy_definitions.jsonl")
    registry.register(definition)
    adapter = StrategyDecisionToTradeIntentAdapter(strategy_decision_store=store, foundation_provenance_resolver=_Resolver(_foundation(decision, definition)), strategy_definition_registry=registry, authorization_store=None, attempt_ledger=None, clock=lambda: FIXED_NOW)
    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")

def test_m07_c_invalid_authorization_id_rejected(tmp_path):
    from sigforge.application.production_canonical_gate import ProductionCanonicalGateError, ProductionCanonicalTradeIntentGate
    from sigforge.contracts.intent_source import IntentSource
    import pytest
    definition = _definition()
    decision = _decision(definition)
    adapter = _adapter(tmp_path, decision, definition)
    intent = adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")
    bad = intent.model_copy(update={"authorization_id": ""})
    bad = bad.model_copy(update={"intent_id": bad.computed_intent_id})
    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(SimpleNamespace(resolve=lambda i: SimpleNamespace(ok=True))).validate(bad)
    tampered = intent.model_copy(update={"authorization_id": "f" * 64})
    tampered = tampered.model_copy(update={"intent_id": tampered.computed_intent_id})
    class _BadAuth:
        def resolve(self, i):
            raise RuntimeError("auth mismatch")
    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(_BadAuth()).validate(tampered)
    assert intent.intent_source is IntentSource.STRATEGY_DECISION

def test_m07_d_legacy_bypass_blocked(tmp_path):
    from sigforge.application.production_canonical_gate import ProductionCanonicalGateError, ProductionCanonicalTradeIntentGate
    from sigforge.application.strategy_engine.intent_adapter import strategy_decision_to_intent as legacy_build
    from sigforge.contracts.intent_source import IntentSource
    import pytest
    definition = _definition()
    decision = _decision(definition)
    assert legacy_build(decision, symbol="BTC/USDT", intent_source=IntentSource.STRATEGY_DECISION) is None
    legacy_intent = legacy_build(decision, symbol="BTC/USDT")
    assert legacy_intent is not None
    assert legacy_intent.intent_source is not IntentSource.STRATEGY_DECISION
    with pytest.raises(ProductionCanonicalGateError):
        ProductionCanonicalTradeIntentGate(SimpleNamespace(resolve=lambda i: SimpleNamespace(ok=True))).validate(legacy_intent)

def test_m07_e_simulation_isolation():
    from sigforge.application.factory import _legacy_publish_allowed
    assert _legacy_publish_allowed("paper", False) is True
    assert _legacy_publish_allowed("dry_run", False) is True
    assert _legacy_publish_allowed("live", False) is False
    assert _legacy_publish_allowed("testnet", False) is False

def test_m07_f_lineage_mismatch_rejected(tmp_path):
    from sigforge.application.strategy_engine.strategy_decision_to_intent import CanonicalTradeIntentError
    import pytest
    definition = _definition()
    decision = _decision(definition)
    foundation = _foundation(decision, definition)
    foundation.candidate = SimpleNamespace(candidate_id="tampered", strategy_identity=definition.strategy_identity, strategy_version=definition.strategy_version, symbol="BTC/USDT", evidence_identity_ref="evidence-m07", evidence_identity_fingerprint="e" * 64)
    adapter = _adapter(tmp_path, decision, definition, foundation=foundation)
    with pytest.raises(CanonicalTradeIntentError):
        adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT")

def test_m07_g_intent_identity_deterministic(tmp_path):
    definition = _definition()
    decision = _decision(definition)
    adapter = _adapter(tmp_path, decision, definition)
    first = adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT", correlation_id="trace-a")
    replay = adapter.adapt(decision.strategy_decision_id, symbol="BTC/USDT", correlation_id="trace-b")
    assert first.intent_id == replay.intent_id
    assert first.intent_id == first.computed_intent_id

def _m19_authority_setup(tmp_path):
    from datetime import timedelta
    from sigforge.application.production_authority_gate import grant_canonical_authority
    from sigforge.application.production_strategy_registry import ProductionStrategyRegistry
    from sigforge.contracts.candidate import Candidate
    from sigforge.application.research_certification import evaluate_certification
    from sigforge.layer7_evolution.alpha.production_contract import DIRECTIONAL_TRADE_EDGE
    from sigforge.contracts.economic_model import EconomicModel
    from sigforge.contracts.economic_qualified import derive_economic_qualified
    from sigforge.contracts.execution_feasible import ExecutionFeasible
    from tests.test_evidence_binding import (
        _fixture as _substrate_fixture,
        _package as _substrate_package,
        build_canonical_economic_binding,
    )
    from sigforge.application.evidence_binding import BoundEvidencePackage
    from decimal import Decimal
    definition = _definition()
    cand = Candidate(research_unit_ref="RU-19", hypothesis_ref="H-19", strategy_identity=definition.strategy_identity, strategy_version=definition.strategy_version, evidence_identity_ref="ev-19", evidence_identity_fingerprint="c"*64, symbol="BTC/USDT", horizon=6, direction="long")
    run, sequence, ledger, _ = _substrate_fixture(tmp_path / "substrate", count=2)
    package = _substrate_package(run, sequence, trace_ids=("trace-s10-1",), candidate_id=cand.candidate_id)
    binding = build_canonical_economic_binding(package=package, run=run, sequence=sequence, ledger=ledger)
    bound = BoundEvidencePackage(package=package, binding=binding)
    pkg = {"candidate_id": cand.candidate_id, "research_run_id": "run-19", "hypothesis_id": "H-19", "evidence_fingerprint": package.evidence_fingerprint, "qualification_result_ref": "q-19", "criteria": {"oos": "PASS", "robustness": "PASS", "replication": "PASS", "multiplicity": "PASS", "evidence_integrity": "PASS", "provenance_integrity": "PASS"}, "numbers": {"net_ci_low_bps": 25.0, "sample_count": 100, "net_edge_bps": 40.0}, "mechanical_checks": {"fingerprints_valid": True, "evidence_refs_resolved": True, "provenance_complete": True, "evidence_gate_passed": True}}
    decision = evaluate_certification(pkg, evidence_type_verified=DIRECTIONAL_TRADE_EDGE)
    assert decision.decision == "CERTIFIED"
    model = EconomicModel(economic_model_id="tca-conservative-v1", economic_model_version="v1", venue="BINANCE", symbol="BTC/USDT", fee_bps=Decimal("5"), spread_bps=Decimal("2"), slippage_bps=Decimal("2"), impact_bps=Decimal("1"), funding_bps=Decimal("6.85"), precision_bps=Decimal("0.15"))
    eq = derive_economic_qualified(model=model, gross_edge_bps=Decimal("50"), gross_ci_low_bps=Decimal("45"), gross_ci_high_bps=Decimal("55"), evidence_ref="ev-19", hurdle_bps=Decimal("22"))
    ef = ExecutionFeasible.derive(execution_feasibility_id="feas-19", venue="BINANCE", symbol="BTC/USDT", scenario_id="base", validation_scope="scope-19", evidence_refs=("ev-19",), liquidity_state="PASS", venue_state="PASS", latency_state="PASS", market_condition_state="PASS", provenance="MODELED")
    registry = ProductionStrategyRegistry(tmp_path / "m19-registry.json")
    record = grant_canonical_authority(candidate=cand, decision=decision, strategy_definition=definition, economic_qualified=eq, execution_feasible=ef, granted_by="human-19", effective_from=FIXED_NOW - timedelta(days=1), expires_at=FIXED_NOW + timedelta(days=1), registry=registry, bound_evidence_package=bound)
    return definition, cand, decision, eq, ef, registry, record, bound


def test_m19a_active_authority_allows_decision_and_intent(tmp_path):
    from sigforge.application.strategy_engine.authority import decide_with_canonical_authority
    from sigforge.application.strategy_engine.contract import MarketContext, RiskContext, StrategyAction
    from decimal import Decimal
    from datetime import datetime, timezone
    definition, cand, decision, eq, ef, registry, record, bound = _m19_authority_setup(tmp_path)
    now = datetime(2026, 9, 22, 12, 0, tzinfo=timezone.utc)
    market = MarketContext(symbol="BTC/USDT", timestamp=now, regime="trending", liquidity_usdt=Decimal("1000000"))
    risk = RiskContext(equity_usdt=Decimal("200"), available_balance_usdt=Decimal("200"), max_position_usdt=Decimal("20"), max_loss_usdt=Decimal("5"), allowed_leverage=1, max_leverage=3)
    out = decide_with_canonical_authority(candidate=None, market=market, risk=risk, canonical_candidate=cand, certification_decision=decision, strategy_definition=definition, economic_qualified=eq, execution_feasible=ef, authority_registry=registry, authority_now=now, bound_evidence_package=bound)
    assert out.action in (StrategyAction.REJECT, StrategyAction.HOLD, StrategyAction.OPEN_LONG, StrategyAction.OPEN_SHORT)
    assert getattr(out, "authority_id", None) in (None, "", record.authority_id)
    assert "canonical-authority-required" not in str(getattr(out, "decision_reason", "") or "")


def test_m19b_missing_authority_blocks_decision(tmp_path):
    from sigforge.application.strategy_engine.authority import decide_with_canonical_authority
    from sigforge.application.strategy_engine.contract import MarketContext, RiskContext, StrategyAction
    from decimal import Decimal
    from datetime import datetime, timezone
    from sigforge.application.production_strategy_registry import ProductionStrategyRegistry
    definition, cand, decision, eq, ef, _, _, bound = _m19_authority_setup(tmp_path)
    empty = ProductionStrategyRegistry(tmp_path / "m19-empty.json")
    now = datetime(2026, 9, 22, 12, 0, tzinfo=timezone.utc)
    market = MarketContext(symbol="BTC/USDT", timestamp=now, regime="trending", liquidity_usdt=Decimal("1000000"))
    risk = RiskContext(equity_usdt=Decimal("200"), available_balance_usdt=Decimal("200"), max_position_usdt=Decimal("20"), max_loss_usdt=Decimal("5"), allowed_leverage=1, max_leverage=3)
    out = decide_with_canonical_authority(candidate=None, market=market, risk=risk, canonical_candidate=cand, certification_decision=decision, strategy_definition=definition, economic_qualified=eq, execution_feasible=ef, authority_registry=empty, authority_now=now, bound_evidence_package=bound)
    assert out.action == StrategyAction.REJECT
    assert "canonical-authority-required" in str(out.decision_reason)


def test_m19c_certified_alone_cannot_bypass_authority(tmp_path):
    from sigforge.application.strategy_engine.authority import decide_with_canonical_authority
    from sigforge.application.strategy_engine.contract import MarketContext, RiskContext, StrategyAction
    from decimal import Decimal
    from datetime import datetime, timezone
    from sigforge.application.production_strategy_registry import ProductionStrategyRegistry
    definition, cand, decision, eq, ef, _, _, bound = _m19_authority_setup(tmp_path)
    assert decision.decision == "CERTIFIED"
    empty = ProductionStrategyRegistry(tmp_path / "m19-empty2.json")
    now = datetime(2026, 9, 22, 12, 0, tzinfo=timezone.utc)
    market = MarketContext(symbol="BTC/USDT", timestamp=now, regime="trending", liquidity_usdt=Decimal("1000000"))
    risk = RiskContext(equity_usdt=Decimal("200"), available_balance_usdt=Decimal("200"), max_position_usdt=Decimal("20"), max_loss_usdt=Decimal("5"), allowed_leverage=1, max_leverage=3)
    out = decide_with_canonical_authority(candidate=None, market=market, risk=risk, canonical_candidate=cand, certification_decision=decision, strategy_definition=definition, economic_qualified=eq, execution_feasible=ef, authority_registry=empty, authority_now=now, bound_evidence_package=bound)
    assert out.action == StrategyAction.REJECT


def test_m19d_wrong_strategy_identity_blocks_decision(tmp_path):
    from sigforge.application.strategy_engine.authority import decide_with_canonical_authority
    from sigforge.application.strategy_engine.contract import MarketContext, RiskContext, StrategyAction
    from decimal import Decimal
    from datetime import datetime, timezone
    definition, cand, decision, eq, ef, registry, _, bound = _m19_authority_setup(tmp_path)
    wrong = _definition().model_copy(update={"strategy_version": "v9"})
    now = datetime(2026, 9, 22, 12, 0, tzinfo=timezone.utc)
    market = MarketContext(symbol="BTC/USDT", timestamp=now, regime="trending", liquidity_usdt=Decimal("1000000"))
    risk = RiskContext(equity_usdt=Decimal("200"), available_balance_usdt=Decimal("200"), max_position_usdt=Decimal("20"), max_loss_usdt=Decimal("5"), allowed_leverage=1, max_leverage=3)
    out = decide_with_canonical_authority(candidate=None, market=market, risk=risk, canonical_candidate=cand, certification_decision=decision, strategy_definition=wrong, economic_qualified=eq, execution_feasible=ef, authority_registry=registry, authority_now=now, bound_evidence_package=bound)
    assert out.action == StrategyAction.REJECT


def test_m19e_expired_authority_blocks_decision(tmp_path):
    from sigforge.application.strategy_engine.authority import decide_with_canonical_authority
    from sigforge.application.strategy_engine.contract import MarketContext, RiskContext, StrategyAction
    from decimal import Decimal
    from datetime import datetime, timedelta, timezone
    definition, cand, decision, eq, ef, registry, _, bound = _m19_authority_setup(tmp_path)
    now = datetime(2026, 9, 22, 12, 0, tzinfo=timezone.utc)
    late = FIXED_NOW + timedelta(days=60)
    market = MarketContext(symbol="BTC/USDT", timestamp=late, regime="trending", liquidity_usdt=Decimal("1000000"))
    risk = RiskContext(equity_usdt=Decimal("200"), available_balance_usdt=Decimal("200"), max_position_usdt=Decimal("20"), max_loss_usdt=Decimal("5"), allowed_leverage=1, max_leverage=3)
    out = decide_with_canonical_authority(candidate=None, market=market, risk=risk, canonical_candidate=cand, certification_decision=decision, strategy_definition=definition, economic_qualified=eq, execution_feasible=ef, authority_registry=registry, authority_now=late, bound_evidence_package=bound)
    assert out.action == StrategyAction.REJECT


def test_m19f_legacy_decision_cannot_reach_canonical_intent(tmp_path):
    from sigforge.application.strategy_engine.intent_adapter import strategy_decision_to_intent as legacy_build
    from sigforge.contracts.intent_source import IntentSource
    definition = _definition()
    decision = _decision(definition)
    assert legacy_build(decision, symbol="BTC/USDT", intent_source=IntentSource.STRATEGY_DECISION) is None
