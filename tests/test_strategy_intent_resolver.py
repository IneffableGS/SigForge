"""P1: certified candidate -> StrategyEngine -> TradeIntent (sole producer)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.application.strategy_engine.contract import ExitPlan, MarketContext
from sigforge.application.strategy_engine.strategy_intent_resolver import (
    EvidenceMeta,
    StrategyIntentResolver,
)
from tests.certauth_helpers import seed_decision, seed_registry, verified_candidate


def _market() -> MarketContext:
    return MarketContext(symbol="BTC/USDT", timestamp=datetime.now(timezone.utc), regime="trending")


def _plan() -> ExitPlan:
    return ExitPlan(
        risk_budget_pct=Decimal("0.01"),
        stop_distance_pct=Decimal("0.02"),
        take_profit_pct=Decimal("0.06"),
    )


def test_certified_candidate_produces_strategy_intent(tmp_path) -> None:
    decision, store = seed_decision(tmp_path)
    candidate = verified_candidate(decision)
    registry = seed_registry(decision, path=tmp_path / "registry.json")
    intent = StrategyIntentResolver().resolve(
        candidate=candidate,
        market=_market(),
        equity_usdt=Decimal("200"),
        exit_plan=_plan(),
        evidence=EvidenceMeta(
            evidence_id="ev-1",
            model_version="m1",
            feature_version="f1",
            sample_count=60,
            confidence=Decimal("0.7"),
        ),
        decision_store=store,
        strategy_registry=registry,
    )
    assert intent is not None
    assert intent.strategy_source is not None
    assert intent.strategy_source["candidate_id"] == decision.candidate_id
    assert intent.strategy_source["strategy_id"] == decision.hypothesis_id
    assert intent.strategy_source["certification_id"] == decision.decision_id
    assert (
        intent.strategy_source["certification_decision_fingerprint"]
        == decision.decision_fingerprint
    )
    assert intent.strategy_source["evidence_id"] == "ev-1"


def test_missing_registry_record_fails_closed(tmp_path) -> None:
    """GAP-C: no ACTIVE registry record -> no intent (no in-memory fallback)."""
    decision, store = seed_decision(tmp_path)
    candidate = verified_candidate(decision)
    intent = StrategyIntentResolver().resolve(
        candidate=candidate,
        market=_market(),
        equity_usdt=Decimal("200"),
        exit_plan=_plan(),
        decision_store=store,
        strategy_registry=None,  # production default store is empty
    )
    assert intent is None


def test_expired_registry_record_fails_closed(tmp_path) -> None:
    from datetime import datetime, timedelta, timezone

    from sigforge.application.production_strategy_registry import (
        ProductionStrategyRecord,
        ProductionStrategyRegistry,
    )

    decision, store = seed_decision(tmp_path)
    candidate = verified_candidate(decision)
    registry = ProductionStrategyRegistry(tmp_path / "registry.json")
    now = datetime.now(timezone.utc)
    registry.upsert(
        ProductionStrategyRecord(
            strategy_id=decision.hypothesis_id,
            strategy_version="m1",
            candidate_id=decision.candidate_id,
            certification_decision_ref=decision.decision_id,
            certification_decision_fingerprint=decision.decision_fingerprint,
            evidence_fingerprint=decision.evidence_fingerprint,
            effective_from=(now - timedelta(days=30)).isoformat(),
            expires_at=(now - timedelta(days=1)).isoformat(),
        )
    )
    assert (
        StrategyIntentResolver().resolve(
            candidate=candidate,
            market=_market(),
            equity_usdt=Decimal("200"),
            exit_plan=_plan(),
            decision_store=store,
            strategy_registry=registry,
        )
        is None
    )


def test_superseded_registry_record_fails_closed(tmp_path) -> None:
    decision, store = seed_decision(tmp_path)
    candidate = verified_candidate(decision)
    from dataclasses import replace

    registry = seed_registry(decision, path=tmp_path / "registry.json")
    active = registry.records()[0]
    registry.upsert(
        replace(active, status="SUPERSEDED", superseded_by="cert-dec-2")
    )
    assert (
        StrategyIntentResolver().resolve(
            candidate=candidate,
            market=_market(),
            equity_usdt=Decimal("200"),
            exit_plan=_plan(),
            decision_store=store,
            strategy_registry=registry,
        )
        is None
    )


def test_wrong_strategy_version_registry_fails_closed(tmp_path) -> None:
    decision, store = seed_decision(tmp_path)
    candidate = verified_candidate(decision)
    registry = seed_registry(
        decision, path=tmp_path / "registry.json", strategy_version="other-v9"
    )
    assert (
        StrategyIntentResolver().resolve(
            candidate=candidate,
            market=_market(),
            equity_usdt=Decimal("200"),
            exit_plan=_plan(),
            evidence=EvidenceMeta(
                evidence_id="ev-1",
                model_version="m1",
                feature_version="f1",
                sample_count=60,
                confidence=Decimal("0.7"),
            ),
            decision_store=store,
            strategy_registry=registry,
        )
        is None
    )


def test_unverifiable_decision_reference_fails_closed(tmp_path) -> None:
    """Format-valid but unverifiable refs must never produce an intent."""
    from tests.certauth_helpers import verified_candidate as vc

    decision, _unused_store = seed_decision(tmp_path / "a")
    # candidate provenance points at a decision that is NOT in the used store
    candidate = vc(decision)
    empty_store_root = tmp_path / "b"
    empty_store_root.mkdir()
    from sigforge.application.decision_store import DecisionStore

    intent = StrategyIntentResolver().resolve(
        candidate=candidate,
        market=_market(),
        equity_usdt=Decimal("200"),
        exit_plan=_plan(),
        decision_store=DecisionStore([empty_store_root]),
    )
    assert intent is None


def test_missing_exit_plan_fails_closed(tmp_path) -> None:
    decision, store = seed_decision(tmp_path)
    intent = StrategyIntentResolver().resolve(
        candidate=verified_candidate(decision),
        market=_market(),
        equity_usdt=Decimal("200"),
        exit_plan=None,
        decision_store=store,
    )
    assert intent is None


def test_uncertified_candidate_fails_closed(tmp_path) -> None:
    decision, store = seed_decision(tmp_path)
    intent = StrategyIntentResolver().resolve(
        candidate=verified_candidate(decision, certified=False),
        market=_market(),
        equity_usdt=Decimal("200"),
        exit_plan=_plan(),
        decision_store=store,
    )
    assert intent is None


def test_missing_equity_fails_closed(tmp_path) -> None:
    decision, store = seed_decision(tmp_path)
    intent = StrategyIntentResolver().resolve(
        candidate=verified_candidate(decision),
        market=_market(),
        equity_usdt=Decimal("0"),
        exit_plan=_plan(),
        decision_store=store,
    )
    assert intent is None
