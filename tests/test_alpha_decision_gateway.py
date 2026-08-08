"""Phase AL-3.1: AlphaDecisionGateway pure-function tests."""

from __future__ import annotations

from datetime import datetime, timezone

from sigforge.contracts.alpha_decision import AlphaDecisionStatus
from sigforge.layer7_evolution.alpha.decision_gateway import (
    AlphaDecisionGateway,
    AlphaDecisionGatewayConfig,
)
from sigforge.layer7_evolution.alpha.evaluation import AlphaScore, AlphaScoreSet
from sigforge.layer7_evolution.alpha.strategy_selection import (
    StrategySelection,
)


def _score(
    *,
    score: float = 0.5,
    ic: float = 0.1,
    stability: float = 0.8,
    samples: int = 20,
) -> AlphaScore:
    return AlphaScore(
        kind="shadow_alpha",
        samples=samples,
        ic=ic,
        stability=stability,
        score=score,
    )


def _scores(**scores: AlphaScore) -> AlphaScoreSet:
    return AlphaScoreSet(scores=scores)


def _selection() -> StrategySelection:
    return StrategySelection(
        selected=["momentum", "carry"],
        weights={"momentum": 0.7, "carry": 0.3},
        regime="trending",
    )


def _allocation() -> dict[str, float]:
    return {"momentum": 0.6, "carry": 0.4}


def _build(gateway: AlphaDecisionGateway | None = None, **kwargs):
    gateway = gateway or AlphaDecisionGateway()
    args = {
        "alpha_scores": _scores(
            momentum=_score(),
            carry=_score(score=0.3),
        ),
        "strategy_selection": _selection(),
        "allocation": _allocation(),
        "strategy_id": "momentum",
        "symbol": "BTC/USDT",
        "direction": "long",
        "regime_context": "trending",
        "now": datetime(2026, 8, 8, tzinfo=timezone.utc),
    }
    args.update(kwargs)
    return gateway.build(**args)


def test_build_validates_decision() -> None:
    decision = _build()
    assert decision.status == AlphaDecisionStatus.VALIDATED
    assert decision.approval_required is True
    assert "GATE_PASSED" in decision.reason_codes
    assert decision.alpha_score == 0.5
    assert decision.regime_context["regime"] == "trending"
    assert decision.direction == "long"
    assert decision.valid_until is not None


def test_allocation_normalized_and_floored() -> None:
    decision = _build(
        gateway=AlphaDecisionGateway(
            config=AlphaDecisionGatewayConfig(min_alloc_weight=0.2)
        )
    )
    alloc = decision.recommended_allocation
    assert abs(sum(alloc.values()) - 1.0) < 1e-6
    assert min(alloc.values()) >= 0.2 - 1e-6


def test_insufficient_evidence_rejects() -> None:
    decision = _build(
        alpha_scores=_scores(momentum=_score(samples=3), carry=_score(samples=3))
    )
    assert decision.status == AlphaDecisionStatus.REJECTED
    assert "INSUFFICIENT_EVIDENCE" in decision.reason_codes


def test_score_below_floor_rejects() -> None:
    decision = _build(
        gateway=AlphaDecisionGateway(
            config=AlphaDecisionGatewayConfig(min_alpha_score=0.8)
        )
    )
    assert decision.status == AlphaDecisionStatus.REJECTED
    assert "SCORE_BELOW_FLOOR" in decision.reason_codes


def test_allocation_missing_rejects() -> None:
    decision = _build(allocation={})
    assert decision.status == AlphaDecisionStatus.REJECTED
    assert "ALLOCATION_MISSING" in decision.reason_codes


def test_negative_allocation_rejects() -> None:
    decision = _build(allocation={"momentum": -0.1, "carry": 0.1})
    assert decision.status == AlphaDecisionStatus.REJECTED
    assert "ALLOCATION_INVALID" in decision.reason_codes


def test_gateway_does_not_touch_external_state() -> None:
    # Gateway is pure: input dicts are not mutated.
    allocation = _allocation()
    _build(allocation=allocation)
    assert allocation == {"momentum": 0.6, "carry": 0.4}
