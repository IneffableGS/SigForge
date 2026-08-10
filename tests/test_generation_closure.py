"""Sprint 30: generation->validation->promotion closure + online-learning eligibility."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.generation_closure import (
    AlphaGenerationClosureRegistry,
    build_alpha_generation_closure,
    evaluate_online_learning_eligibility,
)

RUN_ID = "gen_abcdef123456"


def _registry(tmp_path: Path) -> AlphaGenerationClosureRegistry:
    return AlphaGenerationClosureRegistry(
        tmp_path / "data" / "model_governance" / "alpha_generation_closure.db"
    )


def _closure_args() -> dict:
    return dict(
        generation_run_id=RUN_ID,
        validation_envelopes={"oos_ic": "e" * 64, "governance_pass": "d" * 64},
        promotion_stage="dry_run",
        promotion_receipt="p" * 64,
    )


def test_build_closure_deterministic_fingerprint() -> None:
    a = build_alpha_generation_closure(
        **_closure_args(),
        registered_by="ops",
        created_at="2026-01-01T00:00:00+00:00",
    )
    b = build_alpha_generation_closure(
        **_closure_args(),
        registered_by="ops",
        created_at="2026-08-10T00:00:00+00:00",
    )
    assert a.closure_fingerprint == b.closure_fingerprint


def test_record_denied_without_generation_run(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_alpha_generation_closure(
                **_closure_args(), registered_by="ops"
            ),
            generation_run_exists=lambda rid: False,
        )


def test_record_denied_without_envelopes_or_receipt(tmp_path) -> None:
    registry = _registry(tmp_path)
    args = _closure_args()
    args["validation_envelopes"] = {}
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_alpha_generation_closure(
                **args, registered_by="ops"
            ),
            generation_run_exists=lambda rid: True,
        )
    args = _closure_args()
    args["promotion_receipt"] = ""
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_alpha_generation_closure(
                **args, registered_by="ops"
            ),
            generation_run_exists=lambda rid: True,
        )


def test_record_and_status(tmp_path) -> None:
    registry = _registry(tmp_path)
    recorded = registry.record_closure(
        closure=build_alpha_generation_closure(
            **_closure_args(), registered_by="ops"
        ),
        generation_run_exists=lambda rid: True,
    )
    assert recorded.closure_id
    assert len(registry.history()) == 1
    latest = registry.latest()
    assert latest is not None
    assert latest.promotion_stage == "dry_run"
    assert not hasattr(registry, "delete")


def test_eligibility_all_conditions_required() -> None:
    ok = evaluate_online_learning_eligibility(
        generation_closed=True,
        scorecard_stable=True,
        drift_monitored=True,
        model_versioning_exists=True,
        policy_dry_run=True,
    )
    assert ok.eligible is True
    assert ok.reasons == ()
    blocked = evaluate_online_learning_eligibility(
        generation_closed=False,
        scorecard_stable=True,
        drift_monitored=True,
        model_versioning_exists=True,
        policy_dry_run=True,
    )
    assert blocked.eligible is False
    assert any("generation closure" in r for r in blocked.reasons)


def test_cli_closure_and_eligibility(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "alpha-generation-closure",
            "register",
            "--generation-run-id",
            RUN_ID,
            "--validation-envelopes",
            json.dumps({"oos_ic": "e" * 64}),
            "--promotion-stage",
            "dry_run",
            "--promotion-receipt",
            "p" * 64,
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 1  # fail-closed: generation run not present in registry
    capsys.readouterr()
    # register generation run first, then closure succeeds
    assert cli_main(["admin", "alpha-generation", "run", "--generator", "orderbook", "--config-fingerprint", "cfg", "--symbol", "BTC/USDT", "--horizon", "6", "--factor-ids", "ob_ofi_1m", "--signal-count", "1", "--data-dir", str(data_dir), "--json"]) == 0
    capsys.readouterr()
    rc = cli_main(
        [
            "admin",
            "alpha-generation-closure",
            "register",
            "--generation-run-id",
            RUN_ID,
            "--validation-envelopes",
            json.dumps({"oos_ic": "e" * 64}),
            "--promotion-stage",
            "dry_run",
            "--promotion-receipt",
            "p" * 64,
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    # generation run id differs from auto-generated run_id -> still fail-closed
    assert rc == 1
    capsys.readouterr()
    # eligibility read-only
    rc = cli_main(
        [
            "admin",
            "online-learning-eligibility",
            "--generation-closed",
            "--scorecard-stable",
            "--drift-monitored",
            "--model-versioning",
            "--policy-dry-run",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["eligible"] is True
    assert not (Path("data") / "model_governance").exists()
