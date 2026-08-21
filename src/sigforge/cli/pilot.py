"""`sig-forge pilot` - LIVE_EXECUTION_PILOT CLI (isolated capability).

Hard fail-closed rules:
  * real-order-capable phases (demo/mainnet50/mainnet200) are DISABLED in this
    build: ``PILOT_REAL_EXECUTION_ENABLED`` is False and cannot be overridden
    by flags (no --auto-confirm / --force / --skip-* / --bypass-* /
    --synthetic-candidate exist).
  * every OPEN requires a PendingApproval; approval requires HITL.
"""

from __future__ import annotations

import argparse
import json
from decimal import Decimal
from pathlib import Path

from sigforge.pilot.context import PilotConfig, PilotPhase
from sigforge.pilot.readiness import PilotReadinessGate
from sigforge.pilot.state import PilotStateMachine, PilotStateStore

# Software gate: real execution is intentionally disabled in this build.
PILOT_REAL_EXECUTION_ENABLED = False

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
    """Refuse demo/mainnet execution in this build (fail-closed)."""
    if not _real_phase(args):
        return None
    if not PILOT_REAL_EXECUTION_ENABLED:
        print(
            "FAIL: real-order-capable pilot execution is disabled in this build "
            "(PILOT_REAL_EXECUTION_ENABLED=False). "
            "No app was built; no API call was made."
        )
        return 4
    if not getattr(args, "consent_real", False):
        print("FAIL: demo/mainnet execution requires explicit --consent-real")
        return 4
    return None


def cmd_readiness(args) -> int:
    gate = PilotReadinessGate(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
    )
    report = gate.evaluate(_config(args))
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


def cmd_request(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    print("FAIL: pilot request requires a built runtime; not enabled in this build")
    return 4


def cmd_confirm(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    print("FAIL: pilot confirm requires a built runtime; not enabled in this build")
    return 4


def cmd_reject(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    print("FAIL: pilot reject requires a built runtime; not enabled in this build")
    return 4


def cmd_exit(args) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    print("FAIL: pilot exit requires a built runtime; not enabled in this build")
    return 4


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
    sp.add_argument("--consent-real", dest="consent_real", action="store_true",
                    help="explicit human consent marker (real execution still "
                         "disabled by the software gate in this build)")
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

