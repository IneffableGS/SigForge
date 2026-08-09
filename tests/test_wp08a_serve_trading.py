"""WP-08A: trading runtime entry (serve-trading) + NSSM service hardening.

serve-trading must:
  * require a trading profile (analysis profile fail-closed);
  * enable the execution runtime explicitly;
  * NOT add a strategy loop / automatic TradeIntent;
  * keep `sig-forge serve` (observation runtime) semantics unchanged;
  * be what the NSSM trading service installs.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from sigforge.cli.analysis import _serve_trading_validate

ROOT = Path(__file__).resolve().parents[1]


def test_validate_rejects_analysis_profile() -> None:
    err = _serve_trading_validate("config", "testnet")
    assert err is not None
    assert "trading profile" in err


def test_validate_accepts_soak_trading_profile() -> None:
    assert _serve_trading_validate("config/soak_demo", "testnet") is None


def test_validate_rejects_observation_mode() -> None:
    err = _serve_trading_validate("config/soak_demo", "paper")
    assert err is not None
    assert "mainnet" in err and "demo" in err and "testnet" in err


def test_validate_rejects_missing_config_dir(tmp_path) -> None:
    err = _serve_trading_validate(str(tmp_path / "nope"), "testnet")
    assert err is not None


def test_cli_serve_trading_rejects_analysis_profile() -> None:
    proc = subprocess.run(
        [
            sys.executable,
            "-m",
            "sigforge.cli.main",
            "serve-trading",
            "--env",
            "demo",
            "--config-dir",
            "config",
        ],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=str(ROOT),
    )
    joined = (proc.stdout or "") + (proc.stderr or "")
    # F-6 exit-code contract: config/profile validation failure = CONFIG_ERROR(3).
    assert proc.returncode == 3, joined
    assert "trading profile" in joined


def test_build_service_command_uses_trading_entry() -> None:
    from sigforge.runtime.service import build_service_command

    cmd = build_service_command(
        repo_root=Path("D:/SigForge"),
        venv_python=Path("D:/SigForge/.venv/Scripts/python.exe"),
        config_dir="config/soak_demo",
        data_dir="data/soak_testnet_v2",
    )
    args = cmd["args"]
    assert "serve-trading" in args
    assert "--env" in args
    assert "demo" in args
    assert "serve" not in args  # observation entry must not be the trading service
    assert "--config-dir" in args and "config/soak_demo" in args
    assert "--data-dir" in args and "data/soak_testnet_v2" in args


@pytest.mark.windows_only
def test_install_service_script_dry_run_uses_trading_entry() -> None:
    out = subprocess.run(
        [
            "powershell",
            "-NoProfile",
            "-ExecutionPolicy",
            "Bypass",
            "-File",
            "scripts/ops/install_service.ps1",
            "-WhatIf",
        ],
        capture_output=True,
        text=True,
        timeout=120,
        cwd=str(ROOT),
    )
    joined = (out.stdout or "") + (out.stderr or "")
    assert out.returncode == 0, joined
    assert "[DRY-RUN]" in joined
    assert "serve-trading" in joined
    assert "--env" in joined


def test_serve_trading_app_has_execution_runtime(tmp_path, monkeypatch) -> None:
    """S1: serve-trading without an explicit environment is retired.

    The legacy build_app("testnet", environment=None) path would construct the
    classic testnet exchange; it must fail closed. /health runtime coverage
    for explicit demo environments is retained by test_health_binance_env /
    test_wp08b_runtime_recovery.
    """
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import DeprecatedTestnetError

    with pytest.raises(DeprecatedTestnetError):
        build_app(
            "testnet",
            config_dir="config/soak_demo",
            data_dir=str(tmp_path / "data"),
            with_execution=True,
        )
