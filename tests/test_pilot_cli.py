"""CLI behavior: offline commands work; real-capable commands fail closed."""

from __future__ import annotations

import argparse

from sigforge.cli.pilot import (
    PILOT_REAL_EXECUTION_ENABLED,
    cmd_plan,
    cmd_readiness,
    cmd_request,
    cmd_status,
    cmd_stop,
    register_parsers,
)


def _args(command: str, **overrides) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="sig-forge")
    sub = parser.add_subparsers(dest="command")
    register_parsers(sub)
    base = ["pilot", command, "--json"]
    return parser.parse_args(base)


def test_software_gate_disables_real_execution():
    assert PILOT_REAL_EXECUTION_ENABLED is False


def test_request_demo_fails_closed_without_api(tmp_path, capsys):
    args = _args("request", phase="demo")
    args.phase = "demo"
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "disabled in this build" in out


def test_request_mainnet_fails_closed_with_consent_flag(tmp_path, capsys):
    args = _args("request")
    args.phase = "mainnet50"
    args.consent_real = True
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "disabled in this build" in out


def test_readiness_paper_offline(tmp_path, capsys):
    args = _args("readiness")
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path / "data")
    args.phase = "paper"
    assert cmd_readiness(args) == 0
    assert '"passed": true' in capsys.readouterr().out


def test_plan_paper_offline(tmp_path, capsys):
    args = _args("plan")
    args.phase = "paper"
    args.symbol = None
    args.side = None
    args.notional = None
    args.equity = None
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path / "data")
    assert cmd_plan(args) == 0
    out = capsys.readouterr().out
    assert "intent_id" in out
    assert "no order and no API call" in out


def test_status_and_stop_offline(tmp_path, capsys):
    args = _args("status")
    args.data_dir = str(tmp_path)
    assert cmd_status(args) == 0
    args2 = _args("stop")
    args2.data_dir = str(tmp_path)
    args2.reason = "cli test stop"
    assert cmd_stop(args2) == 0
    out = capsys.readouterr().out
    assert "pilot_stopped" in out

