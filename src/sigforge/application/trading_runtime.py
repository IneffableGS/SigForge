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

from dataclasses import dataclass
from typing import Any

from sigforge.layer5_execution.recovery.ledger_recovery import LedgerRecoveryService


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
) -> list[dict]:
    """Reconcile UNKNOWN/SUBMITTING ledger entries against venue evidence."""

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
    service = LedgerRecoveryService(ledger, exchange, getattr(sf, "repository", None))
    if intent_id is not None:
        result = service.reconcile(intent_id, symbol=symbol)
        return [result.to_dict()] if result is not None else []
    return [r.to_dict() for r in service.reconcile_all()]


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
) -> dict:
    """Run ledger reconciliation then ExecutionTruthStartup for a trading runtime.

    Returns the runtime phase decision; the truth snapshot is persisted by
    ``ExecutionTruthStartup`` itself (unchanged Truth contract).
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
    ledger_results = run_ledger_recovery(sf)

    # Step 2: ExecutionTruthStartup (fill recovery -> position sync -> recon).
    from sigforge.contracts.trading_context import TradingMode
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
        }
    return {
        "phase": "blocked",
        "reason": (
            "startup recovery failed; execution truth unverified "
            f"(recovery_state={getattr(result.recovery_state, 'value', result.recovery_state)})"
        ),
        "truth_verified": False,
        "recovery_error": result.error,
        "ledger_results": ledger_results,
    }
