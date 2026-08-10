"""Wave H4: alpha promotion governance (state machine + gates)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
    assess_alpha_decay,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
    build_alpha_health,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.promotion import (
    AlphaPromotionGovernance,
)
from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
)


def _registry(tmp_path: Path) -> AlphaLifecycleRegistry:
    registry = AlphaLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "alpha_registry.db"
    )
    registry.register(
        alpha_ref="ob_1",
        hypothesis_id="H01",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    return registry


def _healthy() -> object:
    return build_alpha_health(
        alpha_ref="ob_1",
        validation={
            "ic_mean": 0.05,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
        },
        runtime={"win_rate": 0.6, "avg_pnl": 0.01, "coverage_ratio": 0.8},
        decay=0.1,
    )


def _decayed() -> object:
    return assess_alpha_decay(alpha_ref="ob_1", decay=0.8, threshold=0.5)


def test_research_to_shadow_allowed(tmp_path) -> None:
    registry = _registry(tmp_path)
    gov = AlphaPromotionGovernance(registry)
    event = gov.transition(
        "ob_1",
        to_state="shadow",
        reason="first shadow",
        operator="ops",
        human_approved=True,
    )
    assert event.to_state == "shadow"
    assert registry.effective_state("ob_1") == "shadow"


def test_shadow_to_live_requires_healthy_and_no_decay(tmp_path) -> None:
    registry = _registry(tmp_path)
    gov = AlphaPromotionGovernance(registry)
    gov.transition(
        "ob_1", to_state="shadow", reason="r", operator="ops", human_approved=True
    )
    with pytest.raises(ValueError):
        gov.transition(
            "ob_1",
            to_state="live",
            reason="no health",
            operator="ops",
            human_approved=True,
        )
    event = gov.transition(
        "ob_1",
        to_state="live",
        reason="healthy",
        operator="ops",
        human_approved=True,
        health=_healthy(),
        decay_assessment=assess_alpha_decay(alpha_ref="ob_1", decay=0.1),
    )
    assert event.to_state == "live"


def test_live_to_suspended_requires_breach_or_health(tmp_path) -> None:
    registry = _registry(tmp_path)
    gov = AlphaPromotionGovernance(registry)
    gov.transition(
        "ob_1", to_state="shadow", reason="r", operator="ops", human_approved=True
    )
    gov.transition(
        "ob_1",
        to_state="live",
        reason="healthy",
        operator="ops",
        human_approved=True,
        health=_healthy(),
        decay_assessment=assess_alpha_decay(alpha_ref="ob_1", decay=0.1),
    )
    with pytest.raises(ValueError):
        gov.transition(
            "ob_1",
            to_state="suspended",
            reason="no breach",
            operator="ops",
            human_approved=True,
        )
    event = gov.transition(
        "ob_1",
        to_state="suspended",
        reason="decay breach",
        operator="ops",
        human_approved=True,
        decay_assessment=_decayed(),
    )
    assert event.to_state == "suspended"


def test_retired_is_terminal(tmp_path) -> None:
    registry = _registry(tmp_path)
    gov = AlphaPromotionGovernance(registry)
    gov.transition(
        "ob_1",
        to_state="retired",
        reason="falsified",
        operator="ops",
        human_approved=True,
    )
    assert registry.effective_state("ob_1") == "retired"
    with pytest.raises(ValueError):
        gov.transition(
            "ob_1",
            to_state="shadow",
            reason="revive",
            operator="ops",
            human_approved=True,
        )


def test_cli_promote_and_state(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    registry = AlphaLifecycleRegistry(
        data_dir / "model_governance" / "alpha_registry.db"
    )
    registry.register(
        alpha_ref="ob_1",
        hypothesis_id="H01",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    # promote to shadow without human approval -> fail-closed
    rc = cli_main(
        [
            "admin",
            "alpha-lifecycle",
            "promote",
            "--alpha-ref",
            "ob_1",
            "--to",
            "shadow",
            "--reason",
            "r",
            "--operator",
            "ops",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 1
    capsys.readouterr()
    rc = cli_main(
        [
            "admin",
            "alpha-lifecycle",
            "promote",
            "--alpha-ref",
            "ob_1",
            "--to",
            "shadow",
            "--reason",
            "r",
            "--operator",
            "ops",
            "--human-approve",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["to_state"] == "shadow"
    db = data_dir / "model_governance" / "alpha_registry.db"
    before = db.read_bytes()
    assert cli_main(["admin", "alpha-lifecycle", "state", "--alpha-ref", "ob_1", "--data-dir", str(data_dir), "--json"]) == 0
    state = json.loads(capsys.readouterr().out)
    assert state["state"] == "shadow"
    assert db.read_bytes() == before  # state read-only
