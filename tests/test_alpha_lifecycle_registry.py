"""Wave H1: alpha lifecycle registry (alpha_ref identity + append-only events)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
    AlphaLifecycleRegistry,
    AlphaRecord,
)


def _registry(tmp_path: Path) -> AlphaLifecycleRegistry:
    return AlphaLifecycleRegistry(
        tmp_path / "data" / "model_governance" / "alpha_registry.db"
    )


def test_register_requires_identity_and_evidence(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError):
        registry.register(
            alpha_ref="",
            hypothesis_id="H01",
            model_id="",
            source="orderbook",
            evidence_fingerprints={"factor_ic": "e" * 64},
        )
    with pytest.raises(ValueError):
        registry.register(
            alpha_ref="ob_1",
            hypothesis_id="",
            model_id="",
            source="orderbook",
            evidence_fingerprints={},
        )


def test_register_append_only_and_effective_state(tmp_path) -> None:
    registry = _registry(tmp_path)
    rec = registry.register(
        alpha_ref="ob_1",
        hypothesis_id="H01",
        model_id="model_a",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    assert rec.alpha_ref == "ob_1"
    assert registry.effective_state("ob_1") == "research"
    assert len(registry.history("ob_1")) == 1
    assert not hasattr(registry, "delete")


def test_events_advance_effective_state(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.register(
        alpha_ref="ob_1",
        hypothesis_id="H01",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    registry.append_event(
        alpha_ref="ob_1",
        from_state="research",
        to_state="shadow",
        reason="first shadow",
        operator="ops",
        human_approved=False,
    )
    assert registry.effective_state("ob_1") == "shadow"
    assert len(registry.history_events("ob_1")) == 1


def test_status_read_only(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.register(
        alpha_ref="ob_1",
        hypothesis_id="H01",
        source="orderbook",
        evidence_fingerprints={"factor_ic": "e" * 64},
    )
    db = registry._path  # noqa: SLF001
    before = db.read_bytes()
    status = registry.status("ob_1")
    assert status["state"] == "research"
    assert status["alpha_ref"] == "ob_1"
    assert db.read_bytes() == before


def test_cli_register_and_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "alpha-registry",
            "register",
            "--alpha-ref",
            "ob_1",
            "--hypothesis-id",
            "H01",
            "--model-id",
            "model_a",
            "--source",
            "orderbook",
            "--evidence",
            '{"factor_ic": "' + "e" * 64 + '"}',
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["alpha_ref"] == "ob_1"
    db = data_dir / "model_governance" / "alpha_registry.db"
    assert db.exists()
    before = db.read_bytes()
    assert cli_main(["admin", "alpha-registry", "status", "--alpha-ref", "ob_1", "--data-dir", str(data_dir), "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["state"] == "research"
    assert db.read_bytes() == before  # status read-only
    assert not (Path("data") / "model_governance").exists()
