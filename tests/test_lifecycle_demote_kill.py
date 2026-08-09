"""Sprint 17 Commit 1: DEMOTED / KILLED lifecycle events (terminal kill)."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.layer2_forecast.lifecycle import (
    EVENT_DEMOTED,
    EVENT_KILLED,
    ModelLifecycleRegistry,
)

MID = "model_abc123"


def _registry(tmp_path: Path) -> ModelLifecycleRegistry:
    return ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )


def test_demoted_state_and_effective_stage(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.init(operator="ops")
    event = registry.record_event(
        MID, EVENT_DEMOTED, reason="quality regression", operator="ops", to_stage="backtest"
    )
    assert event.event == EVENT_DEMOTED
    assert event.to_stage == "backtest"
    assert registry.effective_state(MID) == "demoted"
    demotion = registry.latest_demotion(MID)
    assert demotion is not None
    assert demotion.to_stage == "backtest"


def test_killed_is_terminal_and_blocks_revival(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.init(operator="ops")
    registry.record_event(MID, EVENT_KILLED, reason="falsified", operator="ops")
    assert registry.effective_state(MID) == "killed"
    assert registry.is_killed(MID) is True
    # no event may revive a killed model (not even REVALIDATED)
    with pytest.raises(ValueError):
        registry.record_event(MID, "REVALIDATED", reason="revive", operator="ops")
    with pytest.raises(ValueError):
        registry.record_event(MID, EVENT_DEMOTED, reason="x", operator="ops", to_stage="research")
    assert registry.effective_state(MID) == "killed"


def test_revalidate_clears_suspend_but_not_kill(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.init(operator="ops")
    registry.record_event(MID, "SUSPENDED", reason="decay", operator="ops")
    assert registry.effective_state(MID) == "suspended"
    registry.record_event(MID, "REVALIDATED", reason="passed", operator="ops")
    assert registry.effective_state(MID) == "active"
    assert registry.latest_demotion(MID) is None


def test_demotion_then_revalidation_keeps_demotion_trace(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.init(operator="ops")
    registry.record_event(
        MID, EVENT_DEMOTED, reason="regression", operator="ops", to_stage="paper"
    )
    registry.record_event(MID, "REVALIDATED", reason="recovered", operator="ops")
    # revalidation restores active, but the demotion is still auditable
    assert registry.effective_state(MID) == "active"
    assert registry.latest_demotion(MID) is not None


def test_lifecycle_event_carries_to_stage(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.init(operator="ops")
    event = registry.record_event(
        MID, EVENT_DEMOTED, reason="r", operator="o", to_stage="research"
    )
    payload = event.to_dict()
    assert payload["to_stage"] == "research"
