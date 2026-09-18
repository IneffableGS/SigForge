"""M5 engineering closure E2E on paper/FakeExchange.

Full synthetic chain through the real authorities and the frozen execution
spine:

Research package -> CertificationDecision -> Certified Candidate ->
Strategy Authority (StrategyEngine) -> StrategyDecision -> TradeIntent ->
ExecutionPipeline (risk/policy/OMS) -> FakeExchange fill -> OUTCOME ->
RECONCILIATION -> EvaluationLedger -> FirstStrategyRoundTripEvidence.

This is an ENGINEERING closure test only. It never produces AlphaEvidence,
never certifies a real candidate, and must never be described as market
validity.
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from decimal import Decimal
from types import SimpleNamespace

import pytest

from sigforge.application.first_strategy_round_trip import (
    build_round_trip_evidence,
    validate_first_strategy_round_trip,
)
from sigforge.application.outcome import ensure_outcome_published
from sigforge.application.post_trade_closure import record_post_trade_closure
from sigforge.application.research_certification import evaluate_certification
from sigforge.application.strategy_engine.contract import (
    ExitPlan,
    MarketContext,
)
from sigforge.application.strategy_engine.strategy_intent_resolver import (
    EvidenceMeta,
    StrategyIntentResolver,
)
from sigforge.application.trade_service import _record_analysis_decisions
from sigforge.contracts.first_order_candidate import FirstOrderCandidate
from sigforge.core.event_bus.compat import to_envelope
from sigforge.core.event_bus.inprocess import InProcessEventBus
from sigforge.core.events.catalog import EventType
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.persistence.repository import Repository
from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector
from tests.conftest import make_paper_trading_context
from tests.integration.spine_fixtures import (
    make_event_store,
    make_ledger,
    make_limits,
    new_correlation_id,
)


def _package() -> dict:
    """Synthetic research package that passes the frozen statistical gates."""
    criteria = {
        name: "PASS"
        for name in (
            "oos",
            "robustness",
            "replication",
            "multiplicity",
            "evidence_integrity",
            "provenance_integrity",
        )
    }
    canonical = hashlib.sha256(
        "synthetic-research-package-e2e".encode("utf-8")
    ).hexdigest()
    return {
        "candidate_id": "cand-e2e",
        "research_run_id": "run-e2e",
        "hypothesis_id": "hyp-e2e",
        "evidence_fingerprint": canonical,
        "qualification_result_ref": "qual-e2e",
        "criteria": criteria,
        "numbers": {
            "net_ci_low_bps": 25.0,
            "net_edge_bps": 30.0,
            "sample_count": 60,
        },
        "mechanical_checks": {
            "fingerprints_valid": True,
            "evidence_refs_resolved": True,
            "provenance_complete": True,
            "evidence_gate_passed": True,
        },
    }


def _candidate(decision) -> FirstOrderCandidate:
    return FirstOrderCandidate(
        symbol="BTC/USDT",
        horizon=6,
        direction="long",
        candidate_id=decision.candidate_id,
        strategy_id="hyp-e2e",
        model_id="m-e2e",
        gross_edge_bps=45.0,
        tca_bps=15.0,
        net_edge_bps=30.0,
        ci_low_bps=25.0,
        ci_high_bps=40.0,
        certified=True,
        evidence_fingerprint=decision.evidence_fingerprint,
        certification_decision_ref=decision.decision_id,
        certification_decision_fingerprint=decision.decision_fingerprint,
    )


@pytest.mark.asyncio
async def test_full_synthetic_strategy_round_trip_evidence_passes(tmp_path) -> None:
    ledger = make_ledger(tmp_path)
    projector = DecisionLedgerProjector(ledger)
    exchange = FakeExchange(
        balance=Decimal("300"),
        prices={"BTC/USDT": Decimal("100")},
    )
    repo = Repository(tmp_path / "sigforge.db")
    pipe = ExecutionPipeline(
        exchange,
        repo,
        make_limits(),
        audit_dir=tmp_path / "audit",
        ledger_projector=projector,
        live_capital_min=Decimal("100"),
        live_capital_max=Decimal("300"),
        live_trading=False,
        execution_backend="native",
        mode="paper",
        data_dir=tmp_path,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        trading_context=make_paper_trading_context(),
    )
    store = make_event_store(tmp_path)
    bus = InProcessEventBus(store=store)

    async def _project(event) -> None:
        await projector.project(to_envelope(event))

    bus.subscribe(EventType.OUTCOME, _project)

    decision = evaluate_certification(
        _package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE
    )
    assert decision.decision == "CERTIFIED", decision.decision_reason
    # DEC-CERTAUTH-2026-09-16: candidate provenance must be verifier-checkable
    from sigforge.application.decision_store import DecisionStore

    decision_store = DecisionStore([tmp_path])
    decision_store.write(decision, tmp_path / "certification_decision.json")
    cand = _candidate(decision)
    from tests.certauth_helpers import seed_registry

    registry = seed_registry(
        decision, path=tmp_path / "strategy_registry.json", strategy_version="m-e2e"
    )

    now = datetime.now(timezone.utc)
    market = MarketContext(symbol="BTC/USDT", timestamp=now, regime="trending")
    evidence = EvidenceMeta(
        evidence_id="ev-e2e",
        model_version="m-e2e",
        feature_version="f-e2e",
        sample_count=60,
        confidence=Decimal("0.7"),
    )
    plan = ExitPlan(
        risk_budget_pct=Decimal("0.001"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )
    intent = StrategyIntentResolver().resolve(
        candidate=cand,
        market=market,
        equity_usdt=Decimal("300"),
        exit_plan=plan,
        evidence=evidence,
        decision_store=decision_store,
        strategy_registry=registry,
    )
    assert intent is not None, "strategy authority produced no intent"
    assert intent.strategy_source is not None
    assert intent.strategy_source["candidate_id"] == "cand-e2e"
    assert intent.strategy_source["strategy_id"] == "hyp-e2e"
    assert intent.strategy_source["evidence_id"] == "ev-e2e"

    trace_id = new_correlation_id(prefix="m5e2e")
    intent = _record_analysis_decisions(
        ledger,
        correlation_id=trace_id,
        forecast=None,
        intent=intent,
        certification_ref=decision.decision_ref(),
    )
    assert intent is not None
    assert intent.correlation_id == trace_id

    proposal = pipe.propose(intent, trace_id=trace_id)
    assert proposal.approval is not None
    order = pipe.confirm_and_execute(
        proposal.approval.approval_id,
        trace_id=trace_id,
    )
    assert order.success is True, order.message
    assert order.order_id is not None
    assert order.internal_order_id is not None

    await ensure_outcome_published(
        bus,
        trace_id,
        intent,
        order,
        decision_ledger=ledger,
        event_store=store,
    )
    app = SimpleNamespace(decision_ledger=ledger, data_dir=tmp_path)
    closure = record_post_trade_closure(
        app,
        correlation_id=trace_id,
        intent=intent,
        order=order,
    )
    assert closure["status"] == "RECORDED", closure

    chain = ledger.get_chain(trace_id)
    stages = [row["stage"] for row in chain]
    assert "STRATEGY_DECISION" in stages
    assert "TRADE_INTENT" in stages
    assert "OUTCOME" in stages
    assert "RECONCILIATION" in stages

    strategy_row = next(
        row for row in chain if row["stage"] == "STRATEGY_DECISION"
    )
    outcome_row = next(row for row in chain if row["stage"] == "OUTCOME")
    evaluation = EvaluationLedger(tmp_path / "sigforge_evaluation.db")
    eval_rows = [
        row
        for row in evaluation.by_kind("strategy_outcome")
        if row["trace_id"] == trace_id
    ]
    assert len(eval_rows) == 1

    evidence_bundle = build_round_trip_evidence(
        trace_id=trace_id,
        intent_id=intent.intent_id,
        order_id=order.order_id or "",
        fill_id=order.internal_order_id or "",
        candidate_id="cand-e2e",
        strategy_id="cand-e2e",
        certification_decision_ref=decision.decision_ref(),
        strategy_decision_ref=str(strategy_row["id"]),
        outcome_id=str(outcome_row["id"]),
        evaluation_entry_id=str(eval_rows[0]["id"]),
    )
    verdict = validate_first_strategy_round_trip(
        evidence_bundle,
        decision_ledger=ledger,
        evaluation_ledger=evaluation,
    )
    assert verdict.verdict == "PASS", verdict.reasons
    assert (
        verdict.criteria_results["strategy_decision_traceable"] == "PASS"
    )
    assert verdict.criteria_results["trade_intent_traceable"] == "PASS"
    assert verdict.criteria_results["outcome_traceable"] == "PASS"
    assert verdict.criteria_results["reconciliation_traceable"] == "PASS"
    assert verdict.criteria_results["evaluation_traceable"] == "PASS"
