"""Sprint 29: multi-asset signal governance - cross-sectional snapshots."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.layer7_evolution.multi_asset_signal import (
    MultiAssetSignalRegistry,
    build_multi_asset_signal_snapshot,
)


def _registry(tmp_path: Path) -> MultiAssetSignalRegistry:
    return MultiAssetSignalRegistry(
        tmp_path / "data" / "model_governance" / "multi_asset_signal.db"
    )


def _snapshot_args() -> dict:
    return dict(
        universe=["BTC/USDT", "ETH/USDT"],
        per_symbol={
            "BTC/USDT": {"ob_ofi_1m": 0.5, "ob_cvd_slope_1m": -0.2},
            "ETH/USDT": {"ob_ofi_1m": -0.3, "ob_cvd_slope_1m": 0.4},
        },
        cross_sectional_ic={"ob_ofi_1m": "c" * 64},
        portfolio_version=3,
        config_fingerprint="cfg",
    )


def test_fingerprint_deterministic_and_sensitive() -> None:
    a = build_multi_asset_signal_snapshot(**_snapshot_args())
    b = build_multi_asset_signal_snapshot(**_snapshot_args())
    assert a.signal_fingerprint == b.signal_fingerprint
    args = _snapshot_args()
    args["per_symbol"] = {
        "BTC/USDT": {"ob_ofi_1m": 0.9, "ob_cvd_slope_1m": -0.2},
        "ETH/USDT": {"ob_ofi_1m": -0.3, "ob_cvd_slope_1m": 0.4},
    }
    changed = build_multi_asset_signal_snapshot(**args)
    assert changed.signal_fingerprint != a.signal_fingerprint


def test_empty_universe_fails_closed() -> None:
    with pytest.raises(ValueError):
        build_multi_asset_signal_snapshot(
            universe=[],
            per_symbol={},
            cross_sectional_ic={},
            portfolio_version=None,
            config_fingerprint="cfg",
        )


def test_symbol_without_data_excluded() -> None:
    snapshot = build_multi_asset_signal_snapshot(
        universe=["BTC/USDT", "ETH/USDT", "SOL/USDT"],
        per_symbol={
            "BTC/USDT": {"ob_ofi_1m": 0.5},
            "ETH/USDT": {"ob_ofi_1m": -0.3},
        },
        cross_sectional_ic={},
        portfolio_version=None,
        config_fingerprint="cfg",
    )
    assert snapshot.excluded_symbols == ("SOL/USDT",)


def test_registry_append_only_and_latest(tmp_path) -> None:
    registry = _registry(tmp_path)
    r1 = registry.record_snapshot(build_multi_asset_signal_snapshot(**_snapshot_args()))
    args = _snapshot_args()
    args["config_fingerprint"] = "cfg2"
    r2 = registry.record_snapshot(build_multi_asset_signal_snapshot(**args))
    assert r1.version == 1
    assert r2.version == 2
    assert len(registry.history()) == 2
    assert registry.latest().config_fingerprint == "cfg2"
    assert not hasattr(registry, "delete")


def test_cli_snapshot_and_status(tmp_path, capsys) -> None:
    from sigforge.cli.main import main as cli_main

    data_dir = tmp_path / "data"
    rc = cli_main(
        [
            "admin",
            "multi-asset-signal",
            "snapshot",
            "--universe",
            json.dumps(["BTC/USDT", "ETH/USDT"]),
            "--per-symbol",
            json.dumps(
                {
                    "BTC/USDT": {"ob_ofi_1m": 0.5},
                    "ETH/USDT": {"ob_ofi_1m": -0.3},
                }
            ),
            "--cross-sectional-ic",
            json.dumps({"ob_ofi_1m": "c" * 64}),
            "--portfolio-version",
            "3",
            "--config-fingerprint",
            "cfg",
            "--data-dir",
            str(data_dir),
            "--json",
        ]
    )
    assert rc == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["version"] == 1
    db = data_dir / "model_governance" / "multi_asset_signal.db"
    assert db.exists()
    before = db.read_bytes()
    assert cli_main(["admin", "multi-asset-signal", "status", "--data-dir", str(data_dir), "--json"]) == 0
    status = json.loads(capsys.readouterr().out)
    assert status["latest"]["version"] == 1
    assert db.read_bytes() == before  # status read-only
    assert not (Path("data") / "model_governance").exists()
