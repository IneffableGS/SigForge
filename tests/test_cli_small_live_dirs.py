"""CLI config/data dir isolation for trade / trade-confirm (small-live experiment)."""
from __future__ import annotations

import argparse
import asyncio

import pytest

from sigforge.cli import trade as trade_mod


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="sig-forge")
    trade_mod.register_parsers(parser.add_subparsers(dest="command", required=True))
    return parser


def _parse(argv: list[str]) -> argparse.Namespace:
    return _parser().parse_args(argv)


def test_trade_parser_defaults_config_data_dirs():
    ns = _parse(["trade", "BTC/USDT"])
    assert ns.config_dir == "config"
    assert ns.data_dir == "data"


def test_trade_parser_explicit_config_data_dirs():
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


def test_trade_confirm_parser_config_data_dirs():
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


def test_cmd_trade_passes_config_data_dirs(monkeypatch):
    captured: dict = {}

    def fake_build_app(mode, **kwargs):
        captured["mode"] = mode
        captured.update(kwargs)
        raise AssertionError("build_app called")

    import sigforge.application.factory as factory_mod

    monkeypatch.setattr(factory_mod, "build_app", fake_build_app)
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


def test_cmd_trade_defaults_config_data_dirs(monkeypatch):
    captured: dict = {}

    def fake_build_app(mode, **kwargs):
        captured["mode"] = mode
        captured.update(kwargs)
        raise AssertionError("build_app called")

    import sigforge.application.factory as factory_mod

    monkeypatch.setattr(factory_mod, "build_app", fake_build_app)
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


def test_cmd_trade_confirm_passes_config_data_dirs(monkeypatch):
    captured: dict = {}

    def fake_build_app(mode, **kwargs):
        captured["mode"] = mode
        captured.update(kwargs)
        raise AssertionError("build_app called")

    import sigforge.application.factory as factory_mod

    monkeypatch.setattr(factory_mod, "build_app", fake_build_app)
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
