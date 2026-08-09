"""Sprint 22: online learning governance - policy gate + tick/proposal ledger."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.online_governance import (
    OnlineLearningGovernanceRegistry,
    build_online_governance_status,
)


def _registry(tmp_path: Path) -> OnlineLearningGovernanceRegistry:
    return OnlineLearningGovernanceRegistry(
        tmp_path / "data" / "model_governance" / "online_learning.db"
    )


def test_policy_register_append_only_and_latest(tmp_path) -> None:
    registry = _registry(tmp_path)
    p1 = registry.register_policy(
        enabled=False,
        mode="dry_run",
        scope="ml-direction",
        config_fingerprint="cfg1",
        operator="ops",
    )
    p2 = registry.register_policy(
        enabled=False,
        mode="dry_run",
        scope="ml-direction",
        config_fingerprint="cfg2",
        operator="ops",
    )
    assert len(registry.history_policies()) == 2
    latest = registry.effective_policy()
    assert latest is not None
    assert latest.config_fingerprint == "cfg2"
    assert p1.receipt_hash != p2.receipt_hash
    assert not hasattr(registry, "delete")


def test_tick_denied_without_policy(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError):
        registry.record_tick(
            model_ids=["model_a"],
            decay_metrics={"decay": 0.1},
            operator="ops",
        )


def test_tick_denied_when_policy_enabled(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.register_policy(
        enabled=True,
        mode="live",
        scope="ml-direction",
        config_fingerprint="cfg",
        operator="ops",
    )
    with pytest.raises(ValueError):
        registry.record_tick(
            model_ids=["model_a"],
            decay_metrics={"decay": 0.1},
            operator="ops",
        )


def test_tick_allowed_under_dry_run_policy(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.register_policy(
        enabled=False,
        mode="dry_run",
        scope="ml-direction",
        config_fingerprint="cfg",
        operator="ops",
    )
    tick = registry.record_tick(
        model_ids=["model_a", "model_b"],
        decay_metrics={"model_a": {"decay": 0.1}},
        operator="ops",
    )
    assert tick.model_ids == ("model_a", "model_b")
    assert len(registry.history_ticks()) == 1


def test_proposal_flow_human_resolution(tmp_path) -> None:
    registry = _registry(tmp_path)
    proposal = registry.submit_proposal(
        model_id="model_a",
        patch_fingerprint="patch_fp",
        operator="ops",
    )
    assert registry.effective_proposal_status(proposal.proposal_id) == "proposed"
    registry.resolve_proposal(
        proposal.proposal_id, status="accepted", operator="reviewer"
    )
    assert registry.effective_proposal_status(proposal.proposal_id) == "accepted"
    registry.resolve_proposal(
        proposal.proposal_id, status="declined", operator="reviewer"
    )
    assert registry.effective_proposal_status(proposal.proposal_id) == "declined"
    assert len(registry.history_proposals()) == 1
    assert len(registry.history_resolutions(proposal.proposal_id)) == 2


def test_status_read_only_and_guarded(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.register_policy(
        enabled=False,
        mode="dry_run",
        scope="ml-direction",
        config_fingerprint="cfg",
        operator="ops",
    )
    registry.record_tick(model_ids=["model_a"], decay_metrics={}, operator="ops")
    db = registry._path  # noqa: SLF001
    before = db.read_bytes()
    status = build_online_governance_status(registry)
    assert status.guarded is True
    assert status.tick_count == 1
    assert db.read_bytes() == before


def test_cli_policy_tick_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    assert cli_main(["admin", "online-learning", "policy", "--enabled", "false", "--mode", "dry_run", "--scope", "ml-direction", "--config-fingerprint", "cfg", "--operator", "ops", "--data-dir", str(data_dir), "--json"]) == 0
    capsys.readouterr()
    assert cli_main(["admin", "online-learning", "tick", "--model-ids", "model_a,model_b", "--decay-json", json.dumps({"model_a": {"decay": 0.1}}), "--operator", "ops", "--data-dir", str(data_dir), "--json"]) == 0
    capsys.readouterr()
    rc = cli_main(["admin", "online-learning", "status", "--data-dir", str(data_dir), "--json"])
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["guarded"] is True
    assert payload["tick_count"] == 1
    assert not (Path("data") / "model_governance").exists()
