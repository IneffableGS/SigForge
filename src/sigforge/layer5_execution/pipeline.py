from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from sigforge.audit.logger import AuditLogger
from sigforge.contracts.adapters.policy_partial import build_policy_partial
from sigforge.contracts.execution import OrderResult, PendingApproval, RiskContext
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.layer5_execution.approval import ApprovalManager
from sigforge.layer5_execution.bridge.store import SignalBridge
from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.layer5_execution.fallback.controller import FallbackDecision, NativeFallbackController
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.order_command_factory import from_intent_and_partial
from sigforge.layer5_execution.position_ops import REDUCE_FRACTION
from sigforge.layer5_execution.position_service import build_position_from_execution
from sigforge.layer5_execution.protector import Protector
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.persistence.repository import Repository

if TYPE_CHECKING:
    from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass
class ProposalResult:
    intent: TradeIntent | None
    approval: PendingApproval | None
    risk_passed: bool
    risk_reasons: list[str]
    auto_result: OrderResult | None = None
    message: str = ""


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
        use_order_command: bool = False,
    ) -> None:
        self.exchange = exchange
        self.repo = repository
        self._live_trading = live_trading
        # Safety: OrderCommand path is force-disabled on live regardless of the flag
        # (WP5 constraint — code+config dual check, never enabled on live).
        self.use_order_command = bool(use_order_command) and not live_trading
        self.execution_backend = execution_backend
        self.signal_bridge = signal_bridge
        self.expected_edge_bps = expected_edge_bps
        self.native_fallback = native_fallback
        self.data_dir = Path(data_dir)
        self.whitelist_enabled = whitelist_enabled
        self.whitelist_path = Path(whitelist_path) if whitelist_path else self.data_dir / "freqtrade_whitelist.json"
        self.evaluation_ledger = evaluation_ledger
        self.store = ExecutionStore(repository, approval_timeout_sec=limits.approval_timeout_sec)
        self.risk_engine = RiskEngine(
            limits,
            live_capital_min=live_capital_min or Decimal("100"),
            live_capital_max=live_capital_max or Decimal("500"),
        )
        self.oms = OrderManagementSystem(exchange, self.risk_engine)
        self.approval_manager = ApprovalManager(self.store)
        self.audit = AuditLogger(audit_dir)
        self.protector = Protector(
            exchange,
            repository,
            signal_bridge=signal_bridge,
            execution_backend=execution_backend,
            resolve_engine_target=self._protector_engine_target,
        )

    def _protector_engine_target(self) -> str:
        from sigforge.layer5_execution.bridge.schema import EngineTarget

        if not self._uses_freqtrade_bridge():
            return EngineTarget.NATIVE
        fallback = self._evaluate_fallback()
        if fallback.should_fallback:
            return EngineTarget.NATIVE
        return EngineTarget.FREQTRADE

    def run_protector(self) -> dict:
        return self.protector.run_once()

    def list_pending(self) -> list[PendingApproval]:
        return self.approval_manager.list_pending()

    def _context(self, intent: TradeIntent) -> RiskContext:
        equity = self.exchange.fetch_balance_usdt()
        price = self.exchange.fetch_ticker_price(intent.symbol)
        return RiskContext(
            equity_usdt=equity,
            current_price=price,
            open_position_count=self.store.open_position_count,
            daily_pnl_pct=self.store.daily_pnl_pct,
            pending_approval_symbols=self.store.pending_symbols(),
            trading_halted=self.store.circuit_breaker.trading_halted,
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

    def _route_execution(
        self,
        intent: TradeIntent,
        context: RiskContext,
        *,
        trace_id: str | None = None,
        approval_id: str | None = None,
        confirm_price: Decimal | None = None,
    ) -> OrderResult:
        fallback = self._evaluate_fallback()
        if self._uses_freqtrade_bridge() and fallback.should_fallback:
            if not self.native_fallback or not self.native_fallback.allow_intent(
                intent.intent_type.value, fallback
            ):
                return OrderResult(
                    success=False,
                    message=f"native fallback active (close-only): rejected {intent.intent_type.value}",
                )
            open_position = self._open_position_for(intent)
            result = self.oms.execute_intent(
                intent,
                context,
                confirm_price=confirm_price,
                open_position=open_position,
            )
            self.audit.log_execution(approval_id, result, trace_id=trace_id)
            if result.success:
                self._after_execution(intent, result, open_position, trace_id=trace_id)
            return result
        if self._uses_freqtrade_bridge():
            result = self._queue_freqtrade_intent(intent, trace_id=trace_id)
            self.audit.log_execution(approval_id, result, trace_id=trace_id)
            return result
        open_position = self._open_position_for(intent)
        if self.use_order_command:
            result = self._execute_via_order_command(
                intent,
                context,
                open_position,
                approval_id=approval_id,
                confirm_price=confirm_price,
            )
        else:
            result = self.oms.execute_intent(
                intent,
                context,
                confirm_price=confirm_price,
                open_position=open_position,
            )
        self.audit.log_execution(approval_id, result, trace_id=trace_id)
        if result.success:
            self._after_execution(intent, result, open_position, trace_id=trace_id)
        return result

    def _execute_via_order_command(
        self,
        intent: TradeIntent,
        context: RiskContext,
        open_position,
        *,
        approval_id: str | None,
        confirm_price: Decimal | None,
    ) -> OrderResult:
        """Feature-flagged OrderCommand path (WP5). Never bypasses real risk evidence."""
        pre = self.risk_engine.pre_check(intent, context)
        approval_status = "confirmed" if approval_id else "not_required"
        partial = build_policy_partial(intent.intent_id, pre, approval_status)
        if not partial.allowed:
            reasons = pre.reasons or ["order command 策略裁决未通过"]
            return OrderResult(success=False, message="; ".join(reasons))

        price = confirm_price or context.current_price
        command = from_intent_and_partial(
            intent, partial, equity=context.equity_usdt, price=price
        )
        if command is None:
            return OrderResult(success=False, message="order command 生成失败")

        return self.oms.execute_command(
            command,
            context,
            confirm_price=confirm_price,
            open_position=open_position,
            intent=intent,
        )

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
        return OrderResult(
            success=True,
            message="queued for freqtrade",
            client_order_id=intent.intent_id,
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
        if result.success and result.fill_price and result.amount:
            self._record_fill(intent, result, open_position, trace_id=trace_id)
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
            build_position_from_execution(intent, result, self.repo)
            return
        build_position_from_execution(intent, result, self.repo)

    def _record_fill(
        self,
        intent: TradeIntent,
        result: OrderResult,
        open_position,
        *,
        trace_id: str | None = None,
    ) -> None:
        from sigforge.layer5_execution.position_ops import entry_side_for_intent, exit_side_for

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

        fill_id = result.order_id or result.client_order_id or f"fill-{intent.intent_id}"
        self._mirror_paper_fill_to_bridge(
            intent,
            result,
            open_position,
            trace_id=trace_id,
            bridge_side=self._bridge_fill_side(intent, open_position),
        )
        self.repo.record_fill(
            fill_id=str(fill_id),
            symbol=intent.symbol,
            side=side,
            amount=result.amount or Decimal("0"),
            price=result.fill_price,
            intent_type=intent.intent_type.value,
            trace_id=trace_id,
            realized_pnl=realized,
        )

    def propose(self, intent: TradeIntent, *, trace_id: str | None = None) -> ProposalResult:
        protector_report = self.run_protector()
        context = self._context(intent)
        pre = self.risk_engine.pre_check(intent, context)
        self.audit.log_proposal(intent, pre, trace_id=trace_id)
        if not pre.passed:
            return ProposalResult(intent, None, False, pre.reasons, message="风控预检未通过")
        if requires_approval(intent.intent_type):
            approval = self.approval_manager.create_pending(intent)
            self.audit.log_pending(approval, trace_id=trace_id)
            msg = "已创建待确认信号"
            if protector_report.get("force_reduced") or protector_report.get("closed_positions"):
                msg += "（Protector 已处理持仓保护）"
            return ProposalResult(intent, approval, True, [], message=msg)
        result = self._route_execution(intent, context, trace_id=trace_id)
        return ProposalResult(intent, None, True, [], auto_result=result, message=result.message)

    def confirm_and_execute(
        self, approval_id: str, *, trace_id: str | None = None
    ) -> OrderResult:
        self.run_protector()
        approval = self.approval_manager.confirm(approval_id)
        intent = approval.intent
        context = self._context(intent)
        confirm_price = None
        if not self._uses_freqtrade_bridge():
            confirm_price = self.exchange.fetch_ticker_price(intent.symbol)
        return self._route_execution(
            intent,
            context,
            trace_id=trace_id,
            approval_id=approval_id,
            confirm_price=confirm_price,
        )

    def reject(self, approval_id: str, reason: str = "用户拒绝", *, trace_id: str | None = None) -> None:
        self.approval_manager.reject(approval_id)
        self.audit.log_rejection(approval_id, reason, trace_id=trace_id)
