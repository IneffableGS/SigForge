"""Sprint 26: alpha signal generation governance ledger."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.alpha.generation import (
    AlphaGenerationRegistry,
    build_alpha_generation_run,
    build_alpha_generation_status,
)


def _registry(tmp_path: Path) -> AlphaGenerationRegistry:
    return AlphaGenerationRegistry(
        tmp_path / "data" / "model_governance" / "alpha_generation.db"
    )


def _run_args() -> dict:
    return dict(
        generator="orderbook",
        config_fingerprint="cfg1",
        symbol="BTC/USDT",
        horizon=6,
        factor_ids=["ob_ofi_1m", "ob_cvd_slope_1m"],
        signal_count=2,
        drafts=["H01"],
        data_provenance={"bars": 100, "first_ts": "2026-08-01", "last_ts": "2026-08-10"},
    )


def test_build_run_deterministic_receipt() -> None:
    a = build_alpha_generation_run(
        **_run_args(),
        registered_by="ops",
        created_at="2026-01-01T00:00:00+00:00",
    )
    b = build_alpha_generation_run(
        **_run_args(),
        registered_by="ops",
        created_at="2026-08-10T00:00:00+00:00",
    )
    assert a.receipt_hash == b.receipt_hash
    assert len(a.receipt_hash) == 64


def test_record_denied_without_required_fields(tmp_path) -> None:
    registry = _registry(tmp_path)
    args = _run_args()
    args["generator"] = ""
    with pytest.raises(ValueError):
        registry.record_run(
            run=build_alpha_generation_run(**args, registered_by="ops")
        )
    args = _run_args()
    args["config_fingerprint"] = ""
    with pytest.raises(ValueError):
        registry.record_run(
            run=build_alpha_generation_run(**args, registered_by="ops")
        )


def test_registry_append_only_and_latest(tmp_path) -> None:
    registry = _registry(tmp_path)
    r1 = registry.record_run(
        run=build_alpha_generation_run(**_run_args(), registered_by="ops")
    )
    args = _run_args()
    args["config_fingerprint"] = "cfg2"
    r2 = registry.record_run(
        run=build_alpha_generation_run(**args, registered_by="ops")
    )
    assert len(registry.history()) == 2
    latest = registry.latest()
    assert latest is not None
    assert latest.config_fingerprint == "cfg2"
    assert r1.receipt_hash != r2.receipt_hash
    assert not hasattr(registry, "delete")


def test_status_read_only(tmp_path) -> None:
    registry = _registry(tmp_path)
    registry.record_run(
        run=build_alpha_generation_run(**_run_args(), registered_by="ops")
    )
    db = registry._path  # noqa: SLF001
    before = db.read_bytes()
    status = build_alpha_generation_status(registry)
    assert status.count == 1
    assert status.latest.signal_count == 2
    assert db.read_bytes() == before


def test_cli_run_and_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "alpha-generation",
            "run",
            "--generator",
            "orderbook",
            "--config-fingerprint",
            "cfg1",
            "--symbol",
            "BTC/USDT",
            "--horizon",
            "6",
            "--factor-ids",
            "ob_ofi_1m,ob_cvd_slope_1m",
            "--signal-count",
            "2",
            "--drafts-json",
            json.dumps(["H01"]),
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["signal_count"] == 2
    db = data_dir / "model_governance" / "alpha_generation.db"
    assert db.exists()
    before = db.read_bytes()
    assert cli_main(["admin", "alpha-generation", "status", "--data-dir", str(data_dir), "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["count"] == 1
    assert db.read_bytes() == before  # status read-only
    assert not (Path("data") / "model_governance").exists()
