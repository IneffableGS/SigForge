"""F-6 serve-trading exit-code contract tests.

Pins the stable contract values and verifies each ``serve-trading`` failure
class maps to the intended exit code so NSSM ``AppExit`` can distinguish
fail-closed refusals (no restart loop) from unexpected crashes (restart).
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from sigforge.cli.analysis import _serve_trading_impl, cmd_serve_trading
from sigforge.contracts.exit_codes import ExitCode


def _args(**overrides) -> SimpleNamespace:
    base = dict(
        env="demo",
        mode=None,
        config_dir="config/soak_testnet",
        data_dir="data/exitcode_test",
        host="127.0.0.1",
        port=8000,
        watch=False,
        confirm_live=False,
    )
    base.update(overrides)
    return SimpleNamespace(**base)


class _GrantLock:
    def __init__(self, *args, **kwargs) -> None:
        pass

    def acquire(self) -> bool:
        return True

    def holder(self):
        return None

    def release(self) -> None:
        pass


class _DenyLock:
    def __init__(self, *args, **kwargs) -> None:
        pass

    def acquire(self) -> bool:
        return False

    def holder(self):
        return {"pid": 1234}


def _grant_lock(monkeypatch) -> None:
    monkeypatch.setattr(
        "sigforge.runtime.single_instance.SingleInstanceLock", _GrantLock
    )


def _deny_lock(monkeypatch) -> None:
    monkeypatch.setattr(
        "sigforge.runtime.single_instance.SingleInstanceLock", _DenyLock
    )


# --- contract stability ---


def test_contract_values_stable() -> None:
    assert int(ExitCode.OK) == 0
    assert int(ExitCode.UNEXPECTED_CRASH) == 1
    assert int(ExitCode.SAFETY_BLOCK) == 2
    assert int(ExitCode.CONFIG_ERROR) == 3


# --- serve-trading exit mapping ---


def test_env_resolution_failure_is_config_error() -> None:
    # neither --env nor --mode -> fail-closed CONFIG_ERROR
    assert cmd_serve_trading(_args(env=None, mode=None)) == int(
        ExitCode.CONFIG_ERROR
    )


def test_env_testnet_is_config_error() -> None:
    # S2: classic testnet is retired -> deprecation fail-closed CONFIG_ERROR.
    assert cmd_serve_trading(_args(env="testnet")) == int(
        ExitCode.CONFIG_ERROR
    )


def test_config_validation_failure_is_config_error() -> None:
    # analysis profile cannot host the trading runtime
    assert cmd_serve_trading(_args(config_dir="config")) == int(
        ExitCode.CONFIG_ERROR
    )


def test_single_instance_refusal_is_safety_block(monkeypatch) -> None:
    _deny_lock(monkeypatch)
    assert cmd_serve_trading(_args()) == int(ExitCode.SAFETY_BLOCK)


def test_live_preflight_blocked_is_safety_block(monkeypatch) -> None:
    _grant_lock(monkeypatch)

    def _failed_preflight(**kwargs) -> SimpleNamespace:
        return SimpleNamespace(passed=False)

    def _render(result) -> list[str]:
        return ["blocked"]

    monkeypatch.setattr(
        "sigforge.application.live_preflight.run_live_preflight",
        _failed_preflight,
    )
    monkeypatch.setattr(
        "sigforge.application.live_preflight.render_preflight", _render
    )
    assert cmd_serve_trading(_args(env="mainnet")) == int(
        ExitCode.SAFETY_BLOCK
    )


def test_unexpected_crash_is_crash_code(monkeypatch) -> None:
    _grant_lock(monkeypatch)

    def _boom(*args, **kwargs):
        raise RuntimeError("boom")

    monkeypatch.setattr("sigforge.cli.analysis._serve_trading_impl", _boom)
    assert cmd_serve_trading(_args()) == int(ExitCode.UNEXPECTED_CRASH)


def test_clean_exit_is_ok(monkeypatch) -> None:
    _grant_lock(monkeypatch)
    monkeypatch.setattr(
        "sigforge.cli.analysis._serve_trading_impl", lambda *a, **k: 0
    )
    assert cmd_serve_trading(_args()) == int(ExitCode.OK)


def test_impl_missing_uvicorn_is_config_error(monkeypatch) -> None:
    real_import = __import__

    def _fake_import(name, *args, **kwargs):
        if name == "uvicorn":
            raise ImportError("no uvicorn")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr("builtins.__import__", _fake_import)
    assert _serve_trading_impl(
        _args(), SimpleNamespace(value="testnet")
    ) == int(ExitCode.CONFIG_ERROR)


def test_impl_build_failure_is_config_error(monkeypatch) -> None:
    import sigforge.api.app  # noqa: F401  (cache module import side effects)

    def _boom(*args, **kwargs):
        raise RuntimeError("build failed")

    monkeypatch.setattr(
        "sigforge.application.factory.build_app", _boom
    )
    assert _serve_trading_impl(
        _args(), SimpleNamespace(value="testnet")
    ) == int(ExitCode.CONFIG_ERROR)


# --- NSSM mapping (script-level; real config dump verified separately) ---


def test_install_script_contains_exit_code_mapping() -> None:
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    text = (root / "scripts" / "ops" / "install_service.ps1").read_text(
        encoding="utf-8"
    )
    for line in (
        "nssm set $ServiceName AppExit Default Restart",
        "nssm set $ServiceName AppExit 0 Exit",
        "nssm set $ServiceName AppExit 1 Restart",
        "nssm set $ServiceName AppExit 2 Exit",
        "nssm set $ServiceName AppExit 3 Exit",
    ):
        assert line in text
