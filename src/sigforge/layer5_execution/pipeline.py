from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from sigforge.audit.logger import AuditLogger
from sigforge.contracts.execution import OrderResult, PendingApproval, RiskContext
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.layer5_execution.approval import ApprovalManager
from sigforge.layer5_execution.exchange.base import ExchangeClient
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.position_ops import REDUCE_FRACTION
from sigforge.layer5_execution.position_service import build_position_from_execution
from sigforge.layer5_execution.protector import Protector
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.layer5_execution.store import ExecutionStore
from sigforge.persistence.repository import Repository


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
    ) -> None:
        self.exchange = exchange
        self.repo = repository
        self._live_trading = live_trading
        self.store = ExecutionStore(repository, approval_timeout_sec=limits.approval_timeout_sec)
        self.risk_engine = RiskEngine(
            limits,
            live_capital_min=live_capital_min or Decimal("100"),
            live_capital_max=live_capital_max or Decimal("500"),
        )
        self.oms = OrderManagementSystem(exchange, self.risk_engine)
        self.approval_manager = ApprovalManager(self.store)
        self.audit = AuditLogger(audit_dir)
        self.protector = Protector(exchange, repository)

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
        open_position = self._open_position_for(intent)
        result = self.oms.execute_intent(intent, context, open_position=open_position)
        self.audit.log_execution(None, result, trace_id=trace_id)
        if result.success:
            self._after_execution(intent, result, open_position, trace_id=trace_id)
        return ProposalResult(intent, None, True, [], auto_result=result, message=result.message)

    def confirm_and_execute(
        self, approval_id: str, *, trace_id: str | None = None
    ) -> OrderResult:
        self.run_protector()
        approval = self.approval_manager.confirm(approval_id)
        intent = approval.intent
        context = self._context(intent)
        confirm_price = self.exchange.fetch_ticker_price(intent.symbol)
        open_position = self._open_position_for(intent)
        result = self.oms.execute_intent(
            intent, context, confirm_price=confirm_price, open_position=open_position
        )
        self.audit.log_execution(approval_id, result, trace_id=trace_id)
        if result.success:
            self._after_execution(intent, result, open_position, trace_id=trace_id)
        return result

    def reject(self, approval_id: str, reason: str = "用户拒绝", *, trace_id: str | None = None) -> None:
        self.approval_manager.reject(approval_id)
        self.audit.log_rejection(approval_id, reason, trace_id=trace_id)
