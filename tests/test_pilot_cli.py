"""CLI behavior: offline commands work; real-capable commands fail closed."""

from __future__ import annotations

import argparse
from decimal import Decimal

from sigforge.pilot.context import PilotPhase

from sigforge.cli.pilot import (
    PILOT_REAL_EXECUTION_ENABLED,
    cmd_confirm,
    cmd_exit,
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


def test_enablement_switch_states():
    # P2 Demo + P3 Mainnet50 + P4 Mainnet200 request->approval capability:
    # human-approved 2026-08-22 (P4 Enablement Wave). Per-approval human
    # confirm still required; P4 execution never auto-promotes.
    assert PILOT_REAL_EXECUTION_ENABLED["demo"] is True
    assert PILOT_REAL_EXECUTION_ENABLED["mainnet50"] is True
    assert PILOT_REAL_EXECUTION_ENABLED["mainnet200"] is True
    assert PILOT_REAL_EXECUTION_ENABLED["paper"] is False


def test_request_demo_requires_consent(tmp_path, capsys):
    args = _args("request", phase="demo")
    args.phase = "demo"
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "--consent-real" in out


def test_request_mainnet_requires_consent(tmp_path, capsys):
    args = _args("request")
    args.phase = "mainnet50"
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "--consent-real" in out


def test_request_mainnet_consent_build_failure_fail_closed(
    tmp_path, capsys, monkeypatch
):
    import sigforge.cli.pilot as pilot_cli

    def _raise(*_a, **_k):
        raise RuntimeError("mainnet credentials unavailable (simulated)")

    monkeypatch.setattr(pilot_cli, "_build_mainnet_runtime", _raise)
    args = _args("request")
    args.phase = "mainnet50"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = None
    args.side = None
    args.notional = None
    args.equity = None
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "aborted" in out


def test_request_mainnet_fails_closed_on_pre_trade_safety_gate(
    tmp_path, capsys, monkeypatch
):
    """The full pre-trade safety gate must pass before an approval is created."""
    import sigforge.cli.pilot as pilot_cli

    class _FakeApp:
        settings = None
        pipeline = None
        repository = None
        mode = "live"
        data_dir = "pilot_data"
        config_dir = "config/pilot"

    class _FakeReport:
        passed = False
        checks = (
            type("C", (), {"name": "symbol_allowlist", "ok": False, "detail": "x"})(),
        )

    monkeypatch.setattr(pilot_cli, "_build_mainnet_runtime", lambda *_a, **_k: (_FakeApp(), object()))
    monkeypatch.setattr(
        pilot_cli,
        "_ensure_mainnet_runtime_truth_in_process",
        lambda *_a, **_k: {"passed": True},
    )
    monkeypatch.setattr(
        pilot_cli, "_run_pre_trade_gate", lambda *_a, **_k: _FakeReport()
    )
    args = _args("request")
    args.phase = "mainnet200"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = None
    args.side = None
    args.notional = None
    args.equity = None
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "pre-trade safety gate" in out


def test_pre_trade_gate_rejects_symbol_allowlist_drift(tmp_path):
    """Real gate: a settings symbol that drifts from the pilot config fails."""
    from sigforge.pilot.context import PilotConfig, PilotPhase
    from sigforge.pilot.readiness import PilotReadinessGate

    class _Settings:
        symbols = ["ETH/USDT"]  # drift from SOL/USDT pilot config
        execution = type("E", (), {"auto_confirm_modes": []})()
        alpha = type("A", (), {"ops_gate": type("G", (), {"force_open": False})()})()
        live_capital_min_usdt = 100
        live_capital_max_usdt = 200

    gate = PilotReadinessGate(config_dir="config/pilot", data_dir="x")
    report = gate.evaluate(
        PilotConfig.for_phase(PilotPhase.P4_MAINNET_200),
        settings=_Settings(),
    )
    assert report.passed is False
    assert any(c.name == "symbol_allowlist" and not c.ok for c in report.checks)


def test_request_mainnet_in_process_truth_failure_fail_closed(
    tmp_path, capsys, monkeypatch
):
    import sigforge.cli.pilot as pilot_cli

    monkeypatch.setattr(
        pilot_cli, "_build_mainnet_runtime", lambda *a, **k: (None, None)
    )

    def _fail(*_a, **_k):
        raise RuntimeError("in-process mainnet truth not verified")

    monkeypatch.setattr(pilot_cli, "_ensure_mainnet_runtime_truth_in_process", _fail)
    args = _args("request")
    args.phase = "mainnet50"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = None
    args.side = None
    args.notional = None
    args.equity = None
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "aborted" in out


def test_request_mainnet_in_process_truth_ready_creates_approval(
    tmp_path, capsys, monkeypatch
):
    import json

    import sigforge.cli.pilot as pilot_cli

    app, runtime = _fake_paper_runtime(tmp_path)
    monkeypatch.setattr(
        pilot_cli, "_build_mainnet_runtime", lambda *a, **k: (app, runtime)
    )
    monkeypatch.setattr(
        pilot_cli,
        "_ensure_mainnet_runtime_truth_in_process",
        lambda *a, **k: {"passed": True},
    )
    class _PassingReport:
        passed = True
        checks = ()

    monkeypatch.setattr(
        pilot_cli, "_run_pre_trade_gate", lambda *a, **k: _PassingReport()
    )
    args = _args("request")
    args.phase = "mainnet50"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = None
    args.side = None
    args.notional = Decimal("10")
    args.equity = Decimal("5000")
    assert cmd_request(args) == 0
    out = capsys.readouterr().out
    approval_id = json.loads(out)["approval_id"]
    assert approval_id.startswith("appr-")


def test_mainnet_in_process_runs_venue_readiness(monkeypatch):
    """Sanctioned live startup: truth AND venue readiness (hedge mode)."""
    import sigforge.application.trading_runtime as tr
    import sigforge.cli.pilot as pilot_cli

    calls: list[str] = []

    async def _truth(_app):
        calls.append("truth")

    async def _venue(_app):
        calls.append("venue")

    monkeypatch.setattr(tr, "ensure_live_startup_truth_and_risk", _truth)
    monkeypatch.setattr(tr, "ensure_live_venue_readiness", _venue)
    pilot_cli._ensure_mainnet_runtime_truth_in_process(None)
    assert calls == ["truth", "venue"]


def test_mainnet_in_process_venue_readiness_failure_fail_closed(
    tmp_path, capsys, monkeypatch
):
    import sigforge.application.trading_runtime as tr
    import sigforge.cli.pilot as pilot_cli

    async def _truth(_app):
        return None

    async def _venue(_app):
        raise RuntimeError("venue readiness failed (simulated)")

    monkeypatch.setattr(tr, "ensure_live_startup_truth_and_risk", _truth)
    monkeypatch.setattr(tr, "ensure_live_venue_readiness", _venue)
    monkeypatch.setattr(
        pilot_cli, "_build_mainnet_runtime", lambda *a, **k: (None, None)
    )
    args = _args("request")
    args.phase = "mainnet50"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = None
    args.side = None
    args.notional = None
    args.equity = None
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "aborted" in out


def test_cmd_exit_mainnet_runs_in_process_init_before_exit(
    tmp_path, capsys, monkeypatch
):
    """Hedge account exit must run sanctioned truth+venue readiness in-process."""
    from types import SimpleNamespace

    import sigforge.cli.pilot as pilot_cli

    calls: list[str] = []

    class _StubHarness:
        def __init__(self, *a, **k):
            self.config = SimpleNamespace(phase=SimpleNamespace(value="p3_mainnet_50"))

        def exit_replay(self, **k):
            calls.append("exit")
            return SimpleNamespace(
                accepted=True,
                action="closed",
                reason="",
                order=SimpleNamespace(close_execution_verified=True),
            )

    monkeypatch.setattr(
        pilot_cli, "_build_mainnet_runtime", lambda *a, **k: (object(), object())
    )
    monkeypatch.setattr(
        pilot_cli, "_mainnet_harness", lambda *a, **k: (_StubHarness(), "run-x")
    )
    monkeypatch.setattr(
        pilot_cli,
        "_ensure_mainnet_runtime_truth_in_process",
        lambda app: calls.append("init"),
    )
    args = _args("exit")
    args.phase = "mainnet50"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = "SOL/USDT"
    args.reason = ""
    assert cmd_exit(args) == 0
    assert calls[0] == "init"
    assert calls[1] == "exit"


def test_cmd_exit_mainnet_in_process_init_failure_fail_closed(
    tmp_path, capsys, monkeypatch
):
    import sigforge.cli.pilot as pilot_cli

    monkeypatch.setattr(
        pilot_cli, "_build_mainnet_runtime", lambda *a, **k: (object(), object())
    )

    def _fail(*_a, **_k):
        raise RuntimeError("in-process mainnet init failed (simulated)")

    monkeypatch.setattr(pilot_cli, "_ensure_mainnet_runtime_truth_in_process", _fail)
    args = _args("exit")
    args.phase = "mainnet50"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = "SOL/USDT"
    args.reason = ""
    code = cmd_exit(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "aborted" in out


def test_sanctioned_runtime_init_dispatches_by_mode(monkeypatch):
    """Unified init: demo->startup recovery; mainnet->truth+venue; paper no-op."""
    import sigforge.application.trading_runtime as tr
    import sigforge.cli.pilot as pilot_cli

    calls: list[str] = []

    def _recovery(_app, **k):
        calls.append("recovery")
        return {"phase": "ready", "truth_verified": True}

    async def _truth(_app):
        calls.append("truth")

    async def _venue(_app):
        calls.append("venue")

    monkeypatch.setattr(tr, "run_trading_startup_recovery", _recovery)
    monkeypatch.setattr(tr, "ensure_live_startup_truth_and_risk", _truth)
    monkeypatch.setattr(tr, "ensure_live_venue_readiness", _venue)

    demo = pilot_cli._run_sanctioned_runtime_init(None, mode="demo")
    assert calls == ["recovery"]
    assert demo["truth_verified"] is True

    calls.clear()
    mainnet = pilot_cli._run_sanctioned_runtime_init(None, mode="mainnet50")
    assert calls == ["truth", "venue"]
    assert mainnet["passed"] is True

    calls.clear()
    paper = pilot_cli._run_sanctioned_runtime_init(None, mode="paper")
    assert calls == []
    assert paper["passed"] is True


def test_sanctioned_runtime_init_wrappers_delegate(monkeypatch):
    """Demo/mainnet wrappers route through the unified initializer."""
    import sigforge.cli.pilot as pilot_cli

    modes: list[str] = []

    def _unified(_app, *, mode):
        modes.append(mode)
        return {"passed": True}

    monkeypatch.setattr(pilot_cli, "_run_sanctioned_runtime_init", _unified)
    pilot_cli._ensure_demo_runtime_truth_in_process(None)
    pilot_cli._ensure_mainnet_runtime_truth_in_process(None)
    assert modes == ["demo", "mainnet50"]


def test_mainnet_harness_p4_uses_p4_config(tmp_path):
    """P4 (mainnet200) harness must use P4 config (cap=200), not P3."""
    from types import SimpleNamespace

    import sigforge.cli.pilot as pilot_cli

    runtime = SimpleNamespace(
        pipeline=SimpleNamespace(oms=None),
        repository=None,
        settings=None,
        data_dir=tmp_path,
        mode="paper",
        config_dir="config/pilot",
    )
    args = _args("request")
    args.phase = "mainnet200"
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    harness, _ = pilot_cli._mainnet_harness(args, runtime)
    assert harness.config.phase == PilotPhase.P4_MAINNET_200
    assert harness.config.notional_cap_usdt == Decimal("200")


def test_request_mainnet200_blocked_while_disabled(tmp_path, capsys, monkeypatch):
    import sigforge.cli.pilot as pilot_cli

    monkeypatch.setattr(
        pilot_cli, "PILOT_REAL_EXECUTION_ENABLED", {"mainnet200": False}
    )
    args = _args("request")
    args.phase = "mainnet200"
    args.consent_real = True
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "not enabled" in out


def test_request_mainnet200_wired_when_enabled(tmp_path, capsys, monkeypatch):
    """mainnet200 request path must route through the unified init."""
    import json

    import sigforge.cli.pilot as pilot_cli

    monkeypatch.setattr(
        pilot_cli,
        "PILOT_REAL_EXECUTION_ENABLED",
        {"paper": False, "demo": True, "mainnet50": True, "mainnet200": True},
    )
    app, runtime = _fake_paper_runtime(tmp_path)
    monkeypatch.setattr(
        pilot_cli, "_build_mainnet_runtime", lambda *a, **k: (app, runtime)
    )
    monkeypatch.setattr(
        pilot_cli,
        "_ensure_mainnet_runtime_truth_in_process",
        lambda *a, **k: {"passed": True},
    )
    class _PassingReport:
        passed = True
        checks = ()

    monkeypatch.setattr(
        pilot_cli, "_run_pre_trade_gate", lambda *a, **k: _PassingReport()
    )
    args = _args("request")
    args.phase = "mainnet200"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = None
    args.side = None
    args.notional = Decimal("10")
    args.equity = Decimal("5000")
    assert cmd_request(args) == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["phase"] == "p4_mainnet_200"
    assert payload["approval_id"].startswith("appr-")


def test_confirm_does_not_self_block_on_its_own_pending_approval(
    tmp_path, capsys, monkeypatch
):
    """confirm of approval X must pass the gate even while X is pending."""
    import sigforge.cli.pilot as pilot_cli
    from sigforge.pilot.context import PilotConfig, PilotPhase
    from sigforge.pilot.harness import PilotHarness
    from sigforge.pilot.state import PilotStateMachine
    from tests.test_pilot_enablement import _runtime as _build_runtime

    monkeypatch.setenv("BINANCE_MAINNET_API_KEY", "presence-only")
    monkeypatch.setenv("BINANCE_MAINNET_API_SECRET", "presence-only")

    runtime, _ = _build_runtime(tmp_path)
    runtime.repository.save_safety_state({"state": "normal"})
    config = PilotConfig.for_phase(PilotPhase.P4_MAINNET_200, run_id="run-conf")
    harness = PilotHarness(
        config,
        runtime,
        consent=True,
        state=PilotStateMachine(initial=PilotPhase.P4_MAINNET_200),
        evidence=__import__(
            "sigforge.pilot.evidence", fromlist=["PilotEvidenceStore"]
        ).PilotEvidenceStore(tmp_path),
    )
    intent = harness.build_intent(
        symbol="SOL/USDT",
        side="long",
        equity_usdt=__import__("decimal").Decimal("200"),
    )
    proposal = harness.propose(intent)
    approval_id = proposal.approval.approval_id

    app = runtime
    monkeypatch.setattr(
        pilot_cli, "_build_mainnet_runtime", lambda *a, **k: (app, runtime)
    )
    monkeypatch.setattr(
        pilot_cli,
        "_ensure_mainnet_runtime_truth_in_process",
        lambda *a, **k: {"passed": True},
    )
    args = _args("confirm")
    args.phase = "mainnet200"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.approval_id = approval_id
    args.symbol = None
    args.side = None
    args.notional = None
    args.equity = None
    code = cmd_confirm(args)
    assert code == 0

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


def _fake_paper_runtime(tmp_path):
    """Hermetic FakeExchange pipeline wrapped like a demo runtime."""
    from decimal import Decimal as _D
    from types import SimpleNamespace

    from sigforge.contracts.trading_context import (
        CapitalLimit,
        ExecutionBackend,
        TradingContext,
        TradingMode,
    )
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer5_execution.exchange.fake import FakeExchange
    from sigforge.layer5_execution.pipeline import ExecutionPipeline
    from sigforge.layer5_execution.risk.limits import RiskLimits
    from sigforge.persistence.repository import Repository
    from sigforge.pilot.harness import PilotRuntime

    settings = load_sigforge_settings("config/pilot")
    exchange = FakeExchange(
        balance=_D("5220.2775332"),
        prices={"SOL/USDT": _D("150")},
        adapter_idempotency_v0=True,
    )
    repo = Repository(tmp_path / "sigforge.db")
    pipeline = ExecutionPipeline(
        exchange,
        repo,
        RiskLimits(
            max_position_pct=0.10,
            max_risk_per_trade_pct=0.02,
            max_daily_loss_pct=0.03,
            max_open_positions=1,
            approval_timeout_sec=600,
            price_drift_pct=0.005,
            max_leverage=1,
            liquidation_buffer_pct=0.2,
        ),
        audit_dir=tmp_path / "audit",
        live_capital_min=_D("100"),
        live_capital_max=_D("200"),
        live_trading=False,
        execution_backend="native",
        mode="paper",
        data_dir=tmp_path,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
        risk_guard_v0=True,
        policy_spine_v1=True,
        kill_switch_v0=True,
        execution_quote_v0=True,
        approval_expired_v0=True,
        auto_confirm_modes=[],
        submission_ledger_v0=True,
        recovery_v0=True,
        trading_context=TradingContext(
            mode=TradingMode.PAPER,
            venue="fake",
            execution_backend=ExecutionBackend.NATIVE,
            risk_profile="pilot",
            approval_policy="hitl",
            capital_limit=CapitalLimit(
                min_usdt=_D("100"), max_usdt=_D("200")
            ),
            allow_real_order=False,
        ),
    )
    runtime = PilotRuntime(
        pipeline=pipeline,
        repository=repo,
        settings=settings,
        data_dir=tmp_path,
        mode="paper",
        config_dir=tmp_path / "config",
    )
    app = SimpleNamespace(
        pipeline=pipeline,
        repository=repo,
        settings=settings,
        mode="paper",
    )
    return app, runtime


def test_request_demo_in_process_truth_failure_fail_closed(
    tmp_path, capsys, monkeypatch
):
    import sigforge.application.trading_runtime as tr
    import sigforge.cli.pilot as pilot_cli

    monkeypatch.setattr(pilot_cli, "_build_demo_runtime", lambda *a, **k: (None, None))

    def _blocked(*_a, **_k):
        return {"phase": "blocked", "truth_verified": False}

    monkeypatch.setattr(tr, "run_trading_startup_recovery", _blocked)
    args = _args("request")
    args.phase = "demo"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = None
    args.side = None
    args.notional = None
    args.equity = None
    code = cmd_request(args)
    assert code == 4
    out = capsys.readouterr().out
    assert "in-process demo truth" in out


def test_request_demo_in_process_truth_ready_creates_approval(
    tmp_path, capsys, monkeypatch
):
    import json

    import sigforge.application.trading_runtime as tr
    import sigforge.cli.pilot as pilot_cli

    app, runtime = _fake_paper_runtime(tmp_path)
    monkeypatch.setattr(
        pilot_cli, "_build_demo_runtime", lambda *a, **k: (app, runtime)
    )

    def _ready(*_a, **_k):
        return {"phase": "ready", "truth_verified": True}

    monkeypatch.setattr(tr, "run_trading_startup_recovery", _ready)
    args = _args("request")
    args.phase = "demo"
    args.consent_real = True
    args.config_dir = "config/pilot"
    args.data_dir = str(tmp_path)
    args.symbol = None
    args.side = None
    args.notional = Decimal("10")
    args.equity = Decimal("5000")
    assert cmd_request(args) == 0
    out = capsys.readouterr().out
    approval_id = json.loads(out)["approval_id"]
    assert approval_id.startswith("appr-")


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
