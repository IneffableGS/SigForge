"""Sprint 15 Commit 1: model lifecycle registry + health recommender (human-driven)."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer2_forecast.lifecycle import (
    ModelHealthCheck,
    ModelLifecycleRegistry,
    evaluate_model_health,
)

MID = "model_abc123"


def _registry(tmp_path: Path) -> ModelLifecycleRegistry:
    return ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )


def test_init_requires_operator_and_is_auditable(tmp_path) -> None:
    registry = _registry(tmp_path)
    init = registry.init(operator="ops")
    assert init.event == "INITIALIZED"
    assert init.operator == "ops"
    assert init.model_id == "*"
    assert len(registry.history()) == 1
    assert registry.effective_state(MID) == "active"


def test_suspend_and_revalidate_state_machine(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.init(operator="ops")
    assert registry.effective_state(MID) == "active"
    registry.record_event(MID, "SUSPENDED", reason="decay breach", operator="ops")
    assert registry.effective_state(MID) == "suspended"
    registry.record_event(MID, "REVALIDATED", reason="revalidation passed", operator="ops")
    assert registry.effective_state(MID) == "active"
    assert len(registry.history(MID)) == 2


def test_unknown_model_is_active(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.init(operator="ops")
    assert registry.effective_state("other_model") == "active"


def test_registry_append_only(tmp_path) -> None:
    registry = _registry(tmp_path)
    assert not hasattr(registry, "delete")
    assert not hasattr(registry, "update")


def test_receipt_is_deterministic_excluding_created_at(tmp_path) -> None:
    registry = _registry(tmp_path)
    a = registry.record_event(MID, "SUSPENDED", reason="r", operator="o", created_at="2026-01-01T00:00:00+00:00")
    b = registry.record_event(MID, "SUSPENDED", reason="r", operator="o", created_at="2026-08-10T00:00:00+00:00")
    assert a.receipt_hash == b.receipt_hash


def test_health_recommender_read_only_thresholds() -> None:
    ok = evaluate_model_health(decay=0.1, oos_ic_mean=0.05, walk_forward_passed=True)
    assert ok.suspend_recommended is False
    assert ok.healthy is True
    decayed = evaluate_model_health(decay=0.7, oos_ic_mean=0.05, walk_forward_passed=True)
    assert decayed.suspend_recommended is True
    assert any("decay" in r for r in decayed.reasons)
    risk = evaluate_model_health(decay=0.1, risk_breach=True)
    assert risk.suspend_recommended is True
    assert any("risk" in r for r in risk.reasons)
    low_ic = evaluate_model_health(decay=0.1, oos_ic_mean=0.0, walk_forward_passed=False)
    assert low_ic.suspend_recommended is True


def test_health_check_is_dataclass_with_reasons() -> None:
    check = ModelHealthCheck(healthy=False, suspend_recommended=True, reasons=("decay",))
    payload = check.to_dict()
    assert payload["suspend_recommended"] is True
    assert payload["reasons"] == ["decay"]


def test_cli_init_suspend_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    assert cli_main(["admin", "model-lifecycle", "init", "--data-dir", str(data_dir), "--operator", "ops", "--json"]) == 0
    capsys.readouterr()
    assert cli_main(["admin", "model-lifecycle", "suspend", "--model-id", MID, "--reason", "decay breach", "--operator", "ops", "--data-dir", str(data_dir), "--json"]) == 0
    capsys.readouterr()
    assert cli_main(["admin", "model-lifecycle", "revalidate", "--model-id", MID, "--reason", "passed", "--operator", "ops", "--data-dir", str(data_dir), "--json"]) == 0
    capsys.readouterr()
    rc = cli_main(["admin", "model-lifecycle", "status", "--model-id", MID, "--data-dir", str(data_dir), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "active"
    assert payload["count"] == 2
    db = data_dir / "model_governance" / "model_lifecycle.db"
    before = db.read_bytes()
    assert cli_main(["admin", "model-lifecycle", "status", "--model-id", MID, "--data-dir", str(data_dir), "--json"]) == 0
    assert db.read_bytes() == before  # status is read-only
