"""Sprint 17 Commit 1: DEMOTED / KILLED lifecycle events (terminal kill)."""

from __future__ import annotations

import json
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


def test_cli_demote_kill_check(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    assert cli_main(["admin", "model-lifecycle", "init", "--data-dir", str(data_dir), "--operator", "ops", "--json"]) == 0
    capsys.readouterr()
    assert cli_main(["admin", "model-lifecycle", "demote", "--model-id", MID, "--to-stage", "backtest", "--reason", "regression", "--operator", "ops", "--data-dir", str(data_dir), "--json"]) == 0
    capsys.readouterr()
    rc = cli_main(["admin", "model-lifecycle", "check", "--model-id", MID, "--data-dir", str(data_dir), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "demoted"
    assert payload["demoted_to"] == "backtest"

    # kill requires confirm token
    assert cli_main(["admin", "model-lifecycle", "kill", "--model-id", MID, "--reason", "falsified", "--operator", "ops", "--data-dir", str(data_dir), "--json"]) == 1
    assert cli_main(["admin", "model-lifecycle", "kill", "--model-id", MID, "--reason", "falsified", "--operator", "ops", "--confirm", "KILL_MODEL", "--data-dir", str(data_dir), "--json"]) == 0
    capsys.readouterr()
    db = data_dir / "model_governance" / "model_lifecycle.db"
    before = db.read_bytes()
    rc = cli_main(["admin", "model-lifecycle", "check", "--model-id", MID, "--data-dir", str(data_dir), "--json"])
    payload = json.loads(capsys.readouterr().out)
    assert payload["is_killed"] is True
    assert db.read_bytes() == before  # check is read-only
