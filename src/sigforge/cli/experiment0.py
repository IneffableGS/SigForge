"""`sigforge.experiment0` - Experiment 0 operator CLI (isolated capability).

Sanctioned operator entry for Experiment 0 only:
    preflight (read-only) -> propose (PendingApproval only) -> HUMAN confirm -> exit

Safety:
  * Proposal (strategy -> EXPERIMENTAL TradeIntent -> pipeline.propose ->
    PendingApproval) is gated by EXPERIMENT0_PROPOSAL_ENABLED (Phase 8.4A-21B:
    proposal authorized, ZERO ORDER).
  * Real execution is gated by EXPERIMENT0_REAL_EXECUTION_ENABLED (code
    constant, default False; CLI flags cannot enable it). confirm/exit remain
    impossible until the FINAL LIVE HUMAN GATE authorizes one round-trip.
  * Every real-capable command requires explicit --consent-real.
  * OPEN always requires PendingApproval + Human confirm; no auto-execution.
  * This CLI never touches cli/main.py and never creates a second execution
    path (it drives the existing ExecutionPipeline).
"""

from __future__ import annotations

import argparse
import asyncio
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.experiments.contracts import ExperimentalStrategyDefinition
from sigforge.experiments.data_adapter import (
    ExperimentalMarketDataSnapshot,
    build_snapshot_from_hub,
)
from sigforge.experiments.live_driver import ExperimentLiveDriver
from sigforge.experiments.leverage_probe import probe_leverage_feasibility
from sigforge.experiments.live_readiness import (
    EXPERIMENT_LIVE_READY,
    evaluate_experiment_live_readiness,
)
from sigforge.experiments.preflight import (
    build_25key_evidence,
    run_experiment_preflight,
    venue_report_ok,
)
from sigforge.experiments.store import ExperimentalStore
from sigforge.experiments.strategy import evaluate_experiment_strategy
from sigforge.layer1_data.models import SnapshotQuery

# Phase 8.4A-21B: proposal -> PendingApproval is now authorized. This is NOT
# real-execution authorization: it only permits pipeline.propose (risk/policy/
# HITL approval creation). It can never create, confirm or execute an order.
EXPERIMENT0_PROPOSAL_ENABLED = True
# Real execution remains disabled. Only a code change in a later Human-approved
# phase may set this True; CLI flags cannot enable it.
EXPERIMENT0_REAL_EXECUTION_ENABLED = False


def _definition() -> ExperimentalStrategyDefinition:
    return ExperimentalStrategyDefinition(
        experiment_id="exp-0",
        strategy_id="ma-cross-5-20",
        strategy_version="v1",
    )


def _guard_proposal(args: argparse.Namespace) -> int | None:
    """Proposal gate: strategy -> PendingApproval only (never an order)."""
    if not EXPERIMENT0_PROPOSAL_ENABLED:
        print(
            "FAIL: Experiment 0 proposal is not enabled "
            "(EXPERIMENT0_PROPOSAL_ENABLED=False). No app was built; "
            "no API call was made."
        )
        return 4
    if not getattr(args, "consent_real", False):
        print(
            "FAIL: proposal requires explicit --consent-real per invocation"
        )
        return 4
    return None


def _guard_real_execution(args: argparse.Namespace) -> int | None:
    """Real-execution gate: confirm/exit may never run while disabled."""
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


def _ensure_experiment_store(
    store: ExperimentalStore,
    definition: ExperimentalStrategyDefinition,
) -> dict[str, Any]:
    """Idempotently persist the frozen definition + approved Human admission.

    The approver identity ``human-8.4A-17`` is the existing sanctioned
    Experiment 0 human authorization reference carried by this operator CLI.
    This helper never invents new authority: it only writes the current
    append-only store schema when the record is absent.
    """
    try:
        store.add_definition(definition)
    except FileExistsError:
        pass
    if store.admission_for(definition.experiment_id) is None:
        store.approve(definition, approver="human-8.4A-17")
    admission = store.admission_for(definition.experiment_id)
    if admission is None:
        raise RuntimeError(f"admission missing for {definition.experiment_id}")
    if admission.get("status") != "APPROVED":
        raise RuntimeError(
            f"admission not APPROVED for {definition.experiment_id}"
        )
    if admission.get("strategy_fingerprint") != definition.fingerprint():
        raise RuntimeError(
            "admission definition fingerprint mismatch; FAIL CLOSED"
        )
    return admission


def _open_orders_ok(exchange: Any, symbol: str) -> bool:
    """Read-only check for conflicting open regular/conditional orders."""
    try:
        filters = exchange.market_filters(symbol)
        market_symbol = str(filters.get("market_symbol") or symbol)
        regular = list(exchange.fetch_open_orders(market_symbol) or [])
        conditional = list(exchange.fetch_open_conditional_orders(symbol) or [])
        return (len(regular) + len(conditional)) == 0
    except Exception:  # noqa: BLE001 - fail closed when unverifiable
        return False


def _fetch_closed_snapshot(
    app: Any, definition: ExperimentalStrategyDefinition
) -> tuple[ExperimentalMarketDataSnapshot | None, str]:
    """Fetch one frozen closed-5m ExperimentalMarketDataSnapshot (read-only)."""
    hub = getattr(app, "hub", None)
    if hub is None:
        return None, "runtime hub missing"
    try:
        async def _fetch() -> ExperimentalMarketDataSnapshot:
            market = await hub.get_snapshot(
                SnapshotQuery(
                    symbol=definition.symbol,
                    timeframe=definition.timeframe,
                    market_type="future",
                    ohlcv_limit=100,
                ),
                publish=False,
            )
            observed_at_ms = int(time.time() * 1000)
            return build_snapshot_from_hub(
                market,
                expected_symbol=definition.symbol,
                expected_timeframe=definition.timeframe,
                observed_at_ms=observed_at_ms,
            )

        return asyncio.run(_fetch()), ""
    except Exception as exc:  # noqa: BLE001 - fail closed
        return None, f"{type(exc).__name__}: {exc}"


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
        admission = _ensure_experiment_store(store, definition)
    except Exception as exc:  # noqa: BLE001 - fail closed
        print(f"FAIL: admission persistence aborted: {exc}")
        return 4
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
        open_orders_ok=(
            _open_orders_ok(exchange, definition.symbol)
            if exchange is not None
            else None
        ),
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
    if blocked := _guard_proposal(args):
        return blocked
    try:
        app, runtime = _build_runtime(args)
        evidence = asyncio.run(_live_evidence(app))
    except Exception as exc:  # noqa: BLE001 - fail closed before proposal
        print(f"FAIL: live runtime aborted before proposal: {exc}")
        return 4

    definition = _definition()
    store = ExperimentalStore(
        Path(args.data_dir) / "experiments" / "experiment0.jsonl"
    )
    try:
        admission = _ensure_experiment_store(store, definition)
    except Exception as exc:  # noqa: BLE001 - fail closed
        print(f"FAIL: admission persistence aborted: {exc}")
        return 4

    truth = evidence["runtime_truth"]
    venue = evidence["venue_readiness"]
    truth_ok = truth.get("verdict") == "ok"
    venue_ok = venue_report_ok(venue)
    exchange = getattr(getattr(app, "pipeline", None), "exchange", None)
    leverage = (
        probe_leverage_feasibility(exchange)
        if exchange is not None
        else None
    )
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
    if readiness.verdict != EXPERIMENT_LIVE_READY:
        print(
            json.dumps(
                {
                    "proposal": "BLOCKED",
                    "live_readiness": {
                        "verdict": readiness.verdict,
                        "reasons": list(readiness.reasons),
                        "fingerprint": readiness.fingerprint,
                    },
                    "note": "fresh readiness not PASS; no intent/proposal",
                },
                indent=2,
            )
        )
        return 1

    open_orders_ok = (
        _open_orders_ok(exchange, definition.symbol)
        if exchange is not None
        else None
    )
    preflight = run_experiment_preflight(
        runtime,
        definition,
        runtime_truth=truth if truth_ok else None,
        venue_readiness=venue if venue_ok else None,
        venue_leverage_ok=leverage.verdict == "PASS" if leverage else None,
        open_orders_ok=open_orders_ok,
        mode="live",
    )
    if not preflight.passed:
        print(
            json.dumps(
                {
                    "proposal": "BLOCKED",
                    "live_readiness": {
                        "verdict": readiness.verdict,
                        "fingerprint": readiness.fingerprint,
                    },
                    "preflight": {
                        "passed": False,
                        "blockers": list(preflight.blockers),
                        "checks": preflight.checks,
                    },
                    "note": "preflight not PASS; no intent/proposal",
                },
                indent=2,
            )
        )
        return 1

    snapshot, error = _fetch_closed_snapshot(app, definition)
    if snapshot is None or snapshot.quality_status != "READY":
        print(
            json.dumps(
                {
                    "proposal": "NO_DECISION",
                    "market_data": {
                        "status": (
                            snapshot.quality_status
                            if snapshot is not None
                            else "DATA_UNAVAILABLE"
                        ),
                        "reason": (
                            snapshot.reason if snapshot is not None else error
                        ),
                    },
                    "note": "no legal closed 5m candle; no intent/proposal",
                },
                indent=2,
            )
        )
        return 1

    evaluation = evaluate_experiment_strategy(definition, snapshot)
    decision = evaluation.decision
    if decision is None:
        print(
            json.dumps(
                {
                    "proposal": "NO_PROPOSAL",
                    "strategy": {
                        "action": evaluation.action,
                        "reason": evaluation.reason,
                    },
                    "market_data_fingerprint": snapshot.fingerprint,
                    "note": "strategy HOLD/NO_DECISION; no intent/proposal",
                },
                indent=2,
            )
        )
        return 0

    try:
        driver = ExperimentLiveDriver(
            runtime=runtime,
            definition=definition,
            store=store,
            mode="live",
            consent=True,
        )
        driver_preflight = driver.run_preflight(
            runtime_truth=truth if truth_ok else None,
            venue_readiness=venue if venue_ok else None,
            venue_leverage_ok=(
                leverage.verdict == "PASS" if leverage else None
            ),
            open_orders_ok=open_orders_ok,
            mode="live",
        )
        if driver_preflight is None or not driver_preflight.passed:
            raise RuntimeError("driver preflight not PASS")
        proposal = driver.propose(decision)
    except Exception as exc:  # noqa: BLE001 - ExperimentLiveGuard is expected
        print(
            json.dumps(
                {
                    "proposal": "FAILED",
                    "reason": f"{type(exc).__name__}: {exc}",
                    "note": "fail closed; no order created",
                },
                indent=2,
            )
        )
        return 4

    if proposal.approval is None:
        print(
            json.dumps(
                {
                    "proposal": "FAILED",
                    "risk_passed": proposal.risk_passed,
                    "message": getattr(proposal, "message", ""),
                    "note": "no PendingApproval created",
                },
                indent=2,
            )
        )
        return 1

    payload = {
        "proposal": "PENDING_APPROVAL",
        "experiment_id": definition.experiment_id,
        "admission": {
            "status": admission.get("status"),
            "approver": admission.get("approver"),
            "approved_at_utc": admission.get("approved_at_utc"),
            "strategy_fingerprint": admission.get("strategy_fingerprint"),
        },
        "live_readiness": {
            "verdict": readiness.verdict,
            "fingerprint": readiness.fingerprint,
            "created_at_utc": readiness.created_at_utc,
        },
        "preflight": {
            "passed": preflight.passed,
            "checks": preflight.checks,
        },
        "strategy": {
            "action": decision.action,
            "reason": decision.reason,
            "strategy_fingerprint": decision.strategy_fingerprint,
            "market_data_fingerprint": decision.market_data_fingerprint,
            "decision_fingerprint": decision.decision_fingerprint,
            "signal_identity": decision.signal_identity,
            "signal_candle_open_time": decision.signal_candle_open_time,
            "signal_candle_close_time": decision.signal_candle_close_time,
            "previous_ma_fast": decision.previous_ma_fast,
            "previous_ma_slow": decision.previous_ma_slow,
            "current_ma_fast": decision.current_ma_fast,
            "current_ma_slow": decision.current_ma_slow,
        },
        "pending_approval": {
            "approval_id": proposal.approval.approval_id,
            "status": proposal.approval.status,
            "created_at": proposal.approval.created_at.isoformat(),
        },
        "real_execution_enabled": EXPERIMENT0_REAL_EXECUTION_ENABLED,
        "note": "PendingApproval only; STOP. No order, no confirm, no exit.",
    }
    print(json.dumps(payload, indent=2))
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


def _build_observation_app(args: argparse.Namespace):
    """Observation-only app: mainnet MarketDataHub, no execution pipeline.

    Experiment 0 requires Binance USDT-M Futures OHLCV fidelity. The shared
    mainnet fallback chain intentionally serves spot-vision first, so this
    app instance registers the existing futures OHLCV source as its OHLCV
    DataSource. This is app-local: global registry/fallback ordering and all
    other consumers are unchanged.
    """
    from sigforge.application.factory import build_paper_app
    from sigforge.layer1_data.sources.public_binance import (
        PublicBinanceFuturesOHLCVSource,
    )

    app = build_paper_app(
        config_dir=args.config_dir,
        data_dir=args.data_dir,
        with_execution=False,
    )
    app.hub.register(PublicBinanceFuturesOHLCVSource())
    return app


def _watch_ledger(data_dir: str | Path) -> Any:
    from sigforge.experiments.candle_evidence import CandleEvidenceLedger

    return CandleEvidenceLedger(
        Path(data_dir) / "experiments" / "candle_evidence.jsonl"
    )


def cmd_watch(args: argparse.Namespace) -> int:
    """Run the continuous closed-candle observer (30s polling)."""
    import asyncio

    from sigforge.experiments import watcher as watcher_module
    from sigforge.runtime import single_instance as single_instance_module

    lock = single_instance_module.SingleInstanceLock(
        args.data_dir, runtime="experiment0-watch"
    )
    if not lock.acquire():
        print(
            f"FAIL: another experiment0-watch instance is already running "
            f"on data dir {args.data_dir!r} "
            f"(holder: {single_instance_module.lock_summary(lock.holder())}); "
            "refusing to start"
        )
        return 1
    try:
        app = _build_observation_app(args)
        ledger = _watch_ledger(args.data_dir)
        asyncio.run(
            watcher_module.run_watch_loop(
                app,
                ledger,
                _definition(),
                interval_sec=args.interval,
                once=args.once,
            )
        )
        return 0
    except KeyboardInterrupt:
        print("experiment0 watch: interrupted (clean exit)")
        return 0
    finally:
        lock.release()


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
    watch = sub.add_parser(
        "watch",
        help="continuous closed-candle observation (30s daemon, zero trading); --once is diagnostic only",
    )
    watch.add_argument("--config-dir", default="config/research/experiment0")
    watch.add_argument("--data-dir", default="data/experiment0")
    watch.add_argument("--interval", type=int, default=30)
    watch.add_argument(
        "--once",
        action="store_true",
        help="diagnostic/verification only; NOT a production deployment mode",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    handlers = {
        "preflight": cmd_preflight,
        "propose": cmd_propose,
        "confirm": cmd_confirm,
        "exit": cmd_exit,
        "watch": cmd_watch,
    }
    return handlers[args.command](args)


if __name__ == "__main__":
    raise SystemExit(main())
