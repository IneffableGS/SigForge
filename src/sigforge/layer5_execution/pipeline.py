from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable

from sigforge.audit.logger import AuditLogger
from sigforge.contracts.adapters.policy_verdict import build_policy_verdict
from sigforge.contracts.adapters.risk_to_verdict import to_risk_verdict
from sigforge.contracts.execution import (
    OrderResult,
    PendingApproval,
    RiskCheckResult,
    RiskContext,
)
from sigforge.contracts.execution_quote import ExecutionQuote
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.order_lifecycle import OrderStatus, can_transition
from sigforge.contracts.policy import PolicyVerdict, PortfolioSizingResult, RiskVerdict
from sigforge.contracts.trading_context import TradingContext, TradingMode
from sigforge.contracts.trading_state import TradingState
from sigforge.core.events.catalog import EventType
from sigforge.core.events.envelope import EventEnvelope
from sigforge.layer5_execution.approval import ApprovalManager
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.layer5_execution.exchange.execution_quotes import (
    DEFAULT_EXECUTION_QUOTE_MAX_AGE_MS,
    fetch_execution_quote,
)
from sigforge.layer5_execution.fallback.controller import FallbackDecision, NativeFallbackController
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.order_command_factory import (
    from_intent_and_policy,
)
from sigforge.layer5_execution.portfolio.engine import PortfolioEngine, PositionSizer
from sigforge.layer5_execution.position_ops import REDUCE_FRACTION
from sigforge.layer5_execution.protector import Protector
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.recovery.position_sync import PositionSync
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.guard import RiskGuard
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.approval_policy import requires_approval
from sigforge.layer5_execution.submission.ledger import IntentSubmissionLedger
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.persistence.repository import Repository

if TYPE_CHECKING:
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger_projector import DecisionLedgerProjector


@dataclass
class ProposalResult:
    intent: TradeIntent | None
    approval: PendingApproval | None
    risk_passed: bool
    risk_reasons: list[str]
    auto_result: OrderResult | None = None
    message: str = ""


def _protection_metadata(result: OrderResult) -> dict:
    """Protection metadata from an OrderResult for canonical position projection."""
    return {
        "stop_loss_order_id": result.stop_loss_order_id,
        "take_profit_order_ids": (
            [result.take_profit_order_id] if result.take_profit_order_id else []
        ),
        "stop_loss_price": result.stop_loss_price,
        "take_profit_price": result.take_profit_price,
        "leverage": result.leverage,
        "liquidation_price": result.liquidation_price,
    }


class ExecutionPipeline:
    def __init__(
        self,
        exchange: ExchangeClient,
        repository: Repository,
        limits: RiskLimits,
        audit_dir: str | Path = "data/audit",
        *,
        live_capital_min: Decimal | None = None,
        live_capital_max: Decimal | None = None,
        live_trading: bool = False,
        execution_backend: str = "paper",
        signal_bridge: SignalBridge | None = None,
        expected_edge_bps: float = 0.0,
        native_fallback: NativeFallbackController | None = None,
        data_dir: str | Path = "data",
        whitelist_enabled: bool = False,
        whitelist_path: str | Path | None = None,
        evaluation_ledger: EvaluationLedger | None = None,
        oms_truth_strict: bool = False,
        oms_lifecycle_v0: bool = False,
        fill_immutable_v0: bool = False,
        approval_expired_v0: bool = False,
        risk_guard_v0: bool = False,
        kill_switch_v0: bool = False,
        execution_quote_v0: bool = False,
        execution_quote_max_age_ms: int = DEFAULT_EXECUTION_QUOTE_MAX_AGE_MS,
        mode: str = "paper",
        auto_close_reduce: bool = True,
        auto_confirm_modes: list[str] | None = None,
        ledger_projector: DecisionLedgerProjector | None = None,
        trading_context: TradingContext | None = None,
        execution_quote: ExecutionQuote | None = None,
        native_alpha_projection_v0: bool = False,
        capital_thin_limits_v0: bool = False,
        capital_thin_limits=None,
        recovery_v0: bool = False,
        protector_stops_v0: bool = False,
        risk_rules_v0: bool = False,
        risk_decision_provider: Callable[[], Any] | None = None,
        ops_block_open_v0: bool = False,
        submission_ledger_v0: bool = False,
        execution_provenance_v0: bool = False,
        arrival_bbo_store: Any | None = None,
        preauth_evaluator: Callable[[TradeIntent, str], Any] | None = None,
    ) -> None:
        self.exchange = exchange
        self.repo = repository
        self._live_trading = live_trading
        # C1-FZ-003: policy spine is the sole execution path, unconditional.
        # trading_state_v0 retired — TradingState is always carried in context.
        # M3 S5: adapter accept ≠ Filled; strict raises on violating after-exec paths.
        self.oms_truth_strict = bool(oms_truth_strict)
        # HG12-C-LIVE-EXECUTION-TRUTH: venue execution provenance + arrival-BBO
        # binding (B3) at the execution seam. Default OFF so existing runtimes
        # behave exactly as before; when OFF every provenance value stays NULL.
        self.execution_provenance_v0 = bool(execution_provenance_v0)
        self._arrival_bbo_store = arrival_bbo_store
        # HG-RC2-AUTONOMOUS-1214-FZ: opt-in fail-closed pre-authorization
        # evaluator injected from application layer (default None = unchanged).
        self._preauth_evaluator = preauth_evaluator
        self._last_preauth_decision: Any = None
        # WP-03: OMS lifecycle + immutable fills — default OFF (G01-B unchanged).
        self.oms_lifecycle_v0 = bool(oms_lifecycle_v0)
        self.fill_immutable_v0 = bool(fill_immutable_v0)
        # WP-04: HITL matrix + expired terminal — default OFF (G01-B unchanged).
        self.approval_expired_v0 = bool(approval_expired_v0)
        # WP-05: RiskGuard / PositionSizer / Kill Switch — default OFF (G01-B unchanged).
        self.risk_guard_v0 = bool(risk_guard_v0)
        self.kill_switch_v0 = bool(kill_switch_v0)
        # Phase 3F: Protector protective-stop escalation ? default OFF (zero regression).
        self.protector_stops_v0 = bool(protector_stops_v0)
        # Risk Rule Engine wiring (Task 2): RiskGuard consumes the latest
        # RiskStateService decision to block opens when risk_rules_v0 is ON.
        self.risk_rules_v0 = bool(risk_rules_v0)
        self._risk_decision_provider = risk_decision_provider
        self.ops_block_open_v0 = bool(ops_block_open_v0)
        self.execution_quote_v0 = bool(execution_quote_v0)
        self.execution_quote_max_age_ms = int(execution_quote_max_age_ms)
        self.mode = mode or "paper"
        self.auto_close_reduce = bool(auto_close_reduce)
        self.auto_confirm_modes = auto_confirm_modes
        # TradingContext: factory binds via ModeRuntime when mode_runtime_v0 ON.
        self.trading_context = trading_context
        if self.trading_context is not None:
            from sigforge.application.emergency_gate import (
                hydrate_trading_context_from_safety,
            )

            hydrate_trading_context_from_safety(self.trading_context, repository)
        self.execution_quote = execution_quote
        self.native_alpha_projection_v0 = bool(native_alpha_projection_v0)
        self.capital_thin_limits_v0 = bool(capital_thin_limits_v0)
        self.capital_thin_limits = capital_thin_limits
        self.recovery_v0 = bool(recovery_v0)
        self.submission_ledger_v0 = bool(submission_ledger_v0)
        self.submission_ledger = (
            IntentSubmissionLedger(Path(data_dir) / "submission_ledger.db")
            if self.submission_ledger_v0
            else None
        )
        # Per-order fill sequence for unique fill_id under lifecycle/immutable flags.
        self._fill_seq_by_order: dict[str, int] = {}
        self.spine_events: list[str] = []
        # Optional: project spine EventTypes into DecisionLedger (existing projector).
        self.ledger_projector = ledger_projector
        self._spine_correlation_id: str | None = None
        self.last_policy_verdict: PolicyVerdict | None = None
        self._last_risk_pre: RiskVerdict | None = None
        self._last_sizing: PortfolioSizingResult | None = None
        self._last_risk_post: RiskVerdict | None = None
        self.execution_backend = execution_backend
        self.signal_bridge = signal_bridge
        self.expected_edge_bps = expected_edge_bps
        self.native_fallback = native_fallback
        self.data_dir = Path(data_dir)
        self.whitelist_enabled = whitelist_enabled
        self.whitelist_path = Path(whitelist_path) if whitelist_path else self.data_dir / "freqtrade_whitelist.json"
        self.evaluation_ledger = evaluation_ledger
        self.store = ExecutionStore(repository, approval_timeout_sec=limits.approval_timeout_sec)
        # TradingState machinery stays on via kill_switch_v0 (safety semantics
        # preserved; trading_state_v0 retired in C1-FZ-003).
        use_trading_state = self.kill_switch_v0
        self.risk_engine = RiskEngine(
            limits,
            live_capital_min=live_capital_min or Decimal("100"),
            live_capital_max=live_capital_max or Decimal("500"),
            use_split=False,
            use_trading_state=use_trading_state,
        )
        self.oms = OrderManagementSystem(
            exchange,
            self.risk_engine,
            repository=repository,
            oms_lifecycle_v0=self.oms_lifecycle_v0,
            fill_immutable_v0=self.fill_immutable_v0,
        )
        if self.recovery_v0:
            self.position_sync = PositionSync(
                self.oms,
                recovery_v0=True,
                mode=self.mode,
            )
            self.fill_recovery = FillRecovery(
                self.oms,
                exchange,
                recovery_v0=True,
            )
        else:
            self.position_sync = None
            self.fill_recovery = None
        def _ops_block_open() -> bool:
            if repository is None:
                return False
            import json as _json
            raw = repository.get_state("ops_health", "")
            if not raw:
                return False
            try:
                return bool(_json.loads(raw).get("block_open"))
            except (ValueError, TypeError):
                return False

        ops_provider = _ops_block_open if self.ops_block_open_v0 else None
        self.risk_guard = RiskGuard(
            self.risk_engine,
            kill_switch_v0=self.kill_switch_v0,
            risk_rules_v0=self.risk_rules_v0,
            risk_decision_provider=self._risk_decision_provider,
            execution_quote_v0=self.execution_quote_v0,
            recovery_v0=self.recovery_v0,
            position_sync=self.position_sync,
            capital_thin_limits_v0=self.capital_thin_limits_v0,
            capital_thin_limits=self.capital_thin_limits,
            repository=repository,
            ops_block_open_provider=ops_provider,
        )
        # Phase 2B-2: seed Safety NORMAL once if absent (not a resume from HALT).
        if repository is not None and repository.load_safety_state() is None:
            from sigforge.layer5_execution.safety import SafetyStateMachine

            SafetyStateMachine(repository)
        self.portfolio_engine = PortfolioEngine()
        self.position_sizer = PositionSizer(
            self.portfolio_engine,
            execution_quote_v0=self.execution_quote_v0,
        )
        self.approval_manager = ApprovalManager(
            self.store,
            mode=self.mode,
            approval_expired_v0=self.approval_expired_v0,
            auto_close_reduce=self.auto_close_reduce,
            auto_confirm_modes=self.auto_confirm_modes,
        )
        self.audit = AuditLogger(audit_dir)
        protector_kill_switch = None
        protector_flatten = None
        if self.protector_stops_v0 and execution_backend == "native":
            from sigforge.layer5_execution.safety import EmergencyFlatten, KillSwitch

            protector_kill_switch = KillSwitch(repository)
            protector_flatten = EmergencyFlatten(repository, exchange, oms=self.oms)
        self.protector = Protector(
            exchange,
            repository,
            signal_bridge=signal_bridge,
            execution_backend=execution_backend,
            resolve_engine_target=self._protector_engine_target,
            kill_switch=protector_kill_switch,
            emergency_flatten=protector_flatten,
            protector_stops_v0=self.protector_stops_v0,
            oms=self.oms,
        )

    def _protector_engine_target(self) -> str:
        from sigforge.layer5_execution.bridge.schema import EngineTarget

        if not self._uses_freqtrade_bridge():
            return EngineTarget.NATIVE
        fallback = self._evaluate_fallback()
        if fallback.should_fallback:
            return EngineTarget.NATIVE
        return EngineTarget.FREQTRADE

    def run_protector(self, *, trace_id: str | None = None) -> dict:
        report = self.protector.run_once()
        self.audit.log_protector(report, trace_id=trace_id)
        return report

    def _record_invariant_block(
        self,
        intent,
        verdict,
        *,
        trace_id: str | None = None,
        approval_id: str | None = None,
    ) -> None:
        """Record a cross-state invariant block to the evaluation ledger (if any)."""
        if self.evaluation_ledger is None:
            return
        try:
            ref = (
                intent.intent_id
                if intent is not None
                else approval_id or trace_id or "?"
            )
            self.evaluation_ledger.append(
                trace_id=trace_id or ref,
                symbol=getattr(intent, "symbol", "") if intent is not None else "",
                kind="cross_state_invariant_block",
                payload={
                    "mode": self.mode,
                    "violated": verdict.violated,
                    "reasons": verdict.reasons,
                    "opens_blocked": True,
                },
            )
        except Exception:  # noqa: BLE001 - ledger is observational, never blocks
            pass

    def list_pending(self) -> list[PendingApproval]:
        return self.approval_manager.list_pending()

    def _evaluate_preauth(self, intent: TradeIntent) -> bool:
        """Fail-closed consultation of the optional pre-authorization evaluator."""
        if self._preauth_evaluator is None:
            self._last_preauth_decision = None
            return False
        try:
            verdict = self._preauth_evaluator(intent, self.mode)
        except Exception:  # noqa: BLE001 - fail-closed back to HITL
            self._last_preauth_decision = None
            return False
        self._last_preauth_decision = verdict
        return bool(getattr(verdict, "allowed", False))

    def _requires_approval(self, intent: TradeIntent) -> bool:
        preauthorized = self._evaluate_preauth(intent)
        return requires_approval(
            intent.intent_type,
            mode=self.mode,
            approval_expired_v0=self.approval_expired_v0,
            auto_close_reduce=self.auto_close_reduce,
            auto_confirm_modes=self.auto_confirm_modes,
            preauthorized=preauthorized,
        )

    def _enforce_live_invariants_before_auto_execute(
        self, intent: TradeIntent, *, trace_id: str | None = None
    ) -> list[str] | None:
        """Enforce ADR-0515 I6 on live pre-authorized auto-execute paths."""
        if str(self.mode or "").strip().lower() != "live":
            return None
        from sigforge.application.cross_state_invariant import (
            evaluate_live_execution_invariants,
        )

        verdict = evaluate_live_execution_invariants(
            self,
            intent_type=intent.intent_type,
        )
        if not verdict.ok:
            self._record_invariant_block(
                verdict,
                ref=intent.intent_id,
                intent=intent,
                trace_id=trace_id,
            )
            return list(verdict.reasons)
        return None

    def _context(self, intent: TradeIntent) -> RiskContext:
        equity = self.exchange.fetch_balance_usdt()
        price = self.exchange.fetch_ticker_price(intent.symbol)
        halted = self.store.circuit_breaker.trading_halted
        # TradingState is always carried (C1-FZ-003); REDUCING via context override.
        trading_state = TradingState.HALTED if halted else TradingState.NORMAL
        return RiskContext(
            equity_usdt=equity,
            current_price=price,
            open_position_count=self.store.open_position_count,
            daily_pnl_pct=self.store.daily_pnl_pct,
            pending_approval_symbols=self.store.pending_symbols(),
            trading_halted=halted,
            trading_state=trading_state,
            api_failures=self.store.circuit_breaker.api_failure_count,
            live_trading=self._live_trading,
        )

    def _open_position_for(self, intent: TradeIntent):
        return self.repo.get_open_position_for_symbol(intent.symbol)

    def _uses_freqtrade_bridge(self) -> bool:
        return self.execution_backend == "freqtrade" and self.signal_bridge is not None

    def _bridge_pending_stats(self) -> tuple[int, float]:
        if self.signal_bridge is None:
            return 0, 0.0
        pending = self.signal_bridge.list_pending(engine_target="freqtrade")
        if not pending:
            return 0, 0.0
        now = datetime.now(timezone.utc)
        oldest_age = 0.0
        for row in pending:
            created_raw = row.get("created_at")
            if not created_raw:
                continue
            try:
                created = datetime.fromisoformat(str(created_raw))
                if created.tzinfo is None:
                    created = created.replace(tzinfo=timezone.utc)
                age = (now - created.astimezone(timezone.utc)).total_seconds()
                oldest_age = max(oldest_age, age)
            except ValueError:
                continue
        return len(pending), oldest_age

    def _evaluate_fallback(self) -> FallbackDecision:
        if self.native_fallback is None or not self._uses_freqtrade_bridge():
            return FallbackDecision(False, "", False)
        from sigforge.application.freqtrade_worker import get_heartbeat_path

        self.native_fallback.sync_heartbeat_file(get_heartbeat_path(self.data_dir))
        pending_count, oldest_age = self._bridge_pending_stats()
        decision = self.native_fallback.evaluate(
            pending_count=pending_count,
            oldest_pending_age_sec=oldest_age,
        )
        if decision.should_fallback and self.native_fallback.consume_notification():
            self.audit.log_alert(
                "native_fallback_active",
                {
                    "reason": decision.reason,
                    "allow_open": decision.allow_open,
                    "pending_count": pending_count,
                    "oldest_pending_age_sec": oldest_age,
                    "execution_engine": "native_fallback",
                },
            )
        return decision

    def _deny_dry_run_real_submit(self) -> OrderResult | None:
        ctx = self.trading_context
        if ctx is None:
            return None
        if ctx.mode == TradingMode.DRY_RUN and not ctx.allow_real_order:
            return OrderResult(success=False, message="[DRY_RUN] real submit denied")
        return None

    def _mark_execution_outcome(
        self,
        intent: TradeIntent,
        result: OrderResult,
        *,
        exception: BaseException | None = None,
    ) -> None:
        """Record the submission ledger outcome after an OMS/bridge attempt.

        success 鈫?SUBMITTED; timeout-class failures 鈫?UNKNOWN (must reconcile
        before retry); other failures 鈫?FAILED (safe to retry).
        """
        if self.submission_ledger is None:
            return
        if result.success:
            self.submission_ledger.mark_submitted(
                intent.intent_id,
                client_order_id=result.client_order_id or intent.intent_id,
                exchange_order_id=result.exchange_order_id or result.order_id,
            )
            return
        text = f"{result.message or ''} {exception or ''}".lower()
        if exception is not None or "timeout" in text or "timed out" in text:
            self.submission_ledger.mark_unknown(
                intent.intent_id,
                reason=f"exchange outcome unknown: {result.message or exception}",
            )
            return
        self.submission_ledger.mark_failed(
            intent.intent_id,
            reason=result.message or "oms rejected intent",
        )

    def _claim_submission(self, intent: TradeIntent) -> bool:
        """Single-flight claim + mark_submitting for the unified execution seam (U2-R)."""
        if self.submission_ledger is None:
            return True
        if not self.submission_ledger.claim(intent):
            return False
        self.submission_ledger.mark_submitting(intent.intent_id)
        return True

    def _execute_native_fallback(
        self,
        intent: TradeIntent,
        context: RiskContext,
        fallback: FallbackDecision,
        *,
        approval_id: str | None,
        confirm_price: Decimal | None,
        trace_id: str | None,
    ) -> OrderResult:
        """Close-only native fallback execution (NativeFallbackController, U2-R preserved)."""
        if not self.native_fallback or not self.native_fallback.allow_intent(
            intent.intent_type.value, fallback
        ):
            if self.submission_ledger is not None:
                self.submission_ledger.mark_failed(
                    intent.intent_id,
                    reason="native fallback rejected intent",
                )
            return OrderResult(
                success=False,
                message=f"native fallback active (close-only): rejected {intent.intent_type.value}",
            )
        open_position = self._open_position_for(intent)
        try:
            result = self.oms.execute_intent(
                intent,
                context,
                confirm_price=confirm_price,
                open_position=open_position,
                trading_context=self.trading_context,
            )
        except Exception as exc:  # noqa: BLE001
            if self.submission_ledger is not None:
                self.submission_ledger.mark_unknown(
                    intent.intent_id,
                    reason=f"exchange outcome unknown: {exc}",
                )
            raise
        self._mark_execution_outcome(intent, result)
        self.audit.log_execution(approval_id, result, trace_id=trace_id)
        if result.success:
            self._after_execution(intent, result, open_position, trace_id=trace_id)
        return result

    @staticmethod
    def _bridge_side(intent: TradeIntent) -> str:
        if intent.intent_type in {IntentType.OPEN_LONG, IntentType.ADD}:
            return "long"
        if intent.intent_type == IntentType.OPEN_SHORT:
            return "short"
        return "neutral"

    def _capture_benchmark_prices(self) -> dict[str, float]:
        out: dict[str, float] = {}
        for symbol in ("BTC/USDT", "ETH/USDT"):
            try:
                out[symbol] = float(self.exchange.fetch_ticker_price(symbol))
            except Exception:  # noqa: BLE001
                continue
        return out

    def _intent_to_bridge(
        self,
        intent: TradeIntent,
        *,
        trace_id: str | None,
        expected_edge_bps: float,
        regime: str = "",
    ) -> int:
        size_pct = float(intent.entry.size_pct_equity) if intent.entry else 0.0
        stop_loss_pct = float(intent.exit.stop_loss_pct) if intent.exit else None
        take_profit_pct = float(intent.exit.take_profit_pct) if intent.exit else None
        signal_price = float(self.exchange.fetch_ticker_price(intent.symbol))
        return self.signal_bridge.insert_intent(  # type: ignore[union-attr]
            trace_id=trace_id or intent.intent_id,
            symbol=intent.symbol,
            intent_type=intent.intent_type.value,
            side=self._bridge_side(intent),
            size_pct_equity=size_pct,
            stop_loss_pct=stop_loss_pct,
            take_profit_pct=take_profit_pct,
            confidence=intent.confidence,
            regime=regime,
            expected_edge_bps=expected_edge_bps,
            engine_target="freqtrade",
            metadata={
                "agent_votes": intent.agent_votes,
                "thesis_summary": intent.thesis_summary,
                "signal_price": signal_price,
                "benchmark_prices_at_signal": self._capture_benchmark_prices(),
            },
        )

    @staticmethod
    def _freqtrade_queued_result(intent: TradeIntent) -> OrderResult:
        # success=True means adapter accepted/enqueued — not OMS fill truth (ADR-0206).
        return OrderResult(
            success=True,
            message="queued for freqtrade (adapter accept, not filled)",
            client_order_id=intent.intent_id,
        )

    @staticmethod
    def _is_adapter_acceptance_only(result: OrderResult) -> bool:
        """True when OrderResult is enqueue/accept without fill economics."""
        if not result.success:
            return False
        if result.fill_price is not None and result.amount is not None:
            return False
        msg = (result.message or "").lower()
        return (
            "queued" in msg
            or "accepted" in msg
            or "not filled" in msg
            or result.fill_price is None
            or result.amount is None
        )

    def _queue_freqtrade_intent(
        self,
        intent: TradeIntent,
        *,
        trace_id: str | None,
        regime: str = "",
    ) -> OrderResult:
        from sigforge.layer5_execution.bridge.whitelist import (
            intent_allowed_by_whitelist,
            load_whitelist,
        )

        snapshot = None
        if self.whitelist_enabled:
            snapshot = load_whitelist(self.whitelist_path)
        if not intent_allowed_by_whitelist(
            intent.intent_type.value,
            intent.symbol,
            snapshot,
            enabled=self.whitelist_enabled,
        ):
            return OrderResult(
                success=False,
                message=f"symbol {intent.symbol} not in freqtrade whitelist",
                client_order_id=intent.intent_id,
            )
        self._intent_to_bridge(
            intent,
            trace_id=trace_id,
            expected_edge_bps=self.expected_edge_bps,
            regime=regime,
        )
        return self._freqtrade_queued_result(intent)

    def _bridge_fill_side(self, intent: TradeIntent, open_position) -> str:
        if open_position and intent.intent_type in {
            IntentType.CLOSE,
            IntentType.FORCE_REDUCE,
            IntentType.REVERSE,
        }:
            return open_position.side
        return self._bridge_side(intent)

    def _mirror_paper_fill_to_bridge(
        self,
        intent: TradeIntent,
        result: OrderResult,
        open_position,
        *,
        trace_id: str | None,
        bridge_side: str,
    ) -> None:
        if self.signal_bridge is None or self.execution_backend != "paper":
            return

        from sigforge.layer5_execution.bridge.schema import EngineTarget, FillEngine

        size_pct = float(intent.entry.size_pct_equity) if intent.entry else 0.0
        stop_loss_pct = float(intent.exit.stop_loss_pct) if intent.exit else None
        take_profit_pct = float(intent.exit.take_profit_pct) if intent.exit else None
        signal_price = float(self.exchange.fetch_ticker_price(intent.symbol))
        signal_intent_id = self.signal_bridge.insert_intent(
            trace_id=trace_id or intent.intent_id,
            symbol=intent.symbol,
            intent_type=intent.intent_type.value,
            side=bridge_side,
            size_pct_equity=size_pct,
            stop_loss_pct=stop_loss_pct,
            take_profit_pct=take_profit_pct,
            confidence=intent.confidence,
            regime="",
            expected_edge_bps=self.expected_edge_bps,
            engine_target=EngineTarget.PAPER,
            metadata={
                "agent_votes": intent.agent_votes,
                "thesis_summary": intent.thesis_summary,
                "signal_price": signal_price,
                "expected_price": signal_price,
                "entry_price": float(open_position.entry_price) if open_position else None,
                "benchmark_prices_at_signal": self._capture_benchmark_prices(),
            },
        )
        self.signal_bridge.insert_fill(
            signal_intent_id=signal_intent_id,
            trace_id=trace_id or intent.intent_id,
            engine=FillEngine.PAPER,
            fill_price=float(result.fill_price or 0),
            amount=float(result.amount or 0),
            fee_usdt=0.0,
            slippage_bps=0.0,
            success=result.success,
            raw={
                "order_id": result.order_id,
                "client_order_id": result.client_order_id,
                "expected_price": signal_price,
            },
        )
        self.signal_bridge.consume(signal_intent_id)
        if self.evaluation_ledger is not None:
            from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService

            FillIngestService(
                self.signal_bridge,
                self.evaluation_ledger,
                repository=self.repo,
            ).ingest_pending()

    def _after_execution(
        self,
        intent: TradeIntent,
        result: OrderResult,
        open_position,
        *,
        trace_id: str | None = None,
    ) -> None:
        # Adapter accept/enqueue must never open positions or record fills.
        if self._is_adapter_acceptance_only(result):
            if self.oms_truth_strict:
                raise ValueError(
                    "oms_truth_strict: adapter acceptance is not a fill "
                    f"(message={result.message!r})"
                )
            return
        if result.success and result.fill_price and result.amount:
            self._record_fill(intent, result, open_position, trace_id=trace_id)
        # WP-03 flag ON: Position is derived from fills; skip ad-hoc mutation path.
        if self.oms_lifecycle_v0 or self.fill_immutable_v0:
            if result.success and result.fill_price and result.amount:
                self.oms.recompute_position(intent.symbol)
            return
        if not result.success:
            return
        if intent.intent_type == IntentType.CLOSE and open_position is not None:
            self.repo.close_position(open_position.position_id)
            return
        if intent.intent_type == IntentType.FORCE_REDUCE and open_position is not None:
            remaining = open_position.size - (result.amount or Decimal("0"))
            if remaining <= 0:
                self.repo.close_position(open_position.position_id)
            else:
                self.repo.update_position_size(open_position.position_id, remaining)
            return
        if intent.intent_type == IntentType.REVERSE and open_position is not None:
            self.repo.close_position(open_position.position_id)
            self.repo.recompute_position(
                intent.symbol,
                protection=_protection_metadata(result),
            )
            return
        self.repo.recompute_position(intent.symbol, protection=_protection_metadata(result))

    def _record_fill(
        self,
        intent: TradeIntent,
        result: OrderResult,
        open_position,
        *,
        trace_id: str | None = None,
    ) -> None:
        """Pipeline OMS-plane fill writer — delegates persistence to OMS.record_fill."""
        from sigforge.layer5_execution.position_ops import entry_side_for_intent, exit_side_for

        if result.fill_price is None:
            # Fail-closed: venue fill truth is unresolved. Do not persist a
            # synthetic/quote fill; fill-recovery reconciles the real venue
            # execution later.
            return

        if open_position and intent.intent_type in {IntentType.CLOSE, IntentType.FORCE_REDUCE, IntentType.REVERSE}:
            side = exit_side_for(open_position)
        else:
            side = entry_side_for_intent(intent.intent_type, open_position) or "buy"

        realized = None
        if open_position and intent.intent_type in {
            IntentType.CLOSE,
            IntentType.FORCE_REDUCE,
        }:
            qty = result.amount or open_position.size
            if open_position.side == "long":
                realized = (result.fill_price - open_position.entry_price) * qty
            else:
                realized = (open_position.entry_price - result.fill_price) * qty

        fill_id = self._allocate_fill_id(intent, result)
        self._mirror_paper_fill_to_bridge(
            intent,
            result,
            open_position,
            trace_id=trace_id,
            bridge_side=self._bridge_fill_side(intent, open_position),
        )
        provenance, arrival_binding = self._resolve_execution_truth_provenance(
            intent, result, open_position, side=side
        )
        self.oms.record_fill(
            fill_id=str(fill_id),
            symbol=intent.symbol,
            side=side,
            amount=result.amount or Decimal("0"),
            price=result.fill_price,
            fee_usdt=result.fee_usdt,
            intent_type=intent.intent_type.value,
            trace_id=trace_id or intent.intent_id,
            realized_pnl=realized,
            venue_trade_id=provenance.get("venue_trade_id"),
            venue_filled_at=provenance.get("venue_filled_at"),
            fee_source=provenance.get("fee_source", ""),
            arrival_bbo_observation_id=arrival_binding.get("observation_id", ""),
            arrival_bbo_received_at=arrival_binding.get("received_at", ""),
            arrival_slippage_bps=arrival_binding.get("slippage_bps"),
        )
        if self.oms_lifecycle_v0:
            lifecycle_id = result.internal_order_id
            if lifecycle_id and self.oms.repository is not None:
                current = self.oms.repository.get_order_status(lifecycle_id)
                if current is not None and current != OrderStatus.FILLED:
                    if can_transition(current, OrderStatus.FILLED):
                        self.oms.transition_order(lifecycle_id, OrderStatus.FILLED)
        if self.native_alpha_projection_v0 and self.evaluation_ledger is not None:
            from sigforge.application.outcome import build_outcome
            from sigforge.layer7_evolution.alpha.native_projection import (
                project_native_outcome_to_live_alpha,
            )

            outcome = build_outcome(
                trace_id or intent.intent_id,
                intent,
                result,
            )
            project_native_outcome_to_live_alpha(
                self.evaluation_ledger,
                outcome,
                fill_id=str(fill_id),
                order=result,
                trading_context=self.trading_context,
                mode=self.mode,
            )

    def _resolve_execution_truth_provenance(
        self,
        intent: TradeIntent,
        result: OrderResult,
        open_position: Any | None,
        *,
        side: str,
    ) -> tuple[dict[str, Any], dict[str, Any]]:
        """Resolve venue provenance + the arrival-BBO (B3) binding for one fill.

        Both halves are opt-in and strictly fail-closed: with the flags OFF every
        value stays empty (persisted as NULL), and a missing / stale / future /
        foreign / fixture-backed observation yields NO binding instead of a zero
        slippage.

        Timestamp semantics (HG12-B + HG12-C), kept deliberately separate:

        * ``arrival_reference_at`` - the LOCAL time at which this execution
          result reached the execution seam. It is the arrival clock used for the
          BBO lookup (``observation.local_receive_time <= arrival_reference_at``),
          never the venue execution time;
        * ``venue_filled_at`` - the venue execution timestamp, carried separately;
        * ``execution_fills.filled_at`` - unchanged: the local persistence clock.
        """
        provenance: dict[str, Any] = {}
        binding: dict[str, Any] = {}

        resolver = getattr(self.exchange, "resolve_execution_provenance", None)
        if self.execution_provenance_v0 and callable(resolver):
            try:
                resolved = resolver(
                    intent.symbol, result.order_id or result.exchange_order_id
                )
            except Exception:  # noqa: BLE001 - unresolved venue truth stays UNKNOWN
                resolved = None
            if isinstance(resolved, dict):
                provenance = resolved

        store = self._arrival_bbo_store
        if store is None:
            return provenance, binding

        arrival_reference_at = (
            datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"
        )
        position_side = "long" if str(side).lower() == "buy" else "short"
        leg_role = "ENTRY"
        if open_position is not None:
            position_side = str(getattr(open_position, "side", position_side))
            if intent.intent_type in {
                IntentType.CLOSE,
                IntentType.FORCE_REDUCE,
                IntentType.REVERSE,
            }:
                leg_role = "EXIT"
        try:
            from sigforge.application.bbo_live_collector import (
                MAX_STALENESS_MS as BBO_MAX_STALENESS_MS,
            )
            from sigforge.application.bbo_live_collector import (
                VENUE as BBO_VENUE,
            )
            from sigforge.application.bbo_live_collector import (
                bind_fill_arrival_by_receive_time,
            )

            slippage = bind_fill_arrival_by_receive_time(
                store,
                fill_id=f"{result.order_id or result.exchange_order_id}:{side}",
                symbol=intent.symbol,
                venue=BBO_VENUE,
                side=position_side,
                leg_role=leg_role,
                fill_time_utc=arrival_reference_at,
                fill_price=result.fill_price,
                max_staleness_ms=BBO_MAX_STALENESS_MS,
            )
        except Exception:  # noqa: BLE001 - a binding failure is never a zero cost
            slippage = None
        if slippage is not None and slippage.attributed:
            binding = {
                "observation_id": slippage.observation_id,
                "received_at": slippage.benchmark_received_at,
                "slippage_bps": slippage.slippage_bps,
            }
        return provenance, binding

    def _allocate_fill_id(self, intent: TradeIntent, result: OrderResult) -> str:
        """Stable fill_id: legacy order_id when flags OFF; per-fill unique when ON."""
        if result.trade_id:
            return str(result.trade_id)
        legacy = result.order_id or result.client_order_id or f"fill-{intent.intent_id}"
        if not (self.fill_immutable_v0 or self.oms_lifecycle_v0):
            return str(legacy)
        order_key = result.order_id or result.client_order_id or intent.intent_id
        seq = self._next_fill_seq(str(order_key))
        return f"{order_key}:{seq}"

    def _next_fill_seq(self, order_key: str) -> int:
        n = self._fill_seq_by_order.get(order_key, 0) + 1
        self._fill_seq_by_order[order_key] = n
        return n

    def _resolve_spine_correlation(
        self, intent: TradeIntent | None, trace_id: str | None
    ) -> str | None:
        if intent is not None and intent.correlation_id:
            return intent.correlation_id
        if trace_id:
            return trace_id
        if intent is not None:
            return intent.intent_id
        return None

    def _spine_emit(
        self,
        event_type: EventType | str,
        *,
        payload: dict | None = None,
    ) -> None:
        value = event_type.value if isinstance(event_type, EventType) else str(event_type)
        self.spine_events.append(value)
        if self.ledger_projector is None or not self._spine_correlation_id:
            return
        envelope = EventEnvelope(
            event_type=value,
            correlation_id=self._spine_correlation_id,
            producer="layer5_execution.pipeline",
            schema_version="v1",
            payload=dict(payload or {}),
        )
        self.ledger_projector.project_sync(envelope)

    def _record_spine_verdict(self, verdict: PolicyVerdict) -> None:
        self.last_policy_verdict = verdict
        self._spine_emit(
            EventType.POLICY_VERDICT_RECORDED,
            payload={
                "intent_id": verdict.intent_id,
                "allowed": verdict.allowed,
                "approval_status": verdict.approval_status,
                "verdict_id": verdict.verdict_id,
            },
        )

    def _spine_pre_size_post(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        confirm_price: Decimal | None = None,
    ) -> tuple[RiskVerdict, PortfolioSizingResult | None, RiskVerdict | None, list[str]]:
        """Run Pre → Size → Post for the policy spine; emit stage events."""
        pre = self.risk_engine.pre_check(intent, context)
        pre_verdict = to_risk_verdict(pre)
        self._spine_emit(
            EventType.RISK_PRE_PASSED if pre.passed else EventType.RISK_PRE_REJECTED,
            payload={
                "intent_id": intent.intent_id,
                "passed": pre.passed,
                "reason_codes": list(pre_verdict.reason_codes),
            },
        )
        if not pre.passed:
            return pre_verdict, None, None, pre.reasons

        sizing = self.portfolio_engine.size(intent, context, pre=pre_verdict)
        self._spine_emit(
            EventType.PORTFOLIO_SIZED,
            payload={"intent_id": intent.intent_id},
        )

        post = self.risk_engine.post_check(
            intent, context, confirm_price, sizing=sizing
        )
        post_verdict = to_risk_verdict(post)
        self._spine_emit(
            EventType.RISK_POST_PASSED if post.passed else EventType.RISK_POST_REJECTED,
            payload={
                "intent_id": intent.intent_id,
                "passed": post.passed,
                "reason_codes": list(post_verdict.reason_codes),
            },
        )
        if not post.passed:
            return pre_verdict, sizing, post_verdict, post.reasons
        return pre_verdict, sizing, post_verdict, []

    def _execute_via_policy_spine(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        risk_pre: RiskVerdict,
        sizing: PortfolioSizingResult | None,
        risk_post: RiskVerdict | None,
        approval_status: str,
        trace_id: str | None = None,
        approval_id: str | None = None,
        confirm_price: Decimal | None = None,
    ) -> OrderResult:
        """Unified Pipeline execution seam (U2-R, C1-FZ-002).

        Sole execution entry: native → PolicyVerdict → OrderCommand →
        OMS.execute_command; freqtrade → bridge enqueue; native fallback →
        close-only OMS.execute_intent. No legacy routing exists.
        """
        if denied := self._deny_dry_run_real_submit():
            return denied
        if not self._claim_submission(intent):
            prior = self.submission_ledger.get(intent.intent_id)
            state = prior.state.value if prior is not None else "unknown"
            return OrderResult(
                success=False,
                message=f"[SINGLE_FLIGHT] intent already submitted (state={state})",
                client_order_id=intent.intent_id,
            )
        if self._uses_freqtrade_bridge():
            fallback = self._evaluate_fallback()
            if fallback.should_fallback:
                return self._execute_native_fallback(
                    intent,
                    context,
                    fallback,
                    approval_id=approval_id,
                    confirm_price=confirm_price,
                    trace_id=trace_id,
                )
            # Adapter/bridge enqueue only — must not call _after_execution / mark filled.
            result = self._queue_freqtrade_intent(intent, trace_id=trace_id)
            self._mark_execution_outcome(intent, result)
            self.audit.log_execution(approval_id, result, trace_id=trace_id)
            return result
        verdict = build_policy_verdict(
            intent.intent_id,
            risk_pre=risk_pre,
            sizing=sizing,
            risk_post=risk_post,
            approval_status=approval_status,  # type: ignore[arg-type]
        )
        self._record_spine_verdict(verdict)
        if not verdict.allowed:
            return OrderResult(success=False, message="策略裁决未通过")

        price = confirm_price or context.current_price
        command = from_intent_and_policy(
            intent, verdict, equity=context.equity_usdt, price=price
        )
        if command is None:
            return OrderResult(success=False, message="order command 生成失败")

        self._spine_emit(
            EventType.ORDER_COMMAND_ISSUED,
            payload={
                "intent_id": intent.intent_id,
                "command_id": command.command_id,
            },
        )
        open_position = self._open_position_for(intent)
        try:
            result = self.oms.execute_command(
                command,
                context,
                confirm_price=confirm_price,
                open_position=open_position,
                intent=intent,
                trading_context=self.trading_context,
            )
        except Exception as exc:  # noqa: BLE001
            if self.submission_ledger is not None:
                self.submission_ledger.mark_unknown(
                    intent.intent_id,
                    reason=f"exchange outcome unknown: {exc}",
                )
            raise
        self._mark_execution_outcome(intent, result)
        self.audit.log_execution(approval_id, result, trace_id=trace_id)
        if result.success:
            self._after_execution(intent, result, open_position, trace_id=trace_id)
        return result

    def _ensure_execution_quote(self, intent: TradeIntent) -> None:
        """Fetch+bind ExecutionQuote for allow_real_order paths when flag ON.

        Flag OFF / paper (no allow_real_order): leave ``execution_quote`` unchanged
        so G01-B behavior is preserved.
        """
        if not self.execution_quote_v0:
            return
        ctx = self.trading_context
        if ctx is None or not ctx.allow_real_order:
            return
        self.execution_quote = fetch_execution_quote(
            self.exchange,
            symbol=intent.symbol,
            venue=ctx.venue,
            max_age_ms=self.execution_quote_max_age_ms,
        )

    def _guard_pre_size_post(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        confirm_price: Decimal | None = None,
        skip_size_post: bool = False,
    ) -> tuple[RiskVerdict, PortfolioSizingResult | None, RiskVerdict | None, list[str]]:
        """WP-05 spine stages: RiskGuard.pre → (Approval) → PositionSizer → RiskGuard.post."""
        pre = self.risk_guard.pre(
            intent, context, trading_context=self.trading_context
        )
        pre_verdict = to_risk_verdict(pre)
        self._spine_emit(
            EventType.RISK_PRE_PASSED if pre.passed else EventType.RISK_PRE_REJECTED,
            payload={
                "intent_id": intent.intent_id,
                "passed": pre.passed,
                "reason_codes": list(pre_verdict.reason_codes),
            },
        )
        if not pre.passed:
            return pre_verdict, None, None, pre.reasons
        if skip_size_post:
            return pre_verdict, None, None, []

        self._ensure_execution_quote(intent)

        sizing = self.position_sizer.size(
            intent,
            context,
            pre=pre_verdict,
            execution_quote=self.execution_quote,
        )
        self._spine_emit(
            EventType.PORTFOLIO_SIZED,
            payload={
                "intent_id": intent.intent_id,
                "quote_id": sizing.quote_id,
            },
        )

        post = self.risk_guard.post(
            intent,
            context,
            confirm_price,
            sizing=sizing,
            trading_context=self.trading_context,
            execution_quote=self.execution_quote,
        )
        post_verdict = to_risk_verdict(post)
        self._spine_emit(
            EventType.RISK_POST_PASSED if post.passed else EventType.RISK_POST_REJECTED,
            payload={
                "intent_id": intent.intent_id,
                "passed": post.passed,
                "reason_codes": list(post_verdict.reason_codes),
                "quote_id": sizing.quote_id,
            },
        )
        if not post.passed:
            return pre_verdict, sizing, post_verdict, post.reasons
        return pre_verdict, sizing, post_verdict, []

    def propose(self, intent: TradeIntent, *, trace_id: str | None = None) -> ProposalResult:
        protector_report = self.run_protector(trace_id=trace_id)
        # T2 Wave E (ADR-0515): I6 — LIVE cross-state invariant gate. Placed
        # after run_protector so close-only safety actions always execute; new
        # intents are rejected fail-closed before risk/approval/execution.
        if str(self.mode or "").strip().lower() == "live":
            from sigforge.application.cross_state_invariant import (
                evaluate_live_execution_invariants,
            )

            verdict = evaluate_live_execution_invariants(self)
            if not verdict.ok:
                self._record_invariant_block(intent, verdict, trace_id=trace_id)
                return ProposalResult(
                    intent,
                    None,
                    False,
                    list(verdict.violated),
                    message="cross_state_invariant violation: " + "; ".join(verdict.reasons),
                )
        context = self._context(intent)
        self._spine_correlation_id = self._resolve_spine_correlation(intent, trace_id)

        # WP-05: RiskGuard.pre → Approval → PositionSizer → RiskGuard.post
        if self.risk_guard_v0:
            pre_verdict, _, _, reasons = self._guard_pre_size_post(
                intent, context, skip_size_post=True
            )
            self._last_risk_pre = pre_verdict
            self._last_sizing = None
            self._last_risk_post = None
            self.audit.log_proposal(
                intent,
                RiskCheckResult(
                    passed=pre_verdict.passed,
                    reasons=list(reasons) if reasons else pre_verdict.reason_codes.copy(),
                    phase="pre",
                ),
                trace_id=trace_id,
            )
            if not pre_verdict.passed:
                return ProposalResult(
                    intent, None, False, reasons, message="风控预检未通过"
                )
            if self._requires_approval(intent):
                approval = self.approval_manager.create_pending(intent)
                self.audit.log_pending(approval, trace_id=trace_id)
                msg = "已创建待确认信号"
                if protector_report.get("force_reduced") or protector_report.get(
                    "closed_positions"
                ):
                    msg += "（Protector 已处理持仓保护）"
                return ProposalResult(intent, approval, True, [], message=msg)

            pre_verdict, sizing, post_verdict, reasons = self._guard_pre_size_post(
                intent, context
            )
            self._last_risk_pre = pre_verdict
            self._last_sizing = sizing
            self._last_risk_post = post_verdict
            if not pre_verdict.passed or post_verdict is None or not post_verdict.passed:
                return ProposalResult(
                    intent,
                    None,
                    False,
                    reasons,
                    message="风控未通过",
                )
            i6_block = self._enforce_live_invariants_before_auto_execute(
                intent, trace_id=trace_id
            )
            if i6_block:
                return ProposalResult(
                    intent,
                    None,
                    False,
                    i6_block,
                    message="跨状态不变量 I6 阻断实盘自动执行",
                )
            result = self._execute_via_policy_spine(
                intent,
                context,
                risk_pre=pre_verdict,
                sizing=sizing,
                risk_post=post_verdict,
                approval_status=(
                    "confirmed"
                    if getattr(self._last_preauth_decision, "allowed", False)
                    else "not_required"
                ),
                trace_id=trace_id,
            )
            return ProposalResult(
                intent, None, True, [], auto_result=result, message=result.message
            )

        pre_verdict, sizing, post_verdict, reasons = self._spine_pre_size_post(
            intent, context
        )
        self._last_risk_pre = pre_verdict
        self._last_sizing = sizing
        self._last_risk_post = post_verdict
        self.audit.log_proposal(
            intent,
            RiskCheckResult(
                passed=pre_verdict.passed,
                reasons=pre_verdict.reason_codes.copy(),
                phase="pre",
            ),
            trace_id=trace_id,
        )

        if not pre_verdict.passed:
            verdict = build_policy_verdict(
                intent.intent_id,
                risk_pre=pre_verdict,
                sizing=None,
                risk_post=None,
                approval_status="not_required",
            )
            self._record_spine_verdict(verdict)
            return ProposalResult(
                intent, None, False, reasons, message="风控预检未通过"
            )
        if post_verdict is None or not post_verdict.passed:
            verdict = build_policy_verdict(
                intent.intent_id,
                risk_pre=pre_verdict,
                sizing=sizing,
                risk_post=post_verdict,
                approval_status="not_required",
            )
            self._record_spine_verdict(verdict)
            return ProposalResult(
                intent,
                None,
                False,
                reasons,
                message="风控后检未通过",
            )
        if self._requires_approval(intent):
            approval = self.approval_manager.create_pending(intent)
            self.audit.log_pending(approval, trace_id=trace_id)
            msg = "已创建待确认信号"
            if protector_report.get("force_reduced") or protector_report.get(
                "closed_positions"
            ):
                msg += "（Protector 已处理持仓保护）"
            return ProposalResult(intent, approval, True, [], message=msg)

        i6_block = self._enforce_live_invariants_before_auto_execute(
            intent, trace_id=trace_id
        )
        if i6_block:
            return ProposalResult(
                intent,
                None,
                False,
                i6_block,
                message="跨状态不变量 I6 阻断实盘自动执行",
            )
        result = self._execute_via_policy_spine(
            intent,
            context,
            risk_pre=pre_verdict,
            sizing=sizing,
            risk_post=post_verdict,
            approval_status=(
                "confirmed"
                if getattr(self._last_preauth_decision, "allowed", False)
                else "not_required"
            ),
            trace_id=trace_id,
        )
        return ProposalResult(
            intent, None, True, [], auto_result=result, message=result.message
        )


    def confirm_and_execute(
        self, approval_id: str, *, trace_id: str | None = None
    ) -> OrderResult:
        self.run_protector(trace_id=trace_id)
        # T2 Wave E (ADR-0515): I6 — LIVE cross-state invariant gate before any
        # OrderCommand / fill path (after protector so close-only safety runs).
        if str(self.mode or "").strip().lower() == "live":
            from sigforge.application.cross_state_invariant import (
                evaluate_live_execution_invariants,
            )

            verdict = evaluate_live_execution_invariants(self)
            if not verdict.ok:
                self._record_invariant_block(
                    None, verdict, trace_id=trace_id, approval_id=approval_id
                )
                return OrderResult(
                    success=False,
                    message="cross_state_invariant violation: " + "; ".join(verdict.reasons),
                )
        # WP-04: expired is terminal — fail before any OrderCommand / Fill path.
        approval = self.approval_manager.confirm(approval_id)
        if approval is None:
            # Replay / lost race: no execution right.
            return OrderResult(
                success=False,
                message="[APPROVAL] already processed or confirmation lost race",
                client_order_id=approval_id,
            )
        intent = approval.intent
        self._spine_correlation_id = self._resolve_spine_correlation(intent, trace_id)
        context = self._context(intent)
        confirm_price = None
        if not self._uses_freqtrade_bridge():
            confirm_price = self.exchange.fetch_ticker_price(intent.symbol)

        # WP-05: after Approval — PositionSizer → RiskGuard.post (re-run pre for kill flip).
        if self.risk_guard_v0:
            pre_verdict, sizing, post_verdict, reasons = self._guard_pre_size_post(
                intent, context, confirm_price=confirm_price
            )
            self._last_risk_pre = pre_verdict
            self._last_sizing = sizing
            self._last_risk_post = post_verdict
            if not pre_verdict.passed or post_verdict is None or not post_verdict.passed:
                return OrderResult(
                    success=False,
                    message="; ".join(reasons) if reasons else "风控未通过",
                )
            self._spine_emit(
                EventType.APPROVAL_APPROVED,
                payload={
                    "intent_id": intent.intent_id,
                    "approval_id": approval_id,
                    "approval_status": "confirmed",
                },
            )
            return self._execute_via_policy_spine(
                intent,
                context,
                risk_pre=pre_verdict,
                sizing=sizing,
                risk_post=post_verdict,
                approval_status="confirmed",
                trace_id=trace_id,
                approval_id=approval_id,
                confirm_price=confirm_price,
            )

        # Prefer Pre→Size→Post, then approval_approved, then PolicyVerdict→OrderCommand
        pre_verdict, sizing, post_verdict, reasons = self._spine_pre_size_post(
            intent, context, confirm_price=confirm_price
        )
        self._last_risk_pre = pre_verdict
        self._last_sizing = sizing
        self._last_risk_post = post_verdict
        if not pre_verdict.passed or post_verdict is None or not post_verdict.passed:
            verdict = build_policy_verdict(
                intent.intent_id,
                risk_pre=pre_verdict,
                sizing=sizing,
                risk_post=post_verdict,
                approval_status="confirmed",
            )
            self._record_spine_verdict(verdict)
            return OrderResult(
                success=False,
                message="; ".join(reasons) if reasons else "策略序风控未通过",
            )
        self._spine_emit(
            EventType.APPROVAL_APPROVED,
            payload={
                "intent_id": intent.intent_id,
                "approval_id": approval_id,
                "approval_status": "confirmed",
            },
        )
        return self._execute_via_policy_spine(
            intent,
            context,
            risk_pre=pre_verdict,
            sizing=sizing,
            risk_post=post_verdict,
            approval_status="confirmed",
            trace_id=trace_id,
            approval_id=approval_id,
            confirm_price=confirm_price,
        )

    def reject(self, approval_id: str, reason: str = "用户拒绝", *, trace_id: str | None = None) -> None:
        approval = self.approval_manager.reject(approval_id)
        if approval is None:
            return  # already processed / replay: idempotent no-op
        intent = approval.intent
        self._spine_correlation_id = self._resolve_spine_correlation(intent, trace_id)
        self._spine_emit(
            EventType.APPROVAL_DENIED,
            payload={
                "intent_id": intent.intent_id,
                "approval_id": approval_id,
                "approval_status": "rejected",
                "reason": reason,
            },
        )
        if self._last_risk_pre is not None:
            verdict = build_policy_verdict(
                intent.intent_id,
                risk_pre=self._last_risk_pre,
                sizing=self._last_sizing,
                risk_post=self._last_risk_post,
                approval_status="rejected",
            )
            self._record_spine_verdict(verdict)
        self.audit.log_rejection(approval_id, reason, trace_id=trace_id)

    def execute_weekly_rebalance_plan(
        self,
        plan,
        *,
        auto_confirm: bool = False,
        trace_id: str | None = None,
    ):
        """Step 9 weekly rebalance seam: routes all orders exclusively via _execute_via_policy_spine."""
        from sigforge.application.weekly_rebalance_spine import execute_weekly_rebalance_via_spine

        return execute_weekly_rebalance_via_spine(
            plan,
            self,
            trace_id=trace_id,
            auto_confirm=auto_confirm,
        )

    def run_lifecycle_risk_monitor(
        self,
        snapshot,
        limits: RiskLimits | None = None,
        *,
        trace_id: str | None = None,
    ):
        """Step 11 independent continuous post-trade risk check + de-risk execution via policy spine."""
        from sigforge.application.weekly_rebalance_spine import (
            enact_lifecycle_risk_actions,
            evaluate_post_trade_lifecycle_risk,
        )

        active_limits = limits or self.risk_engine._limits
        decision = evaluate_post_trade_lifecycle_risk(snapshot, active_limits)
        orders = enact_lifecycle_risk_actions(decision, snapshot, self, trace_id=trace_id)
        return decision, orders
