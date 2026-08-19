from __future__ import annotations

from sigforge.layer7_evolution.alpha.direction_consistency import (
    DirectionConsistencyVerdict,
    evaluate_direction_consistency,
)


def test_long_action_requires_long_edge():
    verdict = evaluate_direction_consistency("open_long", "long")
    assert isinstance(verdict, DirectionConsistencyVerdict)
    assert verdict.allowed is True
    assert verdict.reason == ""


def test_short_action_requires_short_edge():
    verdict = evaluate_direction_consistency("open_short", "short")
    assert verdict.allowed is True


def test_long_action_with_short_edge_blocks():
    verdict = evaluate_direction_consistency("open_long", "short")
    assert verdict.allowed is False
    assert "direction mismatch" in verdict.reason


def test_hold_never_authorizes():
    verdict = evaluate_direction_consistency("hold", "long")
    assert verdict.allowed is False
    assert verdict.reason == "hold decision is not an open authorization"

