"""SigForge app assembly ? L5 execution pipeline assembly (D020 behavior-neutral split)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from sigforge.application.factory_paths import _resolve_signal_bridge_path
from sigforge.core.config.errors import validate_recovery_risk_guard_interlock
from sigforge.core.config.settings import SigForgeSettings
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.fallback.controller import NativeFallbackController
from sigforge.layer5_execution.pipeline import ExecutionPipeline
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.repository import Repository


def _build_execution_pipeline(
    exchange,
    repository: Repository,
    limits,
    settings: SigForgeSettings,
    *,
    audit_dir: Path,
    live_capital_min: Decimal | None = None,
    live_capital_max: Decimal | None = None,
    live_trading: bool = False,
    mode: str = "paper",
    data_dir: Path | None = None,
    evaluation_ledger: EvaluationLedger | None = None,
) -> ExecutionPipeline:
    validate_recovery_risk_guard_interlock(
        recovery_v0=settings.execution.recovery_v0,
        risk_guard_v0=settings.execution.risk_guard_v0,
        mode=mode,
    )
    # Task 2: single RiskStateService per app; the SAME instance is wired as
    # RiskGuard's decision provider and exposed on the pipeline/app.
    from sigforge.layer5_execution.risk_state import RiskStateService

    risk_state_service = RiskStateService(
        repository, exchange, symbols=settings.symbols
    )
    execution_backend = settings.execution.backend
    signal_bridge: SignalBridge | None = None
    native_fallback: NativeFallbackController | None = None
    bridge_dir = data_dir or audit_dir.parent
    if execution_backend in {"paper", "freqtrade"}:
        signal_bridge = SignalBridge(_resolve_signal_bridge_path(settings, bridge_dir))
    if execution_backend == "freqtrade":
        if settings.execution.native_fallback.enabled:
            native_fallback = NativeFallbackController(settings.execution.native_fallback)
    ft = settings.execution.freqtrade
    wl_path = bridge_dir / ft.whitelist_path
    pipeline = ExecutionPipeline(
        exchange,
        repository,
        limits,
        audit_dir=audit_dir,
        live_capital_min=live_capital_min,
        live_capital_max=live_capital_max,
        live_trading=live_trading,
        execution_backend=execution_backend,
        signal_bridge=signal_bridge,
        native_fallback=native_fallback,
        data_dir=bridge_dir,
        whitelist_enabled=execution_backend == "freqtrade" and ft.whitelist_enabled,
        whitelist_path=wl_path,
        evaluation_ledger=evaluation_ledger,
        use_order_command=settings.execution.use_order_command,
        policy_spine_v1=settings.execution.policy_spine_v1,
        risk_split_v0=settings.execution.risk_split_v0,
        trading_state_v0=settings.execution.trading_state_v0,
        oms_truth_strict=settings.execution.oms_truth_strict,
        oms_lifecycle_v0=settings.execution.oms_lifecycle_v0,
        fill_immutable_v0=settings.execution.fill_immutable_v0,
        approval_expired_v0=settings.execution.approval_expired_v0,
        risk_guard_v0=settings.execution.risk_guard_v0,
        risk_rules_v0=settings.execution.risk_rules_v0,
        risk_decision_provider=risk_state_service.latest_decision,
        kill_switch_v0=settings.execution.kill_switch_v0,
        execution_quote_v0=settings.execution.execution_quote_v0,
        execution_quote_max_age_ms=settings.execution.execution_quote_max_age_ms,
        mode=mode,
        auto_close_reduce=settings.execution.auto_close_reduce,
        auto_confirm_modes=list(settings.execution.auto_confirm_modes),
        native_alpha_projection_v0=settings.execution.native_alpha_projection_v0,
        capital_thin_limits_v0=settings.execution.capital_thin_limits_v0,
        capital_thin_limits=settings.capital_thin_limits,
        recovery_v0=settings.execution.recovery_v0,
        submission_ledger_v0=settings.execution.submission_ledger_v0,
    )
    pipeline.risk_state_service = risk_state_service
    if data_dir is not None:
        from sigforge.application.outcome_compensation import (
            SQLiteOutcomeCompensationQueue,
        )

        pipeline.compensation_queue = SQLiteOutcomeCompensationQueue(
            data_dir / "outcome_compensation.db"
        )
    return pipeline
