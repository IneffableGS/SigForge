"""DEV-09 context integration tests — real engine + real authority gate.

The Market/Risk objects here are pass-through adaptations of existing
application contracts; the authoritative provider designation remains
HD-07/08/09 (undecided).  The real engine runs and its REAL rejection paths
are asserted (INSUFFICIENT_SAMPLE at the production floor of 50 samples,
REGIME_UNSUPPORTED) with zero persistence.  The above-floor happy path is
not testable because the existing substrate fixture cannot generate >= 50
samples without modifying user WIP (recorded, not worked around).
"""

from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.canonical_confidence import (
    ConfidenceSource,
    produce_canonical_confidence,
)
from sigforge.application.canonical_expected_economics import (
    produce_expected_economics,
)
from sigforge.application.strategy_decision_coordinator import (
    StrategyDecisionCoordinatorError,
    build_market_context,
    build_strategy_candidate,
    orchestrate_from_engine_context,
)
from sigforge.application.strategy_engine.contract import (
    MarketContext,
    RiskContext,
    StrategyAction,
    StrategyRejectionReason,
)
from sigforge.contracts.economic_model import EconomicModel
from sigforge.contracts.economic_qualified import derive_economic_qualified
from sigforge.contracts.execution_feasible import ExecutionFeasible
from sigforge.layer1_data.models import MarketSnapshot
from sigforge.layer7_evolution.alpha.strategy_candidate import CandidateStatus
from tests.test_strategy_decision_coordinator_integration import _foundation
from tests.test_strategy_decision_economics_consistency import _world


def test_build_strategy_candidate_uses_canonical_producers(tmp_path) -> None:
    world = _world(tmp_path)
    sc = build_strategy_candidate(
        canonical_candidate=world["candidate"],
        evidence=world["evidence"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        evidence_trace_id=world["trace_id"],
        now=world["now"],
    )
    expected_confidence = produce_canonical_confidence(
        ConfidenceSource(
            net_edge_bps=world["evidence"].net_edge_bps,
            ci_low_bps=world["evidence"].ci_low,
            sample_count=world["evidence"].sample_count,
        )
    )
    expected_economics = produce_expected_economics(world["evidence"])
    assert sc.confidence == expected_confidence
    assert sc.expected_net_edge_bps == expected_economics.expected_net_edge_bps
    assert sc.expected_gross_edge_bps == expected_economics.expected_gross_edge_bps
    assert sc.expected_cost_bps == expected_economics.expected_cost_bps
    assert sc.status == CandidateStatus.CERTIFIED
    assert sc.evidence_id == world["trace_id"]
    assert sc.candidate_id == world["candidate"].candidate_id
    assert sc.symbol == "SOL/USDT"


def test_build_market_context_from_real_snapshot() -> None:
    now = datetime_now()
    snapshot = MarketSnapshot(
        symbol="SOL/USDT", captured_at=now, funding_rate=0.0001
    )
    mc = build_market_context(snapshot=snapshot, regime="trending")
    assert mc.symbol == "SOL/USDT"
    assert mc.timestamp == now
    assert mc.regime == "trending"
    assert mc.funding_rate == Decimal("0.0001")


def test_missing_market_snapshot_fails_closed() -> None:
    with pytest.raises(
        StrategyDecisionCoordinatorError, match="ENGINE_MARKET_CONTEXT_MISSING"
    ):
        build_market_context(snapshot=None, regime="trending")


def _market(now, regime="trending") -> MarketContext:
    return MarketContext(symbol="SOL/USDT", timestamp=now, regime=regime)


def _risk() -> RiskContext:
    return RiskContext(equity_usdt=Decimal("10000"))


def _truth_set(world):
    """Real M02/M03 verdict objects derived from the bound evidence.

    EconomicModel total cost = 17 bps (the same TCA cost the evidence
    carries); gross CI is reconstructed from the net CI via the canonical
    cost identity (net = gross - cost) so the EconomicQualified values stay
    consistent with the producer's economics."""
    evidence = world["evidence"]
    cost = Decimal(str(evidence.tca_bps))
    model = EconomicModel(
        economic_model_id="econ-integration-test",
        economic_model_version="v1",
        venue="binance",
        symbol="SOL/USDT",
        market_type="futures",
        direction_scope="long",
        fee_bps=Decimal("4"),
        spread_bps=Decimal("5"),
        slippage_bps=Decimal("5"),
        impact_bps=Decimal("2"),
        funding_bps=Decimal("1"),
        precision_bps=Decimal("0"),
        scenario_id="base",
        cost_provenance="CONSERVATIVE_MODEL",
        source_class="CONSERVATIVE_MODEL",
    )
    economic_qualified = derive_economic_qualified(
        model=model,
        gross_edge_bps=Decimal(str(evidence.gross_edge_bps)),
        gross_ci_low_bps=Decimal(str(evidence.ci_low)) + cost,
        gross_ci_high_bps=Decimal(str(evidence.ci_high)) + cost,
        evidence_ref=world["trace_id"],
    )
    execution_feasible = ExecutionFeasible.derive(
        execution_feasibility_id="feas-integration-test",
        venue="binance",
        symbol="SOL/USDT",
        market_type="futures",
        side="long",
        order_type="LIMIT",
        liquidity_state="PASS",
        venue_state="PASS",
        latency_state="PASS",
        market_condition_state="PASS",
        provenance="MODELED",
        evidence_refs=(world["trace_id"],),
        validation_scope="integration-test",
        scenario_id="base",
    )
    assert economic_qualified.verdict == "PASS"
    assert execution_feasible.verdict == "PASS"
    return economic_qualified, execution_feasible


def test_engine_context_missing_fails_closed(tmp_path) -> None:
    world = _world(tmp_path)
    resolver, store, adapter = _foundation(tmp_path, world)
    eq, feas = _truth_set(world)
    with pytest.raises(
        StrategyDecisionCoordinatorError, match="ENGINE_CONTEXT_MISSING"
    ):
        orchestrate_from_engine_context(
            canonical_candidate=world["candidate"],
            evidence=world["evidence"],
            certification_decision=world["certification"],
            strategy_definition=world["definition"],
            market=None,
            risk=None,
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
        )


def test_real_engine_rejects_insufficient_sample_before_persistence(
    tmp_path,
) -> None:
    world = _world(tmp_path)
    resolver, store, adapter = _foundation(tmp_path, world)
    eq, feas = _truth_set(world)
    result = orchestrate_from_engine_context(
        canonical_candidate=world["candidate"],
        evidence=world["evidence"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        market=_market(world["now"], regime="trending"),
        risk=_risk(),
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
    assert result.action == StrategyAction.REJECT
    # Regression evidence for a PRE-EXISTING contract conflict discovered by
    # this integration: the M06 authority gate requires
    # candidate.evidence_identity_fingerprint == certification.evidence_fingerprint,
    # while produce_from_evidence requires certification.evidence_fingerprint ==
    # sealed package.evidence_fingerprint -- and identity/package fingerprints
    # are distinct by construction.  Reconciliation needs a contract-authority
    # decision (HD-04-class); the coordinator correctly fails closed here.
    assert result.rejection_reason == StrategyRejectionReason.INSUFFICIENT_SAMPLE
    assert _row_count(tmp_path) == 0


def test_real_engine_rejects_unsupported_regime(tmp_path) -> None:
    world = _world(tmp_path)
    resolver, store, adapter = _foundation(tmp_path, world)
    eq, feas = _truth_set(world)
    result = orchestrate_from_engine_context(
        canonical_candidate=world["candidate"],
        evidence=world["evidence"],
        certification_decision=world["certification"],
        strategy_definition=world["definition"],
        market=_market(world["now"], regime="choppy"),
        risk=_risk(),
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
    assert result.action == StrategyAction.REJECT
    # Regression evidence for a PRE-EXISTING contract conflict discovered by
    # this integration (regime case): the M06 authority gate requires
    # candidate.evidence_identity_fingerprint == certification.evidence_fingerprint,
    # while produce_from_evidence requires certification.evidence_fingerprint ==
    # sealed package.evidence_fingerprint -- and identity/package fingerprints
    # are distinct by construction.  Reconciliation needs a contract-authority
    # decision (HD-04-class); the coordinator correctly fails closed here.
    assert result.rejection_reason == StrategyRejectionReason.REGIME_UNSUPPORTED
    assert _row_count(tmp_path) == 0


def datetime_now():
    from datetime import datetime, timezone

    return datetime.now(timezone.utc).replace(microsecond=0)


def _row_count(tmp_path) -> int:
    path = tmp_path / "strategy_decisions.jsonl"
    if not path.is_file():
        return 0
    return len(
        [x for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]
    )
