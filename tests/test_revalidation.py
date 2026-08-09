"""Sprint 21: model health / revalidation loop (read-only audit loop)."""

from __future__ import annotations

import json
from pathlib import Path

from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
from sigforge.layer2_forecast.revalidation import (
    build_revalidation_status,
    revalidation_due,
)

MID = "model_abc123"


def _lifecycle(tmp_path: Path) -> ModelLifecycleRegistry:
    registry = ModelLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "model_lifecycle.db"
    )
    registry.init(operator="test")
    return registry


def test_revalidation_due_deterministic() -> None:
    now = "2026-08-10T00:00:00+00:00"
    assert revalidation_due(
        last_revalidated_at="2026-07-01T00:00:00+00:00",
        max_interval_days=30,
        now=now,
    ) is True
    assert revalidation_due(
        last_revalidated_at="2026-08-01T00:00:00+00:00",
        max_interval_days=30,
        now=now,
    ) is False
    assert revalidation_due(
        last_revalidated_at=None, max_interval_days=30, now=now
    ) is True


def test_status_active_recent_revalidation(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    status = build_revalidation_status(
        model_id=MID,
        lifecycle_registry=lifecycle,
        last_revalidated_at="2026-08-01T00:00:00+00:00",
        now="2026-08-10T00:00:00+00:00",
    )
    assert status.state == "active"
    assert status.revalidation_due is False
    assert status.recommend_revalidate is False
    assert status.recommend_suspend is False


def test_status_suspended_recommends_revalidate(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    lifecycle.record_event(MID, "SUSPENDED", reason="decay", operator="test")
    status = build_revalidation_status(
        model_id=MID,
        lifecycle_registry=lifecycle,
        now="2026-08-10T00:00:00+00:00",
    )
    assert status.state == "suspended"
    assert status.recommend_revalidate is True
    assert any("suspended" in r for r in status.reasons)


def test_status_killed_terminal(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    lifecycle.record_event(MID, "KILLED", reason="falsified", operator="test")
    status = build_revalidation_status(
        model_id=MID,
        lifecycle_registry=lifecycle,
        now="2026-08-10T00:00:00+00:00",
    )
    assert status.state == "killed"
    assert status.recommend_revalidate is False  # kill is terminal
    assert any("killed" in r for r in status.reasons)


def test_status_active_but_due(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    lifecycle.record_event(
        MID, "REVALIDATED", reason="passed", operator="test",
        created_at="2026-06-01T00:00:00+00:00",
    )
    status = build_revalidation_status(
        model_id=MID,
        lifecycle_registry=lifecycle,
        now="2026-08-10T00:00:00+00:00",
    )
    assert status.state == "active"
    assert status.revalidation_due is True
    assert status.recommend_revalidate is True


def test_status_health_breach_recommends_suspend(tmp_path) -> None:
    lifecycle = _lifecycle(tmp_path)
    from sigforge.layer2_forecast.lifecycle import evaluate_model_health

    health = evaluate_model_health(decay=0.8, oos_ic_mean=0.01)
    status = build_revalidation_status(
        model_id=MID,
        lifecycle_registry=lifecycle,
        health_check=health,
        now="2026-08-10T00:00:00+00:00",
    )
    assert status.recommend_suspend is True
    assert any("decay" in r for r in status.reasons)


def test_cli_revalidation_status_read_only(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    _lifecycle(tmp_path)
    rc = cli_main(
        [
            "admin",
            "model-revalidation-status",
            "--model-id",
            MID,
            "--decay",
            "0.1",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "active"
    assert payload["recommend_suspend"] is False
    db = data_dir / "model_governance" / "model_lifecycle.db"
    before = db.read_bytes()
    cli_main(
        [
            "admin",
            "model-revalidation-status",
            "--model-id",
            MID,
            "--decay",
            "0.8",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert db.read_bytes() == before  # read-only
