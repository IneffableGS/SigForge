"""Trading runtime startup state machine + recovery orchestration (WP-08B).

State model (derived from the persisted Execution Truth snapshot; there is no
second source of truth):

    STARTING -> CONFIG_LOADED -> RECOVERING -> READY | BLOCKED

READY   = truth_verified is True (recovery succeeded)
BLOCKED = truth unverified / recovery failed / pipeline incomplete (fail-closed)

The recovery runner wires:
  1. Ledger UNKNOWN/SUBMITTING reconciliation (venue evidence first)
  2. ExecutionTruthStartup (fill recovery -> position sync -> reconciliation)
"""

from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

from sigforge.layer5_execution.recovery.ledger_recovery import LedgerRecoveryService

logger = logging.getLogger(__name__)


def should_run_risk_halting(sf: Any) -> bool:
    """True when the trading runtime owns the Risk Rule Engine wiring (Task 2)."""

    settings = getattr(sf, "settings", None)
    if settings is None or getattr(settings, "profile_role", "") != "trading":
        return False
    if not getattr(settings.execution, "risk_halting_v0", False):
        return False
    if getattr(sf, "risk_state_service", None) is None:
        return False
    if getattr(sf, "repository", None) is None:
        return False
    return True


async def run_risk_halting_check(sf: Any) -> dict:
    """Run ONE Risk Rule Engine check (trusted-only, fail-closed).

    refresh(require_trusted=True) -> RiskRuleConfig.from_limits(risk yaml) ->
    RiskStateService.evaluate_and_enact(...) -> existing apply_risk_action.
    No hand-rolled threshold logic. Untrusted/error -> audit + skip (never
    auto-HALT on bad data).
    """

    base = {
        "kind": "skipped",
        "rule_id": None,
        "verdict": None,
        "kill_triggered": False,
        "reason": None,
        "mode": getattr(sf, "mode", ""),
    }
    audit = getattr(getattr(sf, "pipeline", None), "audit", None)

    def _log(kind: str, **extra) -> None:
        if audit is not None:
            audit.log_risk_halting(
                kind=kind,
                mode=base["mode"],
                **extra,
            )

    if not should_run_risk_halting(sf):
        return dict(base)

    from sigforge.core.config.center import ConfigCenter
    from sigforge.layer5_execution.risk.risk_rules import RiskRuleConfig
    from sigforge.layer5_execution.risk_state import RiskStateUntrustedError
    from sigforge.layer5_execution.safety.kill import KillSwitch

    svc = sf.risk_state_service
    config_dir = Path(getattr(sf, "config_dir", "config"))
    try:
        config = await asyncio.to_thread(
            lambda: RiskRuleConfig.from_mapping(
                ConfigCenter(str(config_dir)).load("sigforge_risk")
            )
        )
        snapshot = await asyncio.to_thread(
            lambda: svc.refresh(mode=base["mode"], require_trusted=True)
        )
    except RiskStateUntrustedError as exc:
        _log("untrusted_skip", reason=str(exc))
        return {**base, "kind": "untrusted_skip", "reason": str(exc)}
    except Exception as exc:  # noqa: BLE001 - refresh failure must not kill the loop
        _log("refresh_error", reason=repr(exc))
        return {**base, "kind": "refresh_error", "reason": repr(exc)}

    try:
        kill_switch = KillSwitch(sf.repository)
        decision, result = await asyncio.to_thread(
            lambda: svc.evaluate_and_enact(
                snapshot,
                config,
                kill_switch=kill_switch,
                emergency_flatten=None,
            )
        )
    except Exception as exc:  # noqa: BLE001 - evaluation failure must not kill the loop
        _log("evaluation_error", reason=repr(exc))
        return {**base, "kind": "evaluation_error", "reason": repr(exc)}

    kind = "halt" if result.kill_triggered else "noop"
    verdict = getattr(decision, "verdict", None)
    rule_id = getattr(decision, "rule_id", None)
    _log(
        kind,
        rule_id=rule_id,
        verdict=getattr(verdict, "value", verdict),
        kill_triggered=result.kill_triggered,
        reason=getattr(decision, "reason", ""),
    )
    return {
        **base,
        "kind": kind,
        "rule_id": rule_id,
        "verdict": getattr(verdict, "value", verdict),
        "kill_triggered": result.kill_triggered,
        "reason": getattr(decision, "reason", ""),
    }


class LiveStartupTruthError(RuntimeError):
    """MAINNET live startup Truth/Risk hardening failed (fail-closed).

    Raised before any TradeIntent / approval / order can be created when the
    single-shot ``trade --live`` path cannot verify MAINNET execution truth /
    reconciliation and a trusted Risk state.
    """


async def ensure_live_startup_truth_and_risk(sf: Any) -> None:
    """Force MAINNET Truth/Reconciliation + Risk refresh before live trading.

    Reuses the existing runtime components unchanged:
      * ``run_trading_startup_recovery`` - ledger reconciliation +
        ExecutionTruthStartup (truth verify / fill recovery / position sync);
      * ``run_risk_halting_check`` - RiskStateService.refresh with
        require_trusted=True + one-shot risk-rule evaluate_and_enact.

    Fail-closed: any truth / reconciliation / risk failure raises
    ``LiveStartupTruthError`` so the caller aborts before any intent /
    approval / order. No-op for non-live modes (callers gate on ``mode``).
    """
    if str(getattr(sf, "mode", "")).lower() != "live":
        return
    recovery = run_trading_startup_recovery(sf, venue_connected=True)
    if recovery.get("phase") != "ready" or recovery.get("truth_verified") is not True:
        raise LiveStartupTruthError(
            "MAINNET truth/reconciliation not verified: "
            f"{recovery.get('reason') or recovery.get('recovery_state') or 'blocked'}"
        )
    risk = await run_risk_halting_check(sf)
    if risk.get("kind") != "noop":
        raise LiveStartupTruthError(
            "MAINNET risk state not trusted / fail-closed: "
            f"kind={risk.get('kind')} "
            f"reason={risk.get('reason') or risk.get('error') or ''}"
        )
    # T2 Wave E (ADR-0515): cross-state invariants (I1-I4) fail-closed at startup
    # for a real execution pipeline. Non-execution harnesses are not enforceable
    # here (evaluate_runtime_invariants_for gates on ExecutionPipeline).
    from sigforge.application.cross_state_invariant import (
        evaluate_runtime_invariants_for,
    )

    verdict = evaluate_runtime_invariants_for(sf)
    if not verdict.ok:
        raise LiveStartupTruthError(
            "cross-state invariants not satisfied: " + "; ".join(verdict.reasons)
        )


async def ensure_live_venue_readiness(sf: Any) -> dict:
    """B3: layered MAINNET venue readiness before any live trading.

    Requires three consecutive full rounds of public exchangeInfo + read-only
    authenticated account + position-mode/position-risk probes. On success the
    adapter's ``hedge_mode`` is set from the venue's dualSidePosition so
    Hedge-mode order construction is correct. Fail-closed: raises
    ``LiveStartupTruthError`` before any intent / approval / order.
    """

    if str(getattr(sf, "mode", "")).lower() != "live":
        return {}
    pipeline = getattr(sf, "pipeline", None)
    exchange = getattr(pipeline, "exchange", None) if pipeline is not None else None
    if exchange is None:
        raise LiveStartupTruthError(
            "MAINNET venue readiness: no execution exchange available"
        )
    symbols = list(getattr(getattr(sf, "settings", None), "symbols", []) or [])
    if not symbols:
        raise LiveStartupTruthError(
            "MAINNET venue readiness: no configured symbols"
        )

    from sigforge.application.venue_readiness import run_venue_readiness

    report = await asyncio.to_thread(
        run_venue_readiness,
        exchange,
        symbols,
        required_rounds=3,
        budget=4,
    )
    if not report.ready:
        raise LiveStartupTruthError(
            f"MAINNET venue readiness failed: {report.detail}"
        )
    return report.to_dict()


async def run_periodic_risk_halting(
    sf: Any,
    *,
    interval_sec: int | None = None,
    sleep: Any | None = None,
    registry: Any = None,
    task_name: str = "periodic_risk_halting",
) -> None:
    """Periodic Risk Rule Engine loop (Task 2). Never blocks startup; a single
    failed check never terminates the loop; cancellable via task.cancel()."""

    if interval_sec is None:
        interval_sec = int(
            getattr(sf.settings.execution, "risk_check_interval_sec", 300)
        )
    interval = max(10, interval_sec)
    do_sleep = sleep or asyncio.sleep
    while True:
        try:
            await run_risk_halting_check(sf)
        except Exception:  # noqa: BLE001 - never kill the background task
            logger.exception("serve-trading: risk halting tick failed")
            if registry is not None:
                registry.exception(task_name)
        try:
            from sigforge.application.cross_state_invariant import (
                evaluate_runtime_invariants_for,
            )

            verdict = evaluate_runtime_invariants_for(sf)
            if not verdict.ok:
                logger.warning(
                    "periodic cross-state invariant violation: %s", verdict.reasons
                )
        except Exception:  # noqa: BLE001 - never kill the background task
            logger.exception("serve-trading: cross-state invariant tick failed")
            if registry is not None:
                registry.exception(task_name)
        if registry is not None:
            registry.tick(task_name)
        await do_sleep(interval)


def build_lifecycle_authority(sf: Any):
    """Build the single lifecycle/exit authority from an app runtime.

    Returns (ExitController, ExitTriggerEvaluator). The controller owns the
    PositionManager; the bridge attaches protector/flatten notifications into
    request_exit; the evaluator drives manager-owned exit triggers.
    """
    from sigforge.application.strategy_engine.exit_controller import ExitController
    from sigforge.application.strategy_engine.exit_triggers import (
        ExitTriggerEvaluator,
        LifecycleBridge,
    )

    pipeline = getattr(sf, "pipeline", None)
    controller = ExitController(oms=getattr(pipeline, "oms", None) if pipeline is not None else None)
    bridge = LifecycleBridge(controller)
    protector = getattr(pipeline, "protector", None) if pipeline is not None else None
    if protector is not None:
        protector.lifecycle_observer = bridge.notify
        ef = getattr(protector, "emergency_flatten", None)
        if ef is not None:
            ef.lifecycle_observer = bridge.notify
    return controller, ExitTriggerEvaluator(controller)


async def run_periodic_lifecycle_exit_checks(
    evaluator: Any,
    *,
    interval_sec: int = 60,
    sleep: Any | None = None,
) -> None:
    """Periodic manager-owned exit trigger polling. Never kills the runtime."""
    interval = max(10, int(interval_sec))
    do_sleep = sleep or asyncio.sleep
    while True:
        try:
            evaluator.run_exit_checks()
        except Exception:  # noqa: BLE001 - a tick must never kill the runtime
            logger.exception("lifecycle exit checks tick failed")
        await do_sleep(interval)


@dataclass(frozen=True)
class TradingRuntimeState:
    phase: str  # "ready" | "blocked"
    reason: str
    truth_verified: bool | None = None
    recovery_error: str | None = None

    def to_dict(self) -> dict:
        return {
            "phase": self.phase,
            "reason": self.reason,
            "truth_verified": self.truth_verified,
            "recovery_error": self.recovery_error,
        }


def evaluate_trading_runtime_state(repository: Any) -> TradingRuntimeState:
    """Derive the trading runtime phase from the persisted truth snapshot.

    Fail-closed: missing repository / missing truth / unverified truth -> BLOCKED.
    """

    if repository is None:
        return TradingRuntimeState(
            phase="blocked",
            reason="no repository (execution runtime not available)",
            truth_verified=False,
        )
    truth = repository.load_execution_truth_state()
    if truth is None:
        return TradingRuntimeState(
            phase="blocked",
            reason="execution truth state missing; startup recovery required",
            truth_verified=False,
        )
    verified = truth.get("truth_verified") is True
    if verified:
        return TradingRuntimeState(
            phase="ready",
            reason="execution truth verified",
            truth_verified=True,
        )
    return TradingRuntimeState(
        phase="blocked",
        reason=(
            "execution truth unverified "
            f"(recovery_state={truth.get('recovery_state') or 'unknown'}; "
            f"opens_blocked={truth.get('opens_blocked')})"
        ),
        truth_verified=False,
        recovery_error=truth.get("error"),
    )


def runtime_blocked_reason(sf: Any) -> str | None:
    """Return the BLOCKED reason for a trading profile, else None.

    Analysis/observation profiles are never gated by the trading runtime.
    """

    settings = getattr(sf, "settings", None)
    if settings is None or getattr(settings, "profile_role", "") != "trading":
        return None
    state = evaluate_trading_runtime_state(getattr(sf, "repository", None))
    return state.reason if state.phase == "blocked" else None


def run_ledger_recovery(
    sf: Any,
    *,
    intent_id: str | None = None,
    symbol: str | None = None,
    min_submitting_age_sec: int = 60,
) -> list[dict]:
    """Reconcile UNKNOWN/SUBMITTING ledger entries against venue evidence.

    ``min_submitting_age_sec`` gates SUBMITTING entries only (F-1): entries
    younger than the grace period are left untouched so an in-flight submit
    can never be marked FAILED by a venue query racing it. UNKNOWN entries are
    reconciled regardless of age (fail-closed semantics unchanged).
    """

    pipeline = getattr(sf, "pipeline", None)
    ledger = getattr(pipeline, "submission_ledger", None)
    exchange = getattr(pipeline, "exchange", None)
    if ledger is None or exchange is None:
        return [
            {
                "intent_id": intent_id,
                "previous_state": "n/a",
                "resolved_state": None,
                "evidence": "submission ledger or exchange not wired",
                "error": "recovery not wired",
            }
        ]
    service = LedgerRecoveryService(
        ledger,
        exchange,
        getattr(sf, "repository", None),
        min_submitting_age_sec=min_submitting_age_sec,
    )
    if intent_id is not None:
        result = service.reconcile(intent_id, symbol=symbol)
        return [result.to_dict()] if result is not None else []
    return [r.to_dict() for r in service.reconcile_all()]


def should_run_ledger_reconciliation(sf: Any) -> bool:
    """True when the runtime owns a submission ledger and periodic
    reconciliation is meaningful (trading profile + flag ON)."""

    settings = getattr(sf, "settings", None)
    if settings is None:
        return False
    if getattr(settings, "profile_role", "") != "trading":
        return False
    if not getattr(settings.execution, "submission_ledger_v0", False):
        return False
    pipeline = getattr(sf, "pipeline", None)
    if pipeline is None:
        return False
    return getattr(pipeline, "submission_ledger", None) is not None


def should_run_fill_recovery(sf: Any) -> bool:
    """True when the runtime owns a wired FillRecovery (recovery_v0 + components)."""

    settings = getattr(sf, "settings", None)
    if settings is None:
        return False
    if getattr(settings, "profile_role", "") != "trading":
        return False
    pipeline = getattr(sf, "pipeline", None)
    if pipeline is None:
        return False
    if not getattr(pipeline, "recovery_v0", False):
        return False
    return getattr(pipeline, "fill_recovery", None) is not None


async def run_periodic_ledger_reconciliation(
    sf: Any,
    *,
    interval_sec: int,
    sleep: Any = asyncio.sleep,
    registry: Any = None,
    task_name: str = "periodic_ledger_reconciliation",
) -> None:
    """Background loop reconciling UNKNOWN/SUBMITTING ledger entries.

    Only invokes the existing fail-safe reconciliation path (venue evidence
    required; venue failure / ambiguity leaves entries untouched). Never
    mutates execution/risk/safety state and never re-submits.
    """

    interval = max(10, int(interval_sec))
    while True:
        await sleep(interval)
        try:
            results = await asyncio.to_thread(
                run_ledger_recovery,
                sf,
                min_submitting_age_sec=60,
            )
        except Exception:  # noqa: BLE001 - a tick must never kill the runtime
            logger.exception("periodic ledger reconciliation tick failed")
            if registry is not None:
                registry.exception(task_name)
            continue
        if results:
            logger.info(
                "periodic ledger reconciliation: processed %s entries",
                len(results),
            )
        if registry is not None:
            registry.tick(task_name)


async def run_periodic_fill_recovery(
    sf: Any,
    *,
    interval_sec: int = 300,
    sleep: Any = asyncio.sleep,
    registry: Any = None,
    task_name: str = "periodic_fill_recovery",
) -> None:
    """Background loop consuming SUBMITTED orders via the existing FillRecovery.

    Resolves the awaiting_fill_recovery evidence gap: a reduce-only cleanup that
    succeeded on the venue but had no fill price in the response leaves the OMS
    order SUBMITTED. This loop re-runs the existing recovery path (venue fill
    evidence -> OMS.record_fill, idempotent under fill_immutable_v0). Never
    creates orders, never re-submits, never touches execution/risk/safety.
    """

    interval = max(60, int(interval_sec))
    while True:
        await sleep(interval)
        try:
            pipeline = getattr(sf, "pipeline", None)
            if pipeline is None or not getattr(pipeline, "recovery_v0", False):
                continue
            fill_recovery = getattr(pipeline, "fill_recovery", None)
            if fill_recovery is None:
                continue
            recovered = await asyncio.to_thread(
                fill_recovery.recover_open_orders
            )
            if recovered:
                logger.info(
                    "periodic fill recovery: recovered %s fill(s)",
                    recovered,
                )
        except Exception:  # noqa: BLE001 - a tick must never kill the runtime
            logger.exception("periodic fill recovery tick failed")
            if registry is not None:
                registry.exception(task_name)
            continue
        if registry is not None:
            registry.tick(task_name)


def write_startup_heartbeat(
    sf: Any,
    *,
    status: str = "recovering",
) -> Any | None:
    """Write a one-shot startup heartbeat BEFORE recovery (WP-08D F1).

    The lifespan heartbeat loop only starts once uvicorn serves; without this
    write, the watchdog would see the service as heartbeat-missing during the
    (potentially long) startup-recovery window. This is observability only:
    it never gates or mutates execution/risk/safety state.
    """

    data_dir = getattr(sf, "data_dir", None)
    if data_dir is None:
        return None
    from pathlib import Path

    from sigforge.application.runtime_health import (
        build_heartbeat_payload,
        write_heartbeat,
    )

    path = Path(data_dir) / "health" / "sigforge_heartbeat.json"
    payload = build_heartbeat_payload(sf, process_status=status)
    return write_heartbeat(payload, path)


def run_trading_startup_recovery(
    sf: Any,
    *,
    venue_connected: bool = True,
    sleep: Callable[[float], None] | None = None,
) -> dict:
    """Run ledger reconciliation then ExecutionTruthStartup for a trading runtime.

    G3-R: when the venue fetch fails transiently at startup (e.g. the machine's
    VPN tunnel is not yet ready after a reboot), the reconciliation is retried
    with a bounded schedule (see ``recovery_resilience``). Retries are audited;
    the first and last error are preserved; a final failure still leaves the
    runtime fail-closed (phase=blocked, truth unverified). Returns the runtime
    phase decision; the truth snapshot is persisted by ``ExecutionTruthStartup``
    itself (unchanged Truth contract).
    """

    pipeline = getattr(sf, "pipeline", None)
    if pipeline is None:
        return {
            "phase": "blocked",
            "reason": "execution pipeline not configured",
            "ledger_results": [],
        }
    if not getattr(pipeline, "recovery_v0", False):
        return {
            "phase": "blocked",
            "reason": "recovery_v0 disabled; startup recovery not wired",
            "ledger_results": [],
        }
    oms = getattr(pipeline, "oms", None)
    position_sync = getattr(pipeline, "position_sync", None)
    fill_recovery = getattr(pipeline, "fill_recovery", None)
    if oms is None or position_sync is None or fill_recovery is None:
        return {
            "phase": "blocked",
            "reason": "recovery components not wired (oms/position_sync/fill_recovery)",
            "ledger_results": [],
        }

    # Step 1: ledger UNKNOWN/SUBMITTING reconciliation (venue evidence first).
    # Startup runs in a fresh process (no in-flight submits), so the F-1 age
    # gate is disabled here to preserve the exact WP-08B startup semantics.
    ledger_results = run_ledger_recovery(sf, min_submitting_age_sec=0)

    # Step 2: ExecutionTruthStartup (fill recovery -> position sync -> recon).
    from sigforge.contracts.trading_context import TradingMode
    from sigforge.application.recovery_resilience import (
        classify_recovery_error,
        max_attempts_for,
        retry_delays_for,
    )
    from sigforge.layer5_execution.truth.startup import ExecutionTruthStartup

    settings = getattr(sf, "settings", None)
    immutable = bool(
        settings
        and getattr(settings, "execution", None)
        and getattr(settings.execution, "fill_immutable_v0", False)
    )
    symbols = list(getattr(settings, "symbols", ()) or ()) if settings else []
    startup = ExecutionTruthStartup(
        oms=oms,
        position_sync=position_sync,
        fill_recovery=fill_recovery,
        mode=TradingMode(str(getattr(sf, "mode", "testnet"))),
        immutable_fills_enabled=immutable,
        position_fetch_mode="futures_position",
        position_mode="net_one_way",
    )
    audit = getattr(pipeline, "audit", None)
    do_sleep = sleep or time.sleep

    attempt = 1
    first_error: str | None = None
    last_error: str | None = None
    error_class = "unknown"
    while True:
        result = startup.run(
            configured_universe=symbols,
            venue_connected=venue_connected,
        )
        if result.truth_verified:
            return {
                "phase": "ready",
                "reason": "startup recovery complete; execution truth verified",
                "truth_verified": True,
                "ledger_results": ledger_results,
                "retry_attempts": attempt,
                "error_class": error_class,
                "first_error": first_error,
                "last_error": last_error,
            }
        if result.error_exc is None:
            # Persistent reconciliation mismatch (no transient venue error):
            # fail immediately -- never consume the retry budget, never emit
            # recovery_retry (waiting cannot change a state mismatch).
            return {
                "phase": "blocked",
                "reason": (
                    "startup recovery failed; execution truth unverified "
                    f"(recovery_state={getattr(result.recovery_state, 'value', result.recovery_state)})"
                ),
                "truth_verified": False,
                "recovery_error": result.error,
                "error_class": "mismatch",
                "retry_attempts": attempt,
                "first_error": result.error,
                "last_error": result.error,
                "ledger_results": ledger_results,
            }
        last_error = result.error or (
            f"{type(result.error_exc).__name__}: {result.error_exc}"
            if result.error_exc is not None
            else None
        )
        if first_error is None:
            first_error = last_error
        error_class = classify_recovery_error(result.error_exc).value
        max_attempts = max_attempts_for(
            classify_recovery_error(result.error_exc)
        )
        if attempt >= max_attempts:
            if audit is not None:
                audit.log_recovery_retry(
                    attempt=attempt,
                    max_attempts=max_attempts,
                    error_class=error_class,
                    delay_sec=0.0,
                    error=last_error or "",
                    final=True,
                )
            return {
                "phase": "blocked",
                "reason": (
                    "startup recovery failed; execution truth unverified "
                    f"(recovery_state={getattr(result.recovery_state, 'value', result.recovery_state)})"
                ),
                "truth_verified": False,
                "recovery_error": result.error,
                "error_class": error_class,
                "retry_attempts": attempt,
                "first_error": first_error,
                "last_error": last_error,
                "ledger_results": ledger_results,
            }
        delays = retry_delays_for(classify_recovery_error(result.error_exc))
        delay = float(delays[min(attempt - 1, len(delays) - 1)])
        if audit is not None:
            audit.log_recovery_retry(
                attempt=attempt,
                max_attempts=max_attempts,
                error_class=error_class,
                delay_sec=delay,
                error=last_error or "",
                final=False,
            )
        do_sleep(delay)
        attempt += 1


def should_run_truth_healing(sf: Any) -> bool:
    """True when the runtime owns a trading pipeline and truth healing applies."""

    settings = getattr(sf, "settings", None)
    if settings is None or getattr(settings, "profile_role", "") != "trading":
        return False
    pipeline = getattr(sf, "pipeline", None)
    if pipeline is None or not getattr(pipeline, "recovery_v0", False):
        return False
    if getattr(pipeline, "oms", None) is None or getattr(sf, "repository", None) is None:
        return False
    return True


async def run_periodic_truth_healing(
    sf: Any,
    *,
    min_interval_sec: int = 300,
    max_per_hour: int = 3,
    sleep: Any | None = None,
    now_fn: Callable[[], float] | None = None,
    registry: Any = None,
    task_name: str = "periodic_truth_healing",
) -> None:
    """Controlled self-healing for a failed truth reconciliation (G3-R).

    Re-runs the SAME startup-recovery path (``run_trading_startup_recovery``,
    including its bounded retry) when the persisted truth state is unverified,
    at most every ``min_interval_sec`` and at most ``max_per_hour`` times per
    rolling hour. Never bypasses startup recovery / reconciliation; any final
    failure keeps the runtime fail-closed (opens_blocked=true). Each attempt is
    audited via ``recovery_heal``.
    """

    interval = max(60, int(min_interval_sec))
    do_sleep = sleep or asyncio.sleep
    now = now_fn or time.monotonic
    attempts: list[float] = []
    while True:
        await do_sleep(interval)
        if registry is not None:
            registry.tick(task_name)
        if not should_run_truth_healing(sf):
            continue
        try:
            truth = (sf.repository.load_execution_truth_state() or {})
        except Exception:  # noqa: BLE001
            if registry is not None:
                registry.exception(task_name)
            continue
        if truth.get("truth_verified") is True:
            continue
        ts = now()
        attempts = [t for t in attempts if ts - t < 3600.0]
        if len(attempts) >= max_per_hour:
            continue
        if attempts and ts - attempts[-1] < float(interval):
            continue
        attempts.append(ts)
        try:
            recovery = await asyncio.to_thread(run_trading_startup_recovery, sf)
        except Exception as exc:  # noqa: BLE001
            logger.exception("serve-trading: truth healing tick failed")
            if registry is not None:
                registry.exception(task_name, exc)
            recovery = {"phase": "error", "error": str(exc)}
        audit = getattr(getattr(sf, "pipeline", None), "audit", None)
        if audit is not None:
            audit.log_recovery_heal(
                phase=recovery.get("phase", "error"),
                error_class=recovery.get("error_class") or "unknown",
                error=recovery.get("last_error")
                or recovery.get("recovery_error")
                or recovery.get("error")
                or "",
                attempts_in_hour=len(attempts),
            )
        logger.info(
            "serve-trading: truth healing attempt phase=%s attempts_in_hour=%s",
            recovery.get("phase"),
            len(attempts),
        )
        if recovery.get("phase") == "ready":
            logger.info("serve-trading: truth healing recovered to READY")
