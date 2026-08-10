"""Wave H2: alpha health score (validation + runtime + decay aggregation)."""

from __future__ import annotations

import json

from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
    build_alpha_health,
)


def test_healthy_score_deterministic() -> None:
    a = build_alpha_health(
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
    b = build_alpha_health(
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
    assert a.score == b.score
    assert a.state == "healthy"
    assert a.score is not None and a.score >= 70


def test_not_scored_when_no_inputs() -> None:
    health = build_alpha_health(alpha_ref="ob_1")
    assert health.score is None
    assert health.state == "not_scored"
    assert any("missing" in r for r in health.reasons)


def test_decay_breach_caps_state() -> None:
    health = build_alpha_health(
        alpha_ref="ob_1",
        validation={
            "ic_mean": 0.05,
            "ic_ir": 0.9,
            "stability": 0.8,
            "walk_forward_passed": True,
        },
        runtime={"win_rate": 0.6, "avg_pnl": 0.01, "coverage_ratio": 0.8},
        decay=0.9,
    )
    assert health.decay_breach is True
    assert health.state in ("marginal", "unhealthy")
    assert any("decay" in r for r in health.reasons)


def test_unhealthy_when_validation_weak() -> None:
    health = build_alpha_health(
        alpha_ref="ob_1",
        validation={
            "ic_mean": -0.01,
            "ic_ir": 0.1,
            "stability": 0.1,
            "walk_forward_passed": False,
        },
        runtime={"win_rate": 0.4, "avg_pnl": -0.02, "coverage_ratio": 0.3},
        decay=0.6,
    )
    assert health.state == "unhealthy"


def test_cli_alpha_health(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    rc = cli_main(
        [
            "admin",
            "alpha-health",
            "--alpha-ref",
            "ob_1",
            "--validation-json",
            json.dumps(
                {
                    "ic_mean": 0.05,
                    "ic_ir": 0.9,
                    "stability": 0.8,
                    "walk_forward_passed": True,
                }
            ),
            "--runtime-json",
            json.dumps({"win_rate": 0.6, "avg_pnl": 0.01, "coverage_ratio": 0.8}),
            "--decay",
            "0.1",
            "--data-dir",
            str(tmp_path / "data"),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["state"] == "healthy"
