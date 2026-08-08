"""S2: CLI testnet retirement semantics (serve-trading + admin defaults)."""

from __future__ import annotations

import argparse
from types import SimpleNamespace

import pytest

from sigforge.core.config.binance_env import (
    BinanceEnvironment,
    DeprecatedTestnetError,
)


def _resolve(env, mode):
    from sigforge.cli.analysis import resolve_serve_trading_environment

    return resolve_serve_trading_environment(env=env, mode=mode)


def test_serve_trading_env_testnet_raises_deprecated() -> None:
    with pytest.raises(DeprecatedTestnetError):
        _resolve(env="testnet", mode=None)


def test_serve_trading_mode_testnet_raises_deprecated() -> None:
    with pytest.raises(DeprecatedTestnetError):
        _resolve(env=None, mode="testnet")


def test_serve_trading_demo_and_mainnet_still_resolve() -> None:
    assert _resolve(env="demo", mode=None) is BinanceEnvironment.DEMO
    assert _resolve(env="mainnet", mode="live") is BinanceEnvironment.MAINNET


def test_cmd_serve_trading_env_testnet_returns_config_error(tmp_path) -> None:
    from sigforge.cli.analysis import cmd_serve_trading
    from sigforge.contracts.exit_codes import ExitCode

    args = SimpleNamespace(
        env="testnet",
        mode=None,
        config_dir="config/soak_testnet",
        data_dir=str(tmp_path / "data"),
        host="127.0.0.1",
        port=8001,
        watch=False,
        confirm_live=False,
    )
    assert cmd_serve_trading(args) == int(ExitCode.CONFIG_ERROR)


def _parse_admin(argv: list[str]) -> argparse.Namespace:
    from sigforge.cli import admin

    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command", required=True)
    admin_group = sub.add_parser("admin")
    admin_sub = admin_group.add_subparsers(dest="admin_command", required=True)
    admin.register_admin_parsers(admin_sub)
    return parser.parse_args(["admin"] + argv)


def test_ledger_reconcile_parser_defaults_demo() -> None:
    assert _parse_admin(["ledger-reconcile"]).mode == "demo"


def test_flatten_parser_defaults_demo() -> None:
    assert _parse_admin(["flatten"]).mode == "demo"


def test_admin_testnet_modes_are_deprecated_choices() -> None:
    assert _parse_admin(["ledger-reconcile", "--mode", "testnet"]).mode == "testnet"
    assert _parse_admin(["flatten", "--mode", "testnet"]).mode == "testnet"


def test_doctor_defaults_env_demo() -> None:
    ns = _parse_admin(["doctor"])
    assert getattr(ns, "env", "demo") == "demo"


def test_cmd_ledger_reconcile_mode_testnet_returns_deprecation(
    tmp_path, monkeypatch
) -> None:
    from sigforge.cli.admin_ledger_reconcile import cmd_ledger_reconcile

    def _boom(*args, **kwargs):
        raise AssertionError("legacy testnet build must not run")

    monkeypatch.setattr("sigforge.application.factory.build_app", _boom)
    args = SimpleNamespace(
        mode="testnet",
        config_dir=str(tmp_path),
        data_dir=str(tmp_path),
        intent_id=None,
        symbol=None,
        json=False,
    )
    assert cmd_ledger_reconcile(args) == 3
