"""Phase AL-2 A: Strategy Candidate Registry tests."""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.strategy_registry import (
    STRATEGY_STATUSES,
    StrategyRegistry,
)


def test_register_creates_candidate() -> None:
    registry = StrategyRegistry()
    candidate = registry.register("s1", "momentum", name="Momentum")
    assert candidate.status == "candidate"
    assert candidate.family == "momentum"
    assert registry.get("s1") == candidate


def test_register_idempotent() -> None:
    registry = StrategyRegistry()
    first = registry.register("s1", "momentum")
    second = registry.register("s1", "momentum")
    assert first == second
    assert len(registry.events("s1")) == 1


def test_lifecycle_transitions() -> None:
    registry = StrategyRegistry()
    registry.register("s1", "momentum")
    assert registry.transition("s1", "shadow", reason="SHADOW_ENTRY") is True
    assert registry.transition("s1", "validated", reason="GATE_PASSED") is True
    assert registry.transition("s1", "deprecated", reason="DECAY") is True
    assert registry.get("s1").status == "deprecated"
    events = registry.events("s1")
    assert [e.to_status for e in events] == [
        "candidate",
        "shadow",
        "validated",
        "deprecated",
    ]


def test_invalid_transition_rejected() -> None:
    registry = StrategyRegistry()
    registry.register("s1", "momentum")
    registry.transition("s1", "validated", reason="GATE_PASSED")
    with pytest.raises(ValueError):
        # validated is terminal except for deprecation; re-entering shadow is
        # not a valid transition.
        registry.transition("s1", "shadow", reason="REVIVE")
    assert registry.get("s1").status == "validated"


def test_deprecated_irreversible() -> None:
    registry = StrategyRegistry()
    registry.register("s1", "momentum")
    registry.transition("s1", "deprecated", reason="DECAY")
    with pytest.raises(ValueError):
        registry.transition("s1", "shadow", reason="REVIVE")


def test_noop_transition_returns_false() -> None:
    registry = StrategyRegistry()
    registry.register("s1", "momentum")
    assert registry.transition("s1", "candidate", reason="DUPLICATE") is False
    assert len(registry.events("s1")) == 1


def test_eligible_ids_excludes_deprecated() -> None:
    registry = StrategyRegistry()
    registry.register("s1", "momentum")
    registry.register("s2", "mean_reversion")
    registry.register("s3", "carry")
    registry.transition("s2", "deprecated", reason="DECAY")
    assert set(registry.eligible_ids()) == {"s1", "s3"}


def test_snapshot_shape_and_bandit_arm_isolation() -> None:
    registry = StrategyRegistry()
    registry.register("s1", "momentum")
    snap = registry.snapshot()
    assert set(snap) == {"strategies", "events", "eligible_ids"}
    assert snap["strategies"]["s1"]["status"] == "candidate"
    assert "arm" not in snap  # registry must not touch bandit arm state
    assert STRATEGY_STATUSES == (
        "candidate",
        "shadow",
        "validated",
        "deprecated",
    )
