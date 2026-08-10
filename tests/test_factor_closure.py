"""Sprint 27: factor -> hypothesis -> signal closure (append-only)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.factor_closure import (
    FactorHypothesisSignalClosureRegistry,
    build_factor_hypothesis_closure,
)

FACTOR = "ob_ofi_1m"
HYP = "H01"


def _registry(tmp_path: Path) -> FactorHypothesisSignalClosureRegistry:
    return FactorHypothesisSignalClosureRegistry(
        tmp_path / "data" / "model_governance" / "factor_closure.db"
    )


def _closure_args() -> dict:
    return dict(
        factor_id=FACTOR,
        ic_envelope_fp="e" * 64,
        hypothesis_id=HYP,
        signal_spec="ofi_positive_short_horizon",
        model_id="",
    )


def test_build_closure_deterministic_fingerprint() -> None:
    a = build_factor_hypothesis_closure(
        **_closure_args(),
        registered_by="ops",
        created_at="2026-01-01T00:00:00+00:00",
    )
    b = build_factor_hypothesis_closure(
        **_closure_args(),
        registered_by="ops",
        created_at="2026-08-10T00:00:00+00:00",
    )
    assert a.closure_fingerprint == b.closure_fingerprint


def test_record_denied_when_hypothesis_missing(tmp_path) -> None:
    registry = _registry(tmp_path)
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_factor_hypothesis_closure(
                **_closure_args(), registered_by="ops"
            ),
            hypothesis_exists=lambda hid: False,
        )


def test_record_denied_without_ic_envelope(tmp_path) -> None:
    registry = _registry(tmp_path)
    args = _closure_args()
    args["ic_envelope_fp"] = ""
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_factor_hypothesis_closure(
                **args, registered_by="ops"
            ),
            hypothesis_exists=lambda hid: True,
        )


def test_record_denied_without_signal_spec(tmp_path) -> None:
    registry = _registry(tmp_path)
    args = _closure_args()
    args["signal_spec"] = ""
    with pytest.raises(ValueError):
        registry.record_closure(
            closure=build_factor_hypothesis_closure(
                **args, registered_by="ops"
            ),
            hypothesis_exists=lambda hid: True,
        )


def test_record_append_only_and_history(tmp_path) -> None:
    registry = _registry(tmp_path)
    c1 = registry.record_closure(
        closure=build_factor_hypothesis_closure(
            **_closure_args(), registered_by="ops"
        ),
        hypothesis_exists=lambda hid: True,
    )
    args = _closure_args()
    args["signal_spec"] = "ofi_negative_short_horizon"
    c2 = registry.record_closure(
        closure=build_factor_hypothesis_closure(
            **args, registered_by="ops"
        ),
        hypothesis_exists=lambda hid: True,
    )
    assert len(registry.history(HYP)) == 2
    assert registry.latest(HYP).signal_spec == "ofi_negative_short_horizon"
    assert c1.closure_fingerprint != c2.closure_fingerprint
    assert not hasattr(registry, "delete")


def test_cli_register_and_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    # unknown hypothesis -> fail-closed
    rc = cli_main(
        [
            "admin",
            "factor-closure",
            "register",
            "--factor-id",
            FACTOR,
            "--ic-envelope-fp",
            "e" * 64,
            "--hypothesis-id",
            "H999",
            "--signal-spec",
            "ofi_positive_short_horizon",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 1
    capsys.readouterr()
    # builtin H01 -> register succeeds
    rc = cli_main(
        [
            "admin",
            "factor-closure",
            "register",
            "--factor-id",
            FACTOR,
            "--ic-envelope-fp",
            "e" * 64,
            "--hypothesis-id",
            HYP,
            "--signal-spec",
            "ofi_positive_short_horizon",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["hypothesis_id"] == HYP
    db = data_dir / "model_governance" / "factor_closure.db"
    assert db.exists()
    before = db.read_bytes()
    assert cli_main(["admin", "factor-closure", "status", "--hypothesis-id", HYP, "--data-dir", str(data_dir), "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["count"] == 1
    assert db.read_bytes() == before  # status read-only
    assert not (Path("data") / "model_governance").exists()
