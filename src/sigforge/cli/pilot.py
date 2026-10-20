"""`sf pilot` - LIVE_EXECUTION_PILOT CLI (isolated capability).

Hard fail-closed rules:
  * per-phase enablement switch (``PILOT_PHASE_EXECUTION_ENABLED``) is an
    explicit, human-approved code gate; never default-on and never settable
    through CLI flags (no --auto-confirm / --force / --skip-* / --bypass-* /
    --synthetic-candidate exist).
  * every OPEN requires a PendingApproval; approval requires HITL.
  * P2 Demo was human-approved for enablement in the 2026-08-22 P2 Demo
    Enablement Wave; execution still additionally requires BINANCE_DEMO_*
    credential sources and ``--consent-real`` per invocation.
"""

from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.readiness import PilotReadinessGate
from sigforge.pilot.state import PilotStateMachine, PilotStateStore

if TYPE_CHECKING:
    from sigforge.pilot.readiness import PilotReadinessReport

# Per-phase real-execution enablement (independent, explicit, human-approved).
# P2 Demo: approved 2026-08-22 (P2 Demo Enablement Wave).
# P3 Mainnet50 + P4 Mainnet200: approved 2026-08-22 (P3 First-Order Enablement
# Wave + P4 Enablement Wave) for the request -> PendingApproval -> human
# confirm capability. Every OPEN still requires an explicit per-approval human
# `pilot confirm`; this switch never enables auto-execution.
# This dict is the only switch; CLI flags cannot modify it.
PILOT_REAL_EXECUTION_ENABLED: dict[str, bool] = {
    "paper": False,
    "demo": True,
    "mainnet50": True,
    "mainnet200": True,
}

_PHASE_MAP = {
    "paper": PilotPhase.P1_PAPER,
    "demo": PilotPhase.P2_DEMO,
    "mainnet50": PilotPhase.P3_MAINNET_50,
    "mainnet200": PilotPhase.P4_MAINNET_200,
}


def _phase(args) -> PilotPhase:
    return _PHASE_MAP[args.phase]


def _config(args) -> PilotConfig:
    return PilotConfig.for_phase(_phase(args))


def _state_path(args) -> Path:
    return Path(args.data_dir) / "pilot" / "state.json"


def _print(payload: dict, args) -> None:
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for key, value in payload.items():
            print(f"{key}: {value}")


def _real_phase(args) -> bool:
    return _phase(args) in {
        PilotPhase.P2_DEMO,
        PilotPhase.P3_MAINNET_50,
        PilotPhase.P4_MAINNET_200,
    }


def _guard_real_execution(args) -> int | None:
    """Per-phase enablement + per-invocation human consent (fail-closed)."""
    if not _real_phase(args):
        return None
    enabled = PILOT_REAL_EXECUTION_ENABLED.get(args.phase, False)
    if not enabled:
        print(
            f"FAIL: pilot phase {args.phase!r} execution is not enabled "
            "(PILOT_REAL_EXECUTION_ENABLED[phase]=False). "
            "No app was built; no API call was made."
        )
        return 4
    if not getattr(args, "consent_real", False):
        print(
            "FAIL: demo/mainnet execution requires explicit --consent-real "
            "per invocation"
        )
        return 4
    return None


def cmd_readiness(args) -> int:
    gate = PilotReadinessGate(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
    )
    runtime_truth = None
    if getattr(args, "runtime_truth", None):
        try:
            runtime_truth = json.loads(
                Path(args.runtime_truth).read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError) as exc:
            print(f"FAIL: cannot read --runtime-truth evidence: {exc}")
            return 2
    report = gate.evaluate(_config(args), runtime_truth=runtime_truth)
    _print(report.to_dict(), args)
    return 0 if report.passed else 1


def cmd_plan(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    equity = args.equity
    if equity is None:
        if args.phase == "paper":
            equity = Decimal("200")
        else:
            print("FAIL: --equity is required for plan in real-capable phases")
            return 2
    config = _config(args)
    from sigforge.pilot.intent import build_pilot_intent

    intent = build_pilot_intent(
        config,
        symbol=args.symbol or config.symbol,
        side=args.side or config.side,
        equity_usdt=equity,
        notional_target_usdt=args.notional,
    )
    _print(
        {
            "phase": config.phase.value,
            "run_id": config.run_id,
            "intent_id": intent.intent_id,
            "symbol": intent.symbol,
            "side": args.side or config.side,
            "size_pct_equity": str(intent.entry.size_pct_equity),
            "risk_budget_pct": str(intent.entry.risk_budget_pct),
            "leverage": intent.leverage,
            "intent_source": intent.intent_source.value,
            "notional_cap_usdt": str(config.notional_cap_usdt),
            "note": "plan is offline; no order and no API call",
        },
        args,
    )
    return 0


def _build_paper_runtime(args) -> tuple[Any, Any]:
    """Build the canonical paper app (FakeExchange, static, no network)."""
    from decimal import Decimal as _Decimal

    from sigforge.application.factory import build_paper_app
    from sigforge.pilot.harness import PilotRuntime

    symbol = args.symbol or "SOL/USDT"
    app = build_paper_app(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
        prices={symbol: _Decimal("150")},
        balance_usdt=_Decimal(args.equity or 200),
    )
    return app, PilotRuntime.from_app(app)


def _build_demo_runtime(args) -> tuple[Any, Any]:
    """Build the canonical demo app (BINANCE_DEMO_* only; never mainnet)."""
    from sigforge.application.factory import build_demo_app
    from sigforge.pilot.harness import PilotRuntime

    app = build_demo_app(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
    )
    return app, PilotRuntime.from_app(app)


def _build_mainnet_runtime(args) -> tuple[Any, Any]:
    """Build the canonical mainnet app (BINANCE_MAINNET_* only)."""
    from sigforge.application.factory import build_live_app
    from sigforge.core.config.binance_env import BinanceEnvironment
    from sigforge.pilot.harness import PilotRuntime

    app = build_live_app(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
        environment=BinanceEnvironment.MAINNET,
        confirm_live=True,
    )
    return app, PilotRuntime.from_app(app)


def _paper_harness(args, runtime) -> tuple[Any, str]:
    from sigforge.pilot.context import PilotPhase
    from sigforge.pilot.evidence import PilotEvidenceStore
    from sigforge.pilot.harness import PilotHarness
    from sigforge.pilot.state import PilotStateMachine

    run_id = f"cli-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    config = PilotConfig.for_phase(PilotPhase.P1_PAPER, run_id=run_id)
    harness = PilotHarness(
        config,
        runtime,
        consent=False,
        state=PilotStateMachine(initial=PilotPhase.P1_PAPER),
        evidence=PilotEvidenceStore(Path(args.data_dir)),
    )
    return harness, run_id


def _demo_harness(args, runtime) -> tuple[Any, str]:
    from sigforge.pilot.evidence import PilotEvidenceStore
    from sigforge.pilot.harness import PilotHarness

    run_id = f"cli-demo-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    config = PilotConfig.for_phase(PilotPhase.P2_DEMO, run_id=run_id)
    harness = PilotHarness(
        config,
        runtime,
        consent=True,
        state=PilotStateMachine(initial=PilotPhase.P2_DEMO),
        evidence=PilotEvidenceStore(Path(args.data_dir)),
    )
    return harness, run_id


def _mainnet_harness(args, runtime) -> tuple[Any, str]:
    from sigforge.pilot.evidence import PilotEvidenceStore
    from sigforge.pilot.harness import PilotHarness

    run_id = f"cli-mainnet-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}"
    config = PilotConfig.for_phase(_phase(args), run_id=run_id)
    harness = PilotHarness(
        config,
        runtime,
        consent=True,
        state=PilotStateMachine(initial=_phase(args)),
        evidence=PilotEvidenceStore(Path(args.data_dir)),
    )
    return harness, run_id


def _run_sanctioned_runtime_init(app, *, mode: str) -> dict:
    """Unified sanctioned runtime initialization for the stateless pilot CLI.

    Mirrors the production startup sequence per mode so request / confirm /
    exit never diverge on truth / venue-readiness / hedge-mode state:

      demo      -> run_trading_startup_recovery (truth + reconciliation)
      mainnet*  -> ensure_live_startup_truth_and_risk
                  + ensure_live_venue_readiness (sets adapter.hedge_mode)
      paper     -> no-op

    All paths reuse existing sanctioned gates; nothing is bypassed and a
    failure in any of them is a fail-closed condition for the caller.
    """
    mode = str(mode or "paper").lower()
    if mode == "demo":
        from sigforge.application.trading_runtime import (
            run_trading_startup_recovery,
        )

        recovery = run_trading_startup_recovery(app, venue_connected=True)
        if recovery.get("phase") != "ready" or recovery.get("truth_verified") is not True:
            raise RuntimeError(
                "in-process demo truth not verified: "
                f"phase={recovery.get('phase')} truth={recovery.get('truth_verified')}"
            )
        return recovery
    if mode in {"mainnet50", "mainnet200"}:
        import asyncio

        from sigforge.application.trading_runtime import (
            ensure_live_startup_truth_and_risk,
            ensure_live_venue_readiness,
        )

        asyncio.run(ensure_live_startup_truth_and_risk(app))
        asyncio.run(ensure_live_venue_readiness(app))
        return {"passed": True}
    return {"passed": True}


def _ensure_demo_runtime_truth_in_process(app) -> dict:
    """Demo wrapper: delegate to the unified sanctioned initializer."""
    return _run_sanctioned_runtime_init(app, mode="demo")


def _ensure_mainnet_runtime_truth_in_process(app) -> dict:
    """Mainnet wrapper: delegate to the unified sanctioned initializer."""
    return _run_sanctioned_runtime_init(app, mode="mainnet50")


def _run_pre_trade_gate(
    app, runtime, args, *, runtime_truth: dict, excluding_approval_id: str | None = None
) -> "PilotReadinessReport":
    """Full fail-closed pre-trade safety gate for real-capable pilot phases.

    Composes the existing readiness checks (symbol allowlist, leverage=1,
    notional cap, auto-confirm off, force-open off, capital band, risk yaml,
    data isolation, credentials, watchdog config, live preflight, runtime
    truth, safety state, no pending HITL approvals). An OPEN may only proceed
    when every check passes; this gate is separate from (and never substitutes
    for) the per-approval human confirm.
    """
    from sigforge.pilot.readiness import PilotReadinessGate

    gate = PilotReadinessGate(config_dir=args.config_dir, data_dir=args.data_dir)
    return gate.evaluate(
        _config(args),
        settings=getattr(app, "settings", None),
        runtime=runtime,
        runtime_truth=runtime_truth,
        excluding_approval_id=excluding_approval_id,
    )


def _require_pre_trade_gate(
    app, runtime, args, *, runtime_truth: dict, excluding_approval_id: str | None = None
) -> int | None:
    """Return a fail-closed exit code (4) when the pre-trade gate fails."""
    report = _run_pre_trade_gate(
        app,
        runtime,
        args,
        runtime_truth=runtime_truth,
        excluding_approval_id=excluding_approval_id,
    )
    if report.passed:
        return None
    print("FAIL: pre-trade safety gate not passed (no approval created):")
    for check in report.checks:
        if not check.ok:
            print(f"  - {check.name}: {check.detail}")
    return 4


def cmd_runtime_truth(args) -> int:
    """Single-run demo runtime truth: startup recovery + ledger + venue.

    Human-started, human-stopped, one-shot. Uses BINANCE_DEMO_* only and never
    touches mainnet credentials/APIs.
    """
    if blocked := _guard_real_execution(args):
        return blocked
    if args.phase != "demo":
        print("FAIL: runtime-truth supports only --phase demo in this build")
        return 4
    try:
        app, runtime = _build_demo_runtime(args)
    except Exception as exc:  # noqa: BLE001 - fail-closed before any API call
        print(f"FAIL: demo runtime truth aborted before API calls: {exc}")
        return 4
    from sigforge.application.trading_runtime import (
        run_ledger_recovery,
        run_trading_startup_recovery,
    )
    from sigforge.application.venue_readiness import run_venue_readiness

    recovery = run_trading_startup_recovery(app, venue_connected=True)
    ledger = run_ledger_recovery(app)
    symbols = list(getattr(app.settings, "symbols", []) or [])
    venue = run_venue_readiness(
        runtime.exchange, symbols, required_rounds=3, budget=4
    )
    ok = bool(
        recovery.get("phase") == "ready"
        and recovery.get("truth_verified") is True
        and venue.ready
    )
    evidence = {
        "passed": ok,
        "reconciliation_ok": ok
        and all(r.get("error") is None for r in ledger),
        "recovery_phase": recovery.get("phase"),
        "truth_verified": recovery.get("truth_verified"),
        "ledger_count": len(ledger),
        "venue_ready": bool(venue.ready),
        "venue_rounds": venue.rounds,
        "ts": datetime.now(timezone.utc).isoformat(),
    }
    path = (
        Path(args.data_dir)
        / "pilot"
        / f"runtime_truth_{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}.json"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(evidence, ensure_ascii=False, indent=2), encoding="utf-8")
    _print({**evidence, "evidence_file": str(path)}, args)
    return 0 if ok else 1


def cmd_request(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    if args.phase == "demo":
        try:
            app, runtime = _build_demo_runtime(args)
            _ensure_demo_runtime_truth_in_process(app)
        except Exception as exc:  # noqa: BLE001 - fail-closed before API
            print(f"FAIL: demo app build aborted (no API call): {exc}")
            return 4
        harness, run_id = _demo_harness(args, runtime)
    elif args.phase in ("mainnet50", "mainnet200"):
        try:
            app, runtime = _build_mainnet_runtime(args)
            truth = _ensure_mainnet_runtime_truth_in_process(app)
            if blocked := _require_pre_trade_gate(
                app,
                runtime,
                args,
                runtime_truth=truth,
                excluding_approval_id=args.approval_id,
            ):
                return blocked
        except Exception as exc:  # noqa: BLE001 - fail-closed before API
            print(f"FAIL: mainnet app build aborted (no API call): {exc}")
            return 4
        harness, run_id = _mainnet_harness(args, runtime)
    elif args.phase == "paper":
        app, runtime = _build_paper_runtime(args)
        harness, run_id = _paper_harness(args, runtime)
    else:
        print("FAIL: pilot request supports only --phase paper|demo|mainnet50|mainnet200")
        return 4
    config = harness.config
    intent = harness.build_intent(
        symbol=args.symbol or config.symbol,
        side=args.side or config.side,
        equity_usdt=Decimal(args.equity or 200),
        notional_target_usdt=args.notional,
    )
    proposal = harness.propose(intent)
    if proposal.approval is None:
        print(
            "FAIL: no PendingApproval created "
            f"(risk_passed={proposal.risk_passed})"
        )
        return 1
    _print(
        {
            "phase": config.phase.value,
            "run_id": run_id,
            "approval_id": proposal.approval.approval_id,
            "intent_id": intent.intent_id,
            "symbol": intent.symbol,
            "risk_passed": proposal.risk_passed,
            "evidence_dir": str(Path(args.data_dir) / "pilot" / "evidence"),
            "next": f"sf pilot confirm --approval-id {proposal.approval.approval_id}",
        },
        args,
    )
    return 0


def cmd_confirm(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    if args.phase not in ("paper", "demo", "mainnet50", "mainnet200"):
        print("FAIL: pilot confirm supports only --phase paper|demo|mainnet50|mainnet200")
        return 4
    if not args.approval_id:
        print("FAIL: --approval-id required")
        return 2
    try:
        if args.phase == "demo":
            app, runtime = _build_demo_runtime(args)
            _ensure_demo_runtime_truth_in_process(app)
            harness, run_id = _demo_harness(args, runtime)
        elif args.phase in ("mainnet50", "mainnet200"):
            app, runtime = _build_mainnet_runtime(args)
            truth = _ensure_mainnet_runtime_truth_in_process(app)
            if blocked := _require_pre_trade_gate(
                app,
                runtime,
                args,
                runtime_truth=truth,
                excluding_approval_id=args.approval_id,
            ):
                return blocked
            harness, run_id = _mainnet_harness(args, runtime)
        else:
            app, runtime = _build_paper_runtime(args)
            harness, run_id = _paper_harness(args, runtime)
    except Exception as exc:  # noqa: BLE001 - fail-closed before API
        print(f"FAIL: app build aborted (no API call): {exc}")
        return 4
    order = harness.confirm(args.approval_id)
    _print(
        {
            "phase": harness.config.phase.value,
            "run_id": run_id,
            "approval_id": args.approval_id,
            "order_id": order.order_id,
            "success": order.success,
            "fill_price": (
                str(order.fill_price) if order.fill_price is not None else None
            ),
            "amount": str(order.amount) if order.amount is not None else None,
            "position_id": order.position_id,
            "stop_loss_order_id": order.stop_loss_order_id,
            "take_profit_order_id": order.take_profit_order_id,
            "stop_loss_price": (
                str(order.stop_loss_price) if order.stop_loss_price is not None else None
            ),
            "take_profit_price": (
                str(order.take_profit_price) if order.take_profit_price is not None else None
            ),
            "message": order.message,
        },
        args,
    )
    return 0 if order.success else 1


def cmd_reject(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    if args.phase not in ("paper", "demo", "mainnet50", "mainnet200"):
        print("FAIL: pilot reject supports only --phase paper|demo|mainnet50|mainnet200")
        return 4
    if not args.approval_id:
        print("FAIL: --approval-id required")
        return 2
    try:
        if args.phase == "demo":
            app, runtime = _build_demo_runtime(args)
            harness, _ = _demo_harness(args, runtime)
        elif args.phase in ("mainnet50", "mainnet200"):
            app, runtime = _build_mainnet_runtime(args)
            harness, _ = _mainnet_harness(args, runtime)
        else:
            app, runtime = _build_paper_runtime(args)
            harness, _ = _paper_harness(args, runtime)
    except Exception as exc:  # noqa: BLE001 - fail-closed before API
        print(f"FAIL: app build aborted (no API call): {exc}")
        return 4
    harness.reject(args.approval_id, reason=args.reason or "operator rejected")
    _print(
        {"phase": harness.config.phase.value, "approval_id": args.approval_id, "rejected": True},
        args,
    )
    return 0


def cmd_exit(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    if args.phase not in ("paper", "demo", "mainnet50", "mainnet200"):
        print("FAIL: pilot exit supports only --phase paper|demo|mainnet50|mainnet200")
        return 4
    try:
        if args.phase == "demo":
            app, runtime = _build_demo_runtime(args)
            harness, run_id = _demo_harness(args, runtime)
        elif args.phase in ("mainnet50", "mainnet200"):
            app, runtime = _build_mainnet_runtime(args)
            _ensure_mainnet_runtime_truth_in_process(app)
            harness, run_id = _mainnet_harness(args, runtime)
        else:
            app, runtime = _build_paper_runtime(args)
            harness, run_id = _paper_harness(args, runtime)
    except Exception as exc:  # noqa: BLE001 - fail-closed before API
        print(f"FAIL: app build aborted (no API call): {exc}")
        return 4
    outcome = harness.exit_replay(symbol=args.symbol or "SOL/USDT")
    _print(
        {
            "phase": harness.config.phase.value,
            "run_id": run_id,
            "symbol": args.symbol or "SOL/USDT",
            "accepted": outcome.accepted,
            "action": outcome.action,
            "reason": outcome.reason,
            "close_execution_verified": bool(
                getattr(
                    getattr(outcome, "order", None),
                    "close_execution_verified",
                    False,
                )
            ),
        },
        args,
    )
    return 0 if outcome.accepted and outcome.action == "closed" else 1


def cmd_status(args) -> int:
    store = PilotStateStore(_state_path(args))
    _print(store.load(), args)
    return 0


def cmd_stop(args) -> int:
    store = PilotStateStore(_state_path(args))
    machine = PilotStateMachine.from_snapshot(store.load())
    machine.stop(reason=args.reason or "operator stop")
    store.save(machine)
    _print(machine.snapshot(), args)
    return 0


def _add_common(sp: argparse.ArgumentParser) -> None:
    sp.add_argument(
        "--phase",
        choices=sorted(_PHASE_MAP),
        default="paper",
    )
    sp.add_argument("--config-dir", dest="config_dir", default="config/pilot")
    sp.add_argument("--data-dir", dest="data_dir", default="pilot_data")
    sp.add_argument("--symbol", default=None)
    sp.add_argument("--side", choices=["long", "short"], default=None)
    sp.add_argument("--notional", type=Decimal, default=None)
    sp.add_argument("--equity", type=Decimal, default=None)
    sp.add_argument("--approval-id", dest="approval_id", default=None)
    sp.add_argument("--position-id", dest="position_id", default=None)
    sp.add_argument("--reason", default="")
    sp.add_argument(
        "--runtime-truth",
        dest="runtime_truth",
        default=None,
        help="path to runtime_truth evidence JSON (readiness only)",
    )
    sp.add_argument("--consent-real", dest="consent_real", action="store_true",
                    help="explicit per-invocation human consent marker")
    sp.add_argument("--json", action="store_true")


def register_parsers(sub: argparse._SubParsersAction) -> None:
    pilot = sub.add_parser(
        "pilot",
        help="LIVE_EXECUTION_PILOT: isolated manual execution-test capability",
    )
    subp = pilot.add_subparsers(dest="pilot_command", required=True)
    readiness = subp.add_parser("readiness", help="pilot readiness gate (offline)")
    _add_common(readiness)
    plan = subp.add_parser("plan", help="offline pilot intent plan")
    _add_common(plan)
    runtime_truth = subp.add_parser(
        "runtime-truth",
        help="one-shot demo runtime truth: startup recovery + ledger + venue readiness",
    )
    _add_common(runtime_truth)
    for name, help_text in (
        ("request", "create PendingApproval (HITL)"),
        ("confirm", "human-confirm a PendingApproval"),
        ("reject", "reject a PendingApproval"),
        ("exit", "request pilot position exit via ExitController"),
    ):
        cmd = subp.add_parser(name, help=help_text)
        _add_common(cmd)
    status = subp.add_parser("status", help="pilot state")
    _add_common(status)
    stop = subp.add_parser("stop", help="stop the pilot (terminal)")
    _add_common(stop)


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "pilot":
        return None
    handlers = {
        "readiness": cmd_readiness,
        "plan": cmd_plan,
        "runtime-truth": cmd_runtime_truth,
        "request": cmd_request,
        "confirm": cmd_confirm,
        "reject": cmd_reject,
        "exit": cmd_exit,
        "status": cmd_status,
        "stop": cmd_stop,
    }
    handler = handlers.get(getattr(args, "pilot_command", None))
    if handler is None:
        return 1
    return handler(args)
