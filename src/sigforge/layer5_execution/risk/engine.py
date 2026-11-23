from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskCheckResult, RiskContext
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult
from sigforge.layer5_execution.risk.capital_guard import check_live_capital
from sigforge.layer5_execution.risk.decision import to_check_result
from sigforge.layer5_execution.risk.exposure import calculate_exposure
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.risk.routing import requires_approval
from sigforge.layer5_execution.risk.rules import (
    evaluate_dynamic_weekly_pre_rules,
    evaluate_post_rules,
    evaluate_pre_rules,
    evaluate_trading_state_rules,
    is_dynamic_weekly_intent,
)

_OPENS_NEW_RISK = (
    IntentType.OPEN_LONG,
    IntentType.OPEN_SHORT,
    IntentType.ADD,
    IntentType.REVERSE,
)


class RiskEngine:
    """Hard-coded risk gate. Rejections cannot be overridden by any LLM/agent."""

    def __init__(
        self,
        limits: RiskLimits,
        live_capital_min: Decimal = Decimal("100"),
        live_capital_max: Decimal = Decimal("500"),
        *,
        use_split: bool = False,
        use_trading_state: bool = False,
    ) -> None:
        self._limits = limits
        self._live_min = live_capital_min
        self._live_max = live_capital_max
        self._use_split = use_split
        self._use_trading_state = use_trading_state

    def pre_check(self, intent: TradeIntent, context: RiskContext) -> RiskCheckResult:
        if self._use_split:
            return self._split_pre_check(intent, context)
        return self._legacy_pre_check(intent, context)

    def post_check(
        self,
        intent: TradeIntent,
        context: RiskContext,
        confirm_price: Decimal | None = None,
        *,
        sizing: PortfolioSizingResult | None = None,
    ) -> RiskCheckResult:
        if self._use_split:
            return self._split_post_check(
                intent, context, confirm_price=confirm_price, sizing=sizing
            )
        return self._legacy_post_check(
            intent, context, confirm_price=confirm_price, sizing=sizing
        )

    def _split_pre_check(
        self, intent: TradeIntent, context: RiskContext
    ) -> RiskCheckResult:
        exposure = calculate_exposure(intent, context)
        hits = evaluate_pre_rules(
            exposure,
            intent,
            context,
            self._limits,
            live_capital_min=self._live_min,
            live_capital_max=self._live_max,
            use_trading_state=self._use_trading_state,
        )
        return to_check_result(hits, phase="pre")

    def _split_post_check(
        self,
        intent: TradeIntent,
        context: RiskContext,
        confirm_price: Decimal | None = None,
        *,
        sizing: PortfolioSizingResult | None = None,
    ) -> RiskCheckResult:
        pre = self._split_pre_check(intent, context)
        if not pre.passed:
            return pre
        exposure = calculate_exposure(intent, context, sizing=sizing)
        hits = evaluate_post_rules(
            exposure,
            intent,
            context,
            self._limits,
            sizing,
            confirm_price,
            live_capital_min=self._live_min,
            live_capital_max=self._live_max,
        )
        return to_check_result(hits, phase="post")

    def _legacy_pre_check(
        self, intent: TradeIntent, context: RiskContext
    ) -> RiskCheckResult:
        limits = self._limits
        reasons: list[str] = []

        if self._use_trading_state:
            for hit in evaluate_trading_state_rules(intent, context):
                reasons.append(f"[{hit.rule_id}] {hit.narrative}")
        elif context.trading_halted:
            reasons.append("系统熔断：交易已暂停")

        if context.api_failures >= 5:
            reasons.append("API 连续失败达到上限")

        if intent.symbol in context.pending_approval_symbols:
            reasons.append(f"{intent.symbol} 已有待确认信号")

        dynamic_weekly = is_dynamic_weekly_intent(intent) and limits.dynamic_weekly.enabled
        if dynamic_weekly:
            for hit in evaluate_dynamic_weekly_pre_rules(intent, context, limits):
                reasons.append(f"[{hit.rule_id}] {hit.narrative}")
        else:
            if intent.entry is not None:
                size_pct = float(intent.entry.size_pct_equity) * int(intent.leverage)
                if size_pct > limits.max_position_pct:
                    reasons.append(
                        f"仓位 {size_pct:.2%} 超过上限 {limits.max_position_pct:.2%}"
                    )

            if float(intent.exit.stop_loss_pct) > limits.max_risk_per_trade_pct * 2:
                reasons.append("止损幅度超过风控允许范围")

            if intent.leverage > limits.max_leverage:
                reasons.append(
                    f"杠杆 {intent.leverage}x 超过上限 {limits.max_leverage}x"
                )

            if intent.leverage > 1:
                liquidation_move = Decimal("1") / Decimal(intent.leverage)
                buffer = Decimal("1") - Decimal(str(limits.liquidation_buffer_pct))
                max_sl = liquidation_move * buffer
                if intent.exit.stop_loss_pct > max_sl:
                    reasons.append(
                        f"止损距离 {float(intent.exit.stop_loss_pct):.2%} "
                        f"超过强平安全边界 {float(max_sl):.2%}（杠杆 {intent.leverage}x）"
                    )

        if intent.intent_type in _OPENS_NEW_RISK:
            if not dynamic_weekly and context.open_position_count >= limits.max_open_positions:
                reasons.append(
                    f"持仓数 {context.open_position_count} 已达上限 {limits.max_open_positions}"
                )
            if context.daily_pnl_pct <= Decimal(str(-limits.max_daily_loss_pct)):
                reasons.append(
                    f"日亏损 {context.daily_pnl_pct:.2%} 已达上限，禁止新开仓"
                )
            if context.live_trading:
                capital = check_live_capital(
                    context.equity_usdt, self._live_min, self._live_max
                )
                if not capital.passed:
                    reasons.extend(capital.reasons)

        now = datetime.now(timezone.utc)
        valid_until = intent.valid_until
        if valid_until.tzinfo is None:
            valid_until = valid_until.replace(tzinfo=timezone.utc)
        if now > valid_until:
            reasons.append("TradeIntent 已过期")

        if intent.entry is None and intent.intent_type.value.startswith("open"):
            reasons.append("开仓意图缺少 entry")

        return RiskCheckResult(passed=len(reasons) == 0, reasons=reasons, phase="pre")

    def _legacy_post_check(
        self,
        intent: TradeIntent,
        context: RiskContext,
        confirm_price: Decimal | None = None,
        *,
        sizing: PortfolioSizingResult | None = None,
    ) -> RiskCheckResult:
        limits = self._limits
        reasons: list[str] = []

        pre = self._legacy_pre_check(intent, context)
        if not pre.passed:
            return pre

        if requires_approval(intent.intent_type) and confirm_price is not None:
            if intent.entry and intent.entry.price:
                drift = abs(confirm_price - intent.entry.price) / intent.entry.price
                if drift > Decimal(str(limits.price_drift_pct)):
                    reasons.append(
                        f"价格漂移 {float(drift):.2%} 超过阈值 {limits.price_drift_pct:.2%}"
                    )

        if sizing is not None:
            if is_dynamic_weekly_intent(intent) and limits.dynamic_weekly.enabled:
                dyn = limits.dynamic_weekly
                risk_pct = sizing.target_size_pct
                if risk_pct is not None and float(risk_pct) > dyn.max_risk_per_trade_pct:
                    reasons.append(
                        f"sizing 风险预算 {float(risk_pct):.2%} 超过上限 {dyn.max_risk_per_trade_pct:.2%}"
                    )
                if sizing.notional is not None and context.equity_usdt > 0 and intent.leverage > 0:
                    margin_pct = float(sizing.notional / (context.equity_usdt * Decimal(intent.leverage)))
                    if margin_pct > dyn.max_single_margin_pct:
                        reasons.append(
                            f"sizing 保证金占比 {margin_pct:.2%} 超过上限 {dyn.max_single_margin_pct:.2%}"
                        )
            else:
                size_pct = sizing.target_size_pct
                if size_pct is None and sizing.authorized_quantity is not None:
                    if context.equity_usdt > 0 and context.current_price > 0:
                        size_pct = (
                            sizing.authorized_quantity * context.current_price
                        ) / context.equity_usdt
                if size_pct is not None and float(size_pct) > limits.max_position_pct:
                    reasons.append(
                        f"sizing 仓位 {float(size_pct):.2%} 超过上限 {limits.max_position_pct:.2%}"
                    )

        return RiskCheckResult(passed=len(reasons) == 0, reasons=reasons, phase="post")
