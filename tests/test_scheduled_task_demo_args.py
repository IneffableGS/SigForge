"""S3: soak/ops scripts are demo-ized (retire classic testnet migration)."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _text(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_daily_check_recovery_cmd_uses_demo_mode() -> None:
    text = _text("scripts/ops/daily_check.py")
    assert '"--mode"' in text
    assert '"demo"' in text


def test_ops_paths_data_dir_targets_v2_demo() -> None:
    text = _text("tools/ops/paths.py")
    assert 'DATA_DIR = ROOT / "data" / "soak_testnet_v2"' in text


def test_restart_drill_uses_demo_build() -> None:
    text = _text("scripts/ops/restart_drill.py")
    assert "build_demo_app" in text
    assert "build_testnet_app(" not in text


def test_native_soak_trade_uses_demo_build_and_v2_data() -> None:
    text = _text("scripts/native_soak_trade.py")
    assert "build_demo_app" in text
    assert 'SOAK_DATA = ROOT / "data" / "soak_testnet_v2"' in text
    assert "build_testnet_app(" not in text


def test_p0_validate_default_env_demo() -> None:
    text = _text("scripts/p0_validate_testnet.py")
    assert 'default="demo"' in text


def test_run_ps1_log_dirs_target_v2() -> None:
    for rel in (
        "scripts/ops/run_daily.ps1",
        "scripts/ops/run_daily_watchdog.ps1",
        "scripts/ops/run_restart_drill.ps1",
    ):
        assert 'data\\soak_testnet_v2\\ops' in _text(rel), rel


def test_runtime_watchdog_registration_defaults_v2() -> None:
    text = _text("scripts/ops/register_runtime_watchdog_task.ps1")
    assert 'DataDir = "data/soak_testnet_v2"' in text


def test_install_service_default_env_demo() -> None:
    text = _text("scripts/ops/install_service.ps1")
    assert '$Env = "demo"' in text
