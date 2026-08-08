"""S2: native-recovery demo routing + testnet deprecation (retire migration)."""

from __future__ import annotations

import argparse
from types import SimpleNamespace

from sigforge.cli.admin_native_recovery import run_native_recovery


def _parse_admin(argv: list[str]) -> argparse.Namespace:
    from sigforge.cli import admin

    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command", required=True)
    admin_group = sub.add_parser("admin")
    admin_sub = admin_group.add_subparsers(dest="admin_command", required=True)
    admin.register_admin_parsers(admin_sub)
    return parser.parse_args(["admin"] + argv)


def test_native_recovery_parser_defaults_demo() -> None:
    ns = _parse_admin(["native-recovery"])
    assert ns.mode == "demo"


def test_native_recovery_parser_accepts_testnet_deprecated_choice() -> None:
    ns = _parse_admin(["native-recovery", "--mode", "testnet"])
    assert ns.mode == "testnet"


def test_build_demo_app_delegates_with_demo_environment(monkeypatch) -> None:
    from sigforge.application import factory
    from sigforge.core.config.binance_env import BinanceEnvironment

    captured: dict = {}

    def _fake_testnet_app(**kwargs):
        captured.update(kwargs)
        return object()

    monkeypatch.setattr(factory, "build_testnet_app", _fake_testnet_app)
    factory.build_demo_app(
        config_dir="config/soak_testnet",
        data_dir="data/tmp_demo",
        with_execution=True,
    )
    assert captured["environment"] is BinanceEnvironment.DEMO
    assert captured["config_dir"] == "config/soak_testnet"
    assert captured["data_dir"] == "data/tmp_demo"
    assert captured["with_execution"] is True


def test_run_native_recovery_demo_routes_to_demo_build(tmp_path, monkeypatch) -> None:
    captured: dict = {}

    class _FakeApp:
        mode = "testnet"
        settings = SimpleNamespace(
            execution=SimpleNamespace(
                backend="native",
                recovery_v0=True,
                oms_lifecycle_v0=True,
                fill_immutable_v0=True,
                native_alpha_projection_v0=True,
            ),
            symbols=["BTC/USDT"],
        )
        pipeline = None

    def _fake_demo(**kwargs):
        captured.update(kwargs)
        return _FakeApp()

    monkeypatch.setattr(
        "sigforge.application.factory.build_demo_app", _fake_demo
    )
    code, report = run_native_recovery(
        config_dir=tmp_path,
        data_dir=tmp_path,
        mode="demo",
    )
    assert captured.get("config_dir") == tmp_path
    assert code == 1
    assert report["reason"] == "no_execution_pipeline"
    assert report["environment"] == "demo"


def test_run_native_recovery_mode_testnet_returns_deprecation(
    tmp_path, monkeypatch
) -> None:
    def _boom(*args, **kwargs):
        raise AssertionError("legacy testnet build must not run")

    monkeypatch.setattr("sigforge.application.factory.build_testnet_app", _boom)
    monkeypatch.setattr("sigforge.application.factory.build_demo_app", _boom)
    monkeypatch.setattr("sigforge.application.factory.build_live_app", _boom)

    code, report = run_native_recovery(
        config_dir=tmp_path,
        data_dir=tmp_path,
        mode="testnet",
    )
    assert code == 3
    assert report["verdict"] == "ERROR"
    assert report["reason"] == "deprecated_testnet"
    assert "--env demo" in str(report.get("error", ""))
