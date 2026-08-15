"""P0-D Step B: Decision Fusion direction tests (TDD)."""

from __future__ import annotations

from types import SimpleNamespace

from sigforge.layer4_decision.fusion import fuse_decision


def _forecast(prob: float, confidence: float = 0.8):
    return SimpleNamespace(direction_prob=prob, confidence=confidence)


def test_forecast_only_long() -> None:
    verdict = fuse_decision(forecast=_forecast(0.65, 0.8))
    assert verdict.action == "open_long"
    assert verdict.direction == "long"
    assert "forecast" in verdict.direction_reason


def test_forecast_only_short() -> None:
    verdict = fuse_decision(forecast=_forecast(0.35, 0.8))
    assert verdict.action == "open_short"
    assert verdict.direction == "short"


def test_forecast_weak_holds() -> None:
    verdict = fuse_decision(forecast=_forecast(0.55, 0.5))
    assert verdict.action == "hold"


def test_alpha_edge_with_bias_flips_direction() -> None:
    verdict = fuse_decision(
        forecast=_forecast(0.5, 0.5),
        alpha_edge_bps=40.0,
        alpha_bias="short",
    )
    assert verdict.action == "open_short"
    assert any(s.source == "alpha" for s in verdict.signals)


def test_alpha_edge_without_bias_ignored() -> None:
    verdict = fuse_decision(
        forecast=_forecast(0.5, 0.5),
        alpha_edge_bps=40.0,
        alpha_bias=None,
    )
    # no direction from edge alone; weak forecast -> hold
    assert verdict.action == "hold"
    assert not any(s.source == "alpha" for s in verdict.signals)


def test_stale_event_risk_regime_ignored() -> None:
    verdict = fuse_decision(forecast=_forecast(0.8, 0.9), regime="event_risk")
    # Node 3: regime is state-only; a stale event_risk string must not veto.
    assert verdict.action == "open_long"
    assert "event_risk" not in verdict.direction_reason


def test_risk_veto() -> None:
    verdict = fuse_decision(forecast=_forecast(0.8, 0.9), risk_approved=False)
    assert verdict.action == "hold"
    assert "risk" in verdict.direction_reason


def test_candidate_boosts_confidence_not_direction() -> None:
    base = fuse_decision(forecast=_forecast(0.35, 0.8))
    with_candidate = fuse_decision(
        forecast=_forecast(0.35, 0.8), candidate_rank=1
    )
    assert base.action == "open_short"
    assert with_candidate.action == "open_short"
    assert with_candidate.confidence > base.confidence
    assert any(s.source == "candidate" for s in with_candidate.signals)


def test_deterministic() -> None:
    a = fuse_decision(
        forecast=_forecast(0.65, 0.8),
        alpha_edge_bps=20.0,
        alpha_bias="long",
        regime="trending",
        candidate_rank=1,
    )
    b = fuse_decision(
        forecast=_forecast(0.65, 0.8),
        alpha_edge_bps=20.0,
        alpha_bias="long",
        regime="trending",
        candidate_rank=1,
    )
    assert a.model_dump() if hasattr(a, "model_dump") else a == b
    assert a.direction_reason == b.direction_reason
