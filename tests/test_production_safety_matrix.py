"""Production safety matrix: 12 first-principles invariants, consolidated."""

from __future__ import annotations

from decimal import Decimal

from sigforge.application.promotion.contract import (
    PromotionStage,
    STAGES,
    StageState,
    evaluate_stage,
)
from sigforge.application.readiness.small_live_readiness import (
    current_readiness_verdict,
)
from sigforge.application.strategy_engine.exit_controller import ExitController
from sigforge.application.strategy_engine.position_lifecycle import PositionManager


def _all_evidence(stage: PromotionStage) -> dict[str, bool]:
    return {name: True for name in STAGES[stage].exit_evidence}


def test_invariant_2_no_certification_no_promotion() -> None:
    assert "certification_evidence" in STAGES[PromotionStage.R4_CANDIDATE_VALIDATION].exit_evidence
    assert "venue_verified_cost" in STAGES[PromotionStage.R4_CANDIDATE_VALIDATION].exit_evidence
    r4 = evaluate_stage(
        PromotionStage.R4_CANDIDATE_VALIDATION,
        previous_state=StageState.ELIGIBLE,
        inputs={"candidate": object()},
        evidence={},
    )
    assert r4.state == StageState.RUNNING  # missing evidence -> never PASSED


def test_invariant_4_5_6_promotion_chain_requires_previous_pass() -> None:
    for stage, inp in (
        (PromotionStage.R5_PAPER_SHADOW, "certified_candidate"),
        (PromotionStage.R6_DEMO_TESTNET_SOAK, "paper_shadow_pass"),
        (PromotionStage.R7_SMALL_LIVE_READINESS, "demo_testnet_pass"),
    ):
        verdict = evaluate_stage(
            stage,
            previous_state=StageState.NOT_REACHED,
            inputs={inp: object()},
            evidence=_all_evidence(stage),
        )
        assert verdict.state == StageState.BLOCKED


def test_invariant_8_open_requires_exit_path() -> None:
    m = PositionManager()
    m.begin_entry("p1", "BTC/USDT", "long")
    ok, reason = m.register_open("p1", protection_registered=False)
    assert ok is False and reason == "PROTECTION_REQUIRED"


def test_invariant_9_unknown_never_zero() -> None:
    from sigforge.layer7_evolution.alpha.tca_record import build_tca_record

    rec = build_tca_record(
        trade_id="t",
        gross_alpha_bps=Decimal("50"),
        expected_fee_bps=Decimal("10"),
        expected_spread_bps=Decimal("4"),
        expected_slippage_bps=Decimal("4"),
        expected_impact_bps=Decimal("0"),
        expected_funding_bps=Decimal("1"),
        expected_precision_bps=Decimal("0.1"),
        realized_fee_bps=Decimal("10"),
        realized_slippage_bps=Decimal("3"),
        realized_funding_bps=Decimal("1"),
    )
    assert rec.realized.spread.bps is None
    assert rec.cost_complete is False


def test_invariant_10_synthetic_candidate_is_not_certified() -> None:
    from sigforge.application.strategy_engine.contract import ExitPlan, MarketContext
    from sigforge.application.strategy_engine.strategy_intent_resolver import (
        StrategyIntentResolver,
    )
    from sigforge.contracts.first_order_candidate import FirstOrderCandidate
    from datetime import datetime, timezone

    candidate = FirstOrderCandidate(
        symbol="BTC/USDT", horizon=6, direction="long", strategy_id="s",
        gross_edge_bps=40.0, tca_bps=15.0, net_edge_bps=25.0,
        ci_low_bps=25.0, certified=False, evidence_fingerprint="ev",
    )
    intent = StrategyIntentResolver().resolve(
        candidate=candidate,
        market=MarketContext(symbol="BTC/USDT", timestamp=datetime.now(timezone.utc)),
        equity_usdt=Decimal("200"),
        exit_plan=ExitPlan(
            risk_budget_pct=Decimal("0.01"),
            stop_distance_pct=Decimal("0.02"),
            take_profit_pct=Decimal("0.06"),
        ),
    )
    assert intent is None


def test_invariant_12_readiness_is_not_authorization() -> None:
    verdict = current_readiness_verdict()
    assert verdict.eligible is False
    assert "certified_candidate" in verdict.blockers


def test_invariant_7_reconciliation_mismatch_is_reported() -> None:
    m = PositionManager()
    report = m.reconcile_with_truth(truth_open_ids={"untracked-pos"})
    assert report["untracked"] == ["untracked-pos"]  # never silently ignored
