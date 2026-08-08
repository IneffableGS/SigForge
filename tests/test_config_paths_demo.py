"""P0-A: active soak config/data paths point to config/soak_demo + v2 data."""

from __future__ import annotations

import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_ops_paths_config_dir_points_to_soak_demo() -> None:
    import tools.ops.paths as paths

    assert paths.CONFIG_DIR == ROOT / "config" / "soak_demo"
    assert paths.CAPITAL_YAML == ROOT / "config" / "soak_demo" / "sigforge.yaml"


def test_ops_paths_data_dir_points_to_v2() -> None:
    import tools.ops.paths as paths

    assert paths.DATA_DIR == ROOT / "data" / "soak_testnet_v2"


def test_native_soak_trade_config_points_to_soak_demo() -> None:
    text = (ROOT / "scripts" / "native_soak_trade.py").read_text(encoding="utf-8")
    assert 'SOAK_CONFIG = ROOT / "config" / "soak_demo"' in text
    assert 'SOAK_DATA = ROOT / "data" / "soak_testnet_v2"' in text


def test_install_service_defaults_soak_demo() -> None:
    text = (ROOT / "scripts" / "ops" / "install_service.ps1").read_text(
        encoding="utf-8"
    )
    assert 'ConfigDir = "config/soak_demo"' in text
    assert 'DataDir = "data/soak_testnet_v2"' in text


def test_serve_trading_parser_defaults_soak_demo_paths() -> None:
    from sigforge.cli import analysis

    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command", required=True)
    analysis.register_parsers(sub)
    ns = parser.parse_args(["serve-trading"])
    assert ns.config_dir == "config/soak_demo"
    assert ns.data_dir == "data/soak_testnet_v2"


def test_demo_drill_scripts_use_soak_demo_config() -> None:
    for rel in (
        "scripts/ops/f1_demo_order_drill.py",
        "scripts/ops/f2b_demo_recovery_drill.py",
        "scripts/ops/f2c_demo_position_reconcile.py",
        "scripts/ops/soak_driver.py",
    ):
        assert 'config_dir="config/soak_demo"' in (
            ROOT / rel
        ).read_text(encoding="utf-8"), rel


def test_service_control_scripts_data_default_v2() -> None:
    for rel in (
        "scripts/ops/service_status.ps1",
        "scripts/ops/service_control.ps1",
        "scripts/ops/g3r_certification_verify.ps1",
    ):
        assert 'DataDir = "data/soak_testnet_v2"' in (
            ROOT / rel
        ).read_text(encoding="utf-8"), rel
