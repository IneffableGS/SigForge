"""CLI config/data dir isolation for trade / trade-confirm (small-live plan Task 1)."""

from __future__ import annotations

import argparse
import asyncio

import pytest

from sigforge.cli import trade as trade_mod


def _make_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command", required=True)
    trade_mod.register_parsers(sub)
    return parser


def _parse(argv: list[str]) -> argparse.Namespace:
    parser = _make_parser()
    return parser.parse_args(argv)


def test_trade_parser_defaults_config_data_dirs() -> None:
    ns = _parse(["trade", "BTC/USDT"])
    assert ns.config_dir == "config"
    assert ns.data_dir == "data"


def test_trade_parser_explicit_config_data_dirs() -> None:
    ns = _parse(
        [
            "trade",
            "BTC/USDT",
            "--config-dir",
            "config/small_live",
            "--data-dir",
            "data/small_live",
        ],
    )
    assert ns.config_dir == "config/small_live"
    assert ns.data_dir == "data/small_live"


def test_trade_confirm_parser_config_data_dirs() -> None:
    ns = _parse(
        [
            "trade-confirm",
            "appr-abc",
            "--config-dir",
            "config/small_live",
            "--data-dir",
            "data/small_live",
        ],
    )
    assert ns.config_dir == "config/small_live"
    assert ns.data_dir == "data/small_live"


def _capture_build_app(monkeypatch, captured: dict) -> None:
    import sigforge.application.factory as factory_mod

    def fake_build_app(mode, **kwargs):
        captured["mode"] = mode
        captured.update(kwargs)
        raise AssertionError("build_app called")

    monkeypatch.setattr(factory_mod, "build_app", fake_build_app)


def test_cmd_trade_passes_config_data_dirs(monkeypatch) -> None:
    captured: dict = {}
    _capture_build_app(monkeypatch, captured)
    ns = argparse.Namespace(
        symbol="BTC/USDT",
        shadow_dry_run=False,
        testnet=False,
        live=True,
        confirm=False,
        dry_run=False,
        json=False,
        profile="live_credible",
        config_dir="config/small_live",
        data_dir="data/small_live",
    )
    with pytest.raises(AssertionError):
        asyncio.run(trade_mod.cmd_trade(ns))
    assert captured["mode"] == "live"
    assert captured["config_dir"] == "config/small_live"
    assert captured["data_dir"] == "data/small_live"


def test_cmd_trade_defaults_config_data_dirs(monkeypatch) -> None:
    captured: dict = {}
    _capture_build_app(monkeypatch, captured)
    ns = argparse.Namespace(
        symbol="BTC/USDT",
        shadow_dry_run=False,
        testnet=False,
        live=False,
        confirm=False,
        dry_run=False,
        json=False,
        profile="live_credible",
    )
    with pytest.raises(AssertionError):
        asyncio.run(trade_mod.cmd_trade(ns))
    assert captured["mode"] == "paper"
    assert captured["config_dir"] == "config"
    assert captured["data_dir"] == "data"


def test_cmd_trade_confirm_passes_config_data_dirs(monkeypatch) -> None:
    captured: dict = {}
    _capture_build_app(monkeypatch, captured)
    ns = argparse.Namespace(
        approval_id="appr-abc",
        shadow_dry_run=False,
        testnet=False,
        live=True,
        json=False,
        config_dir="config/small_live",
        data_dir="data/small_live",
    )
    with pytest.raises(AssertionError):
        trade_mod.cmd_trade_confirm(ns)
    assert captured["mode"] == "live"
    assert captured["config_dir"] == "config/small_live"
    assert captured["data_dir"] == "data/small_live"


def test_cmd_trade_confirm_defaults_config_data_dirs(monkeypatch) -> None:
    captured: dict = {}
    _capture_build_app(monkeypatch, captured)
    ns = argparse.Namespace(
        approval_id="appr-abc",
        shadow_dry_run=False,
        testnet=False,
        live=False,
        json=False,
    )
    with pytest.raises(AssertionError):
        trade_mod.cmd_trade_confirm(ns)
    assert captured["mode"] == "paper"
    assert captured["config_dir"] == "config"
    assert captured["data_dir"] == "data"
