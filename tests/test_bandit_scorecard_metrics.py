"""F1: StrategyScorecard generic metric registration tests."""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.bandit.scorecard import StrategyScorecard


def test_default_snapshot_unchanged_without_metrics() -> None:
    sc = StrategyScorecard(decay=0.9)
    sc.update("arm-a", 1.0)
    sc.update("arm-a", -0.5)
    snap = sc.snapshot()
    assert "metrics" not in snap
    assert snap["arm-a"]["samples"] == 2
    assert "reward_mean" in snap["arm-a"]


def test_register_metric_appears_in_snapshot() -> None:
    sc = StrategyScorecard()
    sc.update("arm-a", 1.0)
    sc.update("arm-a", -0.5)

    def win_ratio(arm, stat) -> float:
        return stat.hits / stat.samples if stat.samples else 0.0

    sc.register_metric("win_ratio", win_ratio)
    snap = sc.snapshot()
    assert snap["metrics"]["win_ratio"]["arm-a"] == pytest.approx(0.5)


def test_metric_fn_error_does_not_break_snapshot() -> None:
    sc = StrategyScorecard()
    sc.update("arm-a", 1.0)

    def _boom(arm, stat):
        raise RuntimeError("metric failed")

    sc.register_metric("boom", _boom)
    snap = sc.snapshot()
    assert snap["metrics"]["boom"]["arm-a"] is None
    assert snap["arm-a"]["reward_mean"] == 1.0


def test_register_metric_duplicate_rejected() -> None:
    sc = StrategyScorecard()
    sc.register_metric("m1", lambda arm, stat: 0.0)
    with pytest.raises(ValueError, match="already registered"):
        sc.register_metric("m1", lambda arm, stat: 1.0)


def test_register_metric_non_callable_rejected() -> None:
    sc = StrategyScorecard()
    with pytest.raises(TypeError, match="callable"):
        sc.register_metric("m1", 42)  # type: ignore[arg-type]
