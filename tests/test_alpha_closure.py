"""Sprint 25: alpha research lifecycle closure - full chain validation."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.closure import (
    AlphaClosureRegistry,
    build_alpha_closure,
    build_alpha_closure_status,
)
from sigforge.layer7_evolution.alpha.hypothesis_registry import AlphaHypothesis
from sigforge.layer7_evolution.alpha.model_hypothesis import (
    ModelHypothesisLinkRegistry,
    link_model_to_hypothesis,
)

HYP = "H01"
MID = "model_abc123"
MFP = "f" * 64


def _hypothesis() -> AlphaHypothesis:
    return AlphaHypothesis(
        hypothesis_id=HYP,
        name="Funding Extreme Mean Reversion",
        source="funding_zscore",
        expected_direction="long",
        effective_regime="all",
        falsifiable_ic_range=(-0.02, 0.02),
        invalidation_condition="ic_mean inside range",
        symbol="BTC/USDT",
    )


def _links(tmp_path: Path) -> ModelHypothesisLinkRegistry:
    registry = ModelHypothesisLinkRegistry(
        tmp_path / "data" / "model_governance" / "model_hypothesis_links.db"
    )
    link_model_to_hypothesis(
        model_id=MID, hypothesis=_hypothesis(), registry=registry
    )
    return registry


def _closure_args() -> dict:
    return dict(
        hypothesis_id=HYP,
        model_id=MID,
        validation_envelopes={"oos_ic": "e" * 64, "governance_pass": "d" * 64},
        promotion_stage="dry_run",
        promotion_receipt="p" * 64,
        research_evidence_fp="r" * 64,
    )


def test_build_closure_deterministic_fingerprint() -> None:
    a = build_alpha_closure(
        **_closure_args(),
        registered_by="ops",
        created_at="2026-01-01T00:00:00+00:00",
    )
    b = build_alpha_closure(
        **_closure_args(),
        registered_by="ops",
        created_at="2026-08-10T00:00:00+00:00",
    )
    assert a.closure_fingerprint == b.closure_fingerprint


def test_record_denied_without_model_link(tmp_path) -> None:
    registry = AlphaClosureRegistry(
        tmp_path / "data" / "model_governance" / "alpha_closure.db"
    )
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_alpha_closure(**_closure_args(), registered_by="ops"),
            link_registry=ModelHypothesisLinkRegistry(
                tmp_path / "data" / "model_governance" / "model_hypothesis_links.db"
            ),
        )


def test_record_denied_without_validation_envelopes(tmp_path) -> None:
    links = _links(tmp_path)
    registry = AlphaClosureRegistry(
        tmp_path / "data" / "model_governance" / "alpha_closure.db"
    )
    args = _closure_args()
    args["validation_envelopes"] = {}
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_alpha_closure(**args, registered_by="ops"),
            link_registry=links,
        )


def test_record_denied_without_promotion_receipt(tmp_path) -> None:
    links = _links(tmp_path)
    registry = AlphaClosureRegistry(
        tmp_path / "data" / "model_governance" / "alpha_closure.db"
    )
    args = _closure_args()
    args["promotion_receipt"] = ""
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_alpha_closure(**args, registered_by="ops"),
            link_registry=links,
        )


def test_full_chain_closure_recorded_and_status(tmp_path) -> None:
    links = _links(tmp_path)
    registry = AlphaClosureRegistry(
        tmp_path / "data" / "model_governance" / "alpha_closure.db"
    )
    closure = registry.record_closure(
        closure=build_alpha_closure(**_closure_args(), registered_by="ops"),
        link_registry=links,
    )
    assert closure.closure_id
    assert len(registry.history(HYP)) == 1
    assert registry.latest(HYP).promotion_stage == "dry_run"
    status = build_alpha_closure_status(registry, HYP)
    assert status.count == 1
    assert status.latest.model_id == MID
    assert status.latest.validation_envelopes["oos_ic"] == "e" * 64
    assert not hasattr(registry, "delete")


def test_cli_register_and_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    _links(tmp_path)
    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "alpha-closure",
            "register",
            "--hypothesis-id",
            HYP,
            "--model-id",
            MID,
            "--validation-envelopes",
            json.dumps({"oos_ic": "e" * 64, "governance_pass": "d" * 64}),
            "--promotion-stage",
            "dry_run",
            "--promotion-receipt",
            "p" * 64,
            "--research-evidence-fp",
            "r" * 64,
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["hypothesis_id"] == HYP
    db = data_dir / "model_governance" / "alpha_closure.db"
    assert db.exists()
    before = db.read_bytes()
    assert cli_main(["admin", "alpha-closure", "status", "--hypothesis-id", HYP, "--data-dir", str(data_dir), "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["count"] == 1
    assert db.read_bytes() == before  # status read-only
    assert not (Path("data") / "model_governance").exists()
