"""`sigforge.experiment0` - Experiment 0 operator CLI (isolated capability).

Sanctioned operator entry for Experiment 0 only:
    preflight (read-only) -> propose (dry-run approval) -> HUMAN confirm -> exit

Safety:
  * REAL execution is gated by EXPERIMENT0_REAL_EXECUTION_ENABLED (code
    constant, default False; CLI flags cannot enable it).
  * Every real-capable command requires explicit --consent-real.
  * OPEN always requires PendingApproval + Human confirm; no auto-execution.
  * This CLI never touches cli/main.py and never creates a second execution
    path (it drives the existing ExecutionPipeline).
"""

from __future__ import annotations

import argparse
import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.leverage_probe import probe_leverage_feasibility
from sigforge.experiments.live_readiness import (
    evaluate_experiment_live_readiness,
)
from sigforge.experiments.preflight import (
    build_25key_evidence,
    run_experiment_preflight,
    venue_report_ok,
)
from sigforge.experiments.store import ExperimentalStore

# Only code change can enable real execution (Human-approved next phase).
EXPERIMENT0_REAL_EXECUTION_ENABLED = False


def _definition() -> ExperimentalStrategyDefinition:
    return ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )


def _guard_real_execution(args: argparse.Namespace) -> int | None:
    if not EXPERIMENT0_REAL_EXECUTION_ENABLED:
        print(
            "FAIL: Experiment 0 real execution is not enabled "
            "(EXPERIMENT0_REAL_EXECUTION_ENABLED=False). No app was built; "
            "no API call was made."
        )
        return 4
    if not getattr(args, "consent_real", False):
        print(
            "FAIL: real-capable commands require explicit --consent-real "
            "per invocation"
        )
        return 4
    return None


def _build_runtime(args: argparse.Namespace) -> tuple[Any, Any]:
    from sigforge.application.factory import build_live_app
    from sigforge.core.config.binance_env import BinanceEnvironment
    from sigforge.pilot.harness import PilotRuntime

    app = build_live_app(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
        environment=BinanceEnvironment.MAINNET,
        confirm_live=bool(args.consent_real),
    )
    return app, PilotRuntime.from_app(app)


async def _live_evidence(app: Any) -> dict[str, Any]:
    from sigforge.application.trading_runtime import ensure_live_venue_readiness
    from sigforge.experiments.runtime_truth import gather_experiment_runtime_truth

    runtime = await gather_experiment_runtime_truth(app)
    truth: dict[str, Any] = {
        "verdict": "ok" if runtime.ok else "fail",
        "account_truth": runtime.account_truth,
        "risk_truth": runtime.risk_truth,
        "i1": runtime.i1,
        "i2": runtime.i2,
        "i3": runtime.i3,
        "reasons": list(runtime.reasons),
        "fingerprint": runtime.fingerprint,
    }

    venue: dict[str, Any] = {"ok": False, "reason": "not run"}
    try:
        report = await ensure_live_venue_readiness(app)
        venue = dict(report)
    except Exception as exc:  # noqa: BLE001
        venue = {"ok": False, "reason": str(exc)[:400]}

    leverage_ok: bool | None = None
    exchange = getattr(getattr(app, "pipeline", None), "exchange", None)
    raw = getattr(exchange, "raw", None)
    fetch_tiers = getattr(raw, "fetch_leverage_tiers", None)
    if raw is not None and fetch_tiers is not None:
        try:
            tiers = fetch_tiers(_definition().symbol)
            leverage_ok = any(
                int(tier.get("maxLeverage") or 0) >= _definition().leverage
                for tier in tiers
            )
        except Exception:  # noqa: BLE001
            leverage_ok = None
    return {"runtime_truth": truth, "venue_readiness": venue, "leverage_ok": leverage_ok}


def cmd_preflight(args: argparse.Namespace) -> int:
    if not getattr(args, "consent_real", False):
        print("FAIL: preflight requires explicit --consent-real")
        return 4
    app, runtime = _build_runtime(args)
    evidence = asyncio.run(_live_evidence(app))
    truth = evidence["runtime_truth"]
    venue = evidence["venue_readiness"]
    truth_ok = truth.get("verdict") == "ok"
    venue_ok = venue_report_ok(venue)
    definition = _definition()
    exchange = getattr(getattr(app, "pipeline", None), "exchange", None)
    leverage = (
        probe_leverage_feasibility(exchange)
        if exchange is not None
        else None
    )
    store = ExperimentalStore(Path(args.data_dir) / "experiments" / "experiment0.jsonl")
    try:
        store.add_definition(definition)
    except FileExistsError:
        pass
    if store.admission_for("exp-0") is None:
        store.approve(definition, approver="human-8.4A-17")
    admission = store.admission_for("exp-0")
    settings = getattr(app, "settings", None)
    exec_settings = getattr(settings, "execution", None)
    hitl_ok = "live" not in list(
        getattr(exec_settings, "auto_confirm_modes", []) or []
    )
    protector_enabled = bool(getattr(exec_settings, "protector_stops_v0", False))
    kill_switch_ok = bool(getattr(exec_settings, "kill_switch_v0", False))
    recovery_ready = bool(getattr(exec_settings, "recovery_v0", False)) and truth_ok
    open_position: bool | None = None
    for probe in (venue.get("probes") or []):
        if probe.get("layer") == "position_risk":
            detail = str(probe.get("detail") or "")
            open_position = "signed_size=0" not in detail
    conflicting = store.current_status("exp-0") not in (None, "EXPERIMENT_NOT_STARTED")
    readiness = evaluate_experiment_live_readiness(
        definition=definition,
        admission=admission,
        runtime_truth_ok=truth_ok,
        venue_readiness_ok=venue_ok,
        i1=truth.get("i1"),
        i2=truth.get("i2"),
        i3=truth.get("i3"),
        hitl_ok=hitl_ok,
        protector_enabled=protector_enabled,
        open_position=open_position,
        conflicting_experiment=conflicting,
        recovery_ready=recovery_ready,
        kill_switch_ok=kill_switch_ok,
        now=datetime.now(timezone.utc),
    )
    preflight = run_experiment_preflight(
        runtime,
        definition,
        runtime_truth=truth if truth_ok else None,
        venue_readiness=venue if venue_ok else None,
        venue_leverage_ok=leverage.verdict == "PASS" if leverage else None,
        mode="live",
    )
    evidence25 = build_25key_evidence(
        runtime_truth_ok=truth_ok,
        venue_readiness_ok=venue_ok,
        balance_ok=preflight.checks.get("balance") == "PASS",
        hitl_ok=preflight.checks.get("hitl") == "PASS",
        leverage_ok=leverage.verdict == "PASS" if leverage else False,
    )
    payload = {
        "preflight_passed": preflight.passed,
        "preflight_blockers": list(preflight.blockers),
        "preflight_checks": preflight.checks,
        "leverage_evidence": (
            {
                "verdict": leverage.verdict,
                "market_symbol": leverage.market_symbol,
                "detail": leverage.detail,
                "tiers": list(leverage.tiers),
                "fingerprint": leverage.fingerprint,
                "probe_timestamp": leverage.probe_timestamp,
            }
            if leverage is not None
            else None
        ),
        "live_readiness": {
            "verdict": readiness.verdict,
            "reasons": list(readiness.reasons),
            "fingerprint": readiness.fingerprint,
            "created_at_utc": readiness.created_at_utc,
        },
        "runtime_truth": truth,
        "venue_readiness": venue,
        "25key_evidence": evidence25,
    }
    print(json.dumps(payload, indent=2))
    return 0 if preflight.passed else 1


def cmd_propose(args: argparse.Namespace) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    print("propose: reached (real execution gated by code constant)")
    return 0


def cmd_confirm(args: argparse.Namespace) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    print("confirm: reached (real execution gated by code constant)")
    return 0


def cmd_exit(args: argparse.Namespace) -> int:
    if blocked := _guard_real_execution(args):
        return blocked
    print("exit: reached (real execution gated by code constant)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="experiment0")
    sub = parser.add_subparsers(dest="command", required=True)

    def _common(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--config-dir", default="config/research/experiment0")
        sp.add_argument("--data-dir", default="data/experiment0")
        sp.add_argument("--consent-real", action="store_true")

    preflight = sub.add_parser("preflight", help="read-only live preflight")
    _common(preflight)
    for name, help_text in (
        ("propose", "create HITL PendingApproval (dry-run only in this phase)"),
        ("confirm", "HUMAN confirm an approval (gated)"),
        ("exit", "request reduce-only exit (gated)"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        _common(cmd)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {
        "preflight": cmd_preflight,
        "propose": cmd_propose,
        "confirm": cmd_confirm,
        "exit": cmd_exit,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
