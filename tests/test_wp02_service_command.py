"""WP-02: Windows service command construction + NSSM script dry-run (no SCM)."""

from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.runtime.service import (
    SERVICE_NAME,
    build_service_command,
    build_nssm_install_args,
)


def test_build_service_command_uses_venv_python():
    cmd = build_service_command(
        repo_root=Path("D:/SigForge"),
        venv_python=Path("D:/SigForge/.venv/Scripts/python.exe"),
        config_dir="config/soak_testnet",
        data_dir="data/soak_testnet",
    )
    assert cmd["python"] == "D:/SigForge/.venv/Scripts/python.exe"
    assert "-m" in cmd["args"]
    assert "sigforge.cli.main" in cmd["args"]
    assert "serve-trading" in cmd["args"]
    assert "--mode" in cmd["args"] and "testnet" in cmd["args"]
    assert "--config-dir" in cmd["args"]
    assert "config/soak_testnet" in cmd["args"]
    assert "--data-dir" in cmd["args"]
    assert "data/soak_testnet" in cmd["args"]


def test_nssm_install_args_include_recovery_and_working_dir():
    args = build_nssm_install_args(
        service_name=SERVICE_NAME,
        python_path="D:/SigForge/.venv/Scripts/python.exe",
        args_list=["-m", "sigforge.cli", "serve", "--config-dir", "config/soak_testnet"],
        working_dir="D:/SigForge",
        stdout_log="D:/SigForge/data/logs/service_stdout.log",
        stderr_log="D:/SigForge/data/logs/service_stderr.log",
    )
    text = " ".join(args)
    assert "AppDirectory" in text and "D:/SigForge" in text
    assert "AppStdout" in text
    assert "AppStderr" in text
    assert "AppRestartDelay" in text
    assert "AppExit" in text and "Restart" in text
    assert "Start" in text and "SERVICE_AUTO_START" in text


def test_analysis_profile_rejected_for_service():
    with pytest.raises(ValueError, match="analysis"):
        build_nssm_install_args(
            service_name=SERVICE_NAME,
            python_path="D:/SigForge/.venv/Scripts/python.exe",
            args_list=["-m", "sigforge.cli", "serve", "--config-dir", "config"],
            working_dir="D:/SigForge",
        )
