"""CLI behavior: offline commands work; real-capable commands fail closed."""

from __future__ import annotations

import argparse

from sigforge.cli.pilot import (
    PILOT_REAL_EXECUTION_ENABLED,
    cmd_plan,
    cmd_readiness,
    cmd_request,
    cmd_runtime_truth,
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


def test_enablement_switch_demo_only_human_approved():
    # P2 Demo: human-approved in the 2026-08-22 P2 Demo Enablement Wave.
    assert PILOT_REAL_EXECUTION_ENABLED["demo"] is True
    # Mainnet phases stay disabled; the switch is never default-on.
    assert PILOT_REAL_EXECUTION_ENABLED["mainnet50"] is False
    assert PILOT_REAL_EXECUTION_ENABLED["mainnet200"] is False
    assert PILOT_REAL_EXECUTION_ENABLED["paper"] is False


def test_request_demo_requires_consent(tmp_path, capsys):
    args = _args("request", phase="demo")
    args.phase = "demo"
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "--consent-real" in out


def test_request_mainnet_not_enabled(tmp_path, capsys):
    args = _args("request")
    args.phase = "mainnet50"
    args.consent_real = True
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "not enabled" in out


def test_request_demo_consent_missing_credentials_fails_closed(
    tmp_path, capsys, monkeypatch
):
    import sigforge.cli.pilot as pilot_cli

    # Hermetic: simulate an unavailable demo credential boundary. The real
    # boundary may resolve credentials through a provider/.env; this test
    # only verifies the fail-closed branch before any API call.
    def _raise(*_a, **_k):
        raise RuntimeError("BINANCE_DEMO_* not configured (simulated)")

    monkeypatch.setattr(pilot_cli, "_build_demo_runtime", _raise)
    args = _args("request")
    args.phase = "demo"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path / "demo")
    args.symbol = None
    args.side = None
    args.notional = None
    args.equity = None
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "aborted" in out  # no order, no API call


def test_runtime_truth_demo_missing_credentials_fails_closed(
    tmp_path, capsys, monkeypatch
):
    import sigforge.cli.pilot as pilot_cli

    def _raise(*_a, **_k):
        raise RuntimeError("BINANCE_DEMO_* not configured (simulated)")

    monkeypatch.setattr(pilot_cli, "_build_demo_runtime", _raise)
    args = _args("runtime-truth")
    args.phase = "demo"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path / "demo")
    code = cmd_runtime_truth(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "aborted" in out


def test_readiness_p2_injected_runtime_truth_passes_offline(
    tmp_path, capsys, monkeypatch
):
    import json

    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "presence-only")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "presence-only")
    evidence = tmp_path / "runtime_truth.json"
    evidence.write_text(
        json.dumps({"passed": True, "reconciliation_ok": True}),
        encoding="utf-8",
    )
    args = _args("readiness")
    args.phase = "demo"
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path / "data")
    args.runtime_truth = str(evidence)
    assert cmd_readiness(args) == 0
    out = capsys.readouterr().out
    assert '"passed": true' in out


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


def test_cli_paper_request_confirm_exit(tmp_path, capsys):
    """CLI paper flow across invocations (build_paper_app, no network)."""
    import json

    from sigforge.cli.pilot import cmd_confirm, cmd_exit, cmd_request

    data_dir = str(tmp_path / "cli_paper")

    req = _args("request")
    req.phase = "paper"
    req.config_dir = "config/pilot"
    req.data_dir = data_dir
    req.symbol = None
    req.side = None
    req.notional = None
    req.equity = None
    req.consent_real = False
    assert cmd_request(req) == 0
    out = capsys.readouterr().out
    approval_id = json.loads(out)["approval_id"]

    conf = _args("confirm")
    conf.phase = "paper"
    conf.config_dir = "config/pilot"
    conf.data_dir = data_dir
    conf.approval_id = approval_id
    conf.consent_real = False
    assert cmd_confirm(conf) == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["order_id"]
    assert payload["fill_price"] == "150.0"

    ex = _args("exit")
    ex.phase = "paper"
    ex.config_dir = "config/pilot"
    ex.data_dir = data_dir
    ex.symbol = None
    ex.reason = ""
    ex.consent_real = False
    assert cmd_exit(ex) == 0
    out = capsys.readouterr().out
    assert json.loads(out)["action"] == "closed"
