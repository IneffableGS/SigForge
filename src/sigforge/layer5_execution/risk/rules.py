from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.execution import RiskContext
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.policy import PortfolioSizingResult
from sigforge.contracts.trading_state import TradingState
from sigforge.layer5_execution.risk.capital_guard import check_live_capital
from sigforge.layer5_execution.risk.exposure import ExposureSnapshot
from sigforge.layer5_execution.risk.leverage_engine import ABSOLUTE_MAX_LEVERAGE
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.layer5_execution.risk.routing import requires_approval

_OPENS_NEW_RISK = (
    IntentType.OPEN_LONG,
    IntentType.OPEN_SHORT,
    IntentType.ADD,
    IntentType.REVERSE,
)


def is_dynamic_weekly_intent(intent: TradeIntent) -> bool:
    """Return True when ``intent`` belongs to the dynamic weekly rebalance spine."""
    src = intent.strategy_source
    return isinstance(src, dict) and src.get("mode") == "dynamic_weekly_rebalance"


@dataclass(frozen=True)
class RuleHit:
    rule_id: str
    trigger_value: str | float | None = None
    limit_value: str | float | None = None
    severity: str = "reject"
    narrative: str = ""


def effective_trading_state(context: RiskContext) -> TradingState:
    """halted bool wins; else explicit enum; else NORMAL."""
    if context.trading_halted:
        return TradingState.HALTED
    if context.trading_state is not None:
        return context.trading_state
    return TradingState.NORMAL


def evaluate_trading_state_rules(
    intent: TradeIntent, context: RiskContext
) -> list[RuleHit]:
    state = effective_trading_state(context)
    if intent.intent_type not in _OPENS_NEW_RISK:
        return []
    if state == TradingState.HALTED:
        return [
            RuleHit(
                rule_id="TRADING_STATE_HALTED",
                trigger_value=state.value,
                narrative="交易状态 HALTED：禁止新开仓/加仓/反手",
            )
        ]
    if state == TradingState.REDUCING:
        return [
            RuleHit(
                rule_id="TRADING_STATE_REDUCING",
                trigger_value=state.value,
                narrative="交易状态 REDUCING：仅允许减仓/平仓",
            )
        ]
    return []


def evaluate_dynamic_weekly_pre_rules(
    intent: TradeIntent,
    context: RiskContext,
    limits: RiskLimits,
) -> list[RuleHit]:
    """Validate sizing, leverage (<= 37x), and liquidation safety for dynamic weekly rebalance."""
    hits: list[RuleHit] = []
    dyn = limits.dynamic_weekly
    src = intent.strategy_source if isinstance(intent.strategy_source, dict) else {}

    if intent.intent_type in _OPENS_NEW_RISK:
        if intent.entry is None or intent.entry.risk_budget_pct is None:
            hits.append(
                RuleHit(
                    rule_id="MISSING_RISK_BUDGET",
                    narrative="动态每周调仓开仓缺少单笔风险预算 risk_budget_pct",
                )
            )
        else:
            risk_pct = float(intent.entry.risk_budget_pct)
            if risk_pct > dyn.max_risk_per_trade_pct:
                hits.append(
                    RuleHit(
                        rule_id="MAX_RISK_BUDGET_PCT",
                        trigger_value=risk_pct,
                        limit_value=dyn.max_risk_per_trade_pct,
                        narrative=(
                            f"单笔风险预算 {risk_pct:.2%} 超过上限 {dyn.max_risk_per_trade_pct:.2%}"
                        ),
                    )
                )
            raw_margin = src.get("margin_pct_equity")
            margin_pct = float(raw_margin) if raw_margin is not None else float(intent.entry.size_pct_equity)
            if margin_pct > dyn.max_single_margin_pct:
                hits.append(
                    RuleHit(
                        rule_id="MAX_SINGLE_MARGIN_PCT",
                        trigger_value=margin_pct,
                        limit_value=dyn.max_single_margin_pct,
                        narrative=(
                            f"单笔保证金占比 {margin_pct:.2%} 超过上限 {dyn.max_single_margin_pct:.2%}"
                        ),
                    )
                )
        if dyn.max_open_positions is not None and context.open_position_count >= dyn.max_open_positions:
            hits.append(
                RuleHit(
                    rule_id="MAX_OPEN_POSITIONS",
                    trigger_value=context.open_position_count,
                    limit_value=dyn.max_open_positions,
                    narrative=(
                        f"持仓数 {context.open_position_count} 已达上限 {dyn.max_open_positions}"
                    ),
                )
            )

    if intent.intent_type in _OPENS_NEW_RISK:
        if float(intent.exit.stop_loss_pct) > dyn.max_stop_loss_pct:
            hits.append(
                RuleHit(
                    rule_id="STOP_LOSS_OUT_OF_RANGE",
                    trigger_value=float(intent.exit.stop_loss_pct),
                    limit_value=dyn.max_stop_loss_pct,
                    narrative="止损幅度超过动态风控允许范围",
                )
            )

        eff_max_lev = min(ABSOLUTE_MAX_LEVERAGE, int(dyn.system_max_leverage))
        venue_cap = src.get("venue_max_leverage")
        if venue_cap is not None:
            eff_max_lev = min(eff_max_lev, max(1, int(venue_cap)))
        if intent.leverage > eff_max_lev:
            hits.append(
                RuleHit(
                    rule_id="MAX_LEVERAGE",
                    trigger_value=intent.leverage,
                    limit_value=eff_max_lev,
                    narrative=f"杠杆 {intent.leverage}x 超过上限 {eff_max_lev}x",
                )
            )

        if intent.leverage > 1:
            mmr = Decimal(str(src.get("maint_margin_rate") or "0.005"))
            keep = Decimal("1") - Decimal(str(dyn.liquidation_buffer_pct))
            liq_dist = max(Decimal("0"), (Decimal("1") / Decimal(intent.leverage)) - mmr)
            max_sl = min(liq_dist * keep, (Decimal("1") / Decimal(intent.leverage)) * keep)
            if intent.exit.stop_loss_pct > max_sl:
                hits.append(
                    RuleHit(
                        rule_id="LIQUIDATION_BUFFER",
                        trigger_value=float(intent.exit.stop_loss_pct),
                        limit_value=float(max_sl),
                        narrative=(
                            f"止损距离 {float(intent.exit.stop_loss_pct):.2%} "
                            f"超过强平安全边界 {float(max_sl):.2%}（杠杆 {intent.leverage}x）"
                        ),
                    )
                )
    return hits


def evaluate_pre_rules(
    exposure: ExposureSnapshot,
    intent: TradeIntent,
    context: RiskContext,
    limits: RiskLimits,
    *,
    live_capital_min: Decimal = Decimal("100"),
    live_capital_max: Decimal = Decimal("500"),
    use_trading_state: bool = False,
) -> list[RuleHit]:
    hits: list[RuleHit] = []

    if use_trading_state:
        hits.extend(evaluate_trading_state_rules(intent, context))
    elif exposure.trading_halted:
        hits.append(
            RuleHit(
                rule_id="TRADING_HALTED",
                narrative="系统熔断：交易已暂停",
            )
        )

    if exposure.api_failures >= 5:
        hits.append(
            RuleHit(
                rule_id="API_FAILURES",
                trigger_value=exposure.api_failures,
                limit_value=5,
                narrative="API 连续失败达到上限",
            )
        )

    if intent.symbol in exposure.pending_approval_symbols:
        hits.append(
            RuleHit(
                rule_id="PENDING_APPROVAL_SYMBOL",
                trigger_value=intent.symbol,
                narrative=f"{intent.symbol} 已有待确认信号",
            )
        )

    dynamic_weekly = is_dynamic_weekly_intent(intent) and limits.dynamic_weekly.enabled
    if dynamic_weekly:
        hits.extend(evaluate_dynamic_weekly_pre_rules(intent, context, limits))
    else:
        if exposure.requested_size_pct is not None:
            size_pct = float(exposure.requested_size_pct) * int(intent.leverage)
            if size_pct > limits.max_position_pct:
                hits.append(
                    RuleHit(
                        rule_id="MAX_POSITION_PCT",
                        trigger_value=size_pct,
                        limit_value=limits.max_position_pct,
                        narrative=(
                            f"仓位 {size_pct:.2%} 超过上限 {limits.max_position_pct:.2%}"
                        ),
                    )
                )

        if float(intent.exit.stop_loss_pct) > limits.max_risk_per_trade_pct * 2:
            hits.append(
                RuleHit(
                    rule_id="STOP_LOSS_OUT_OF_RANGE",
                    trigger_value=float(intent.exit.stop_loss_pct),
                    limit_value=limits.max_risk_per_trade_pct * 2,
                    narrative="止损幅度超过风控允许范围",
                )
            )

        if intent.leverage > limits.max_leverage:
            hits.append(
                RuleHit(
                    rule_id="MAX_LEVERAGE",
                    trigger_value=intent.leverage,
                    limit_value=limits.max_leverage,
                    narrative=(
                        f"杠杆 {intent.leverage}x 超过上限 {limits.max_leverage}x"
                    ),
                )
            )

        if intent.leverage > 1:
            liquidation_move = Decimal("1") / Decimal(intent.leverage)
            buffer = Decimal("1") - Decimal(str(limits.liquidation_buffer_pct))
            max_sl = liquidation_move * buffer
            if intent.exit.stop_loss_pct > max_sl:
                hits.append(
                    RuleHit(
                        rule_id="LIQUIDATION_BUFFER",
                        trigger_value=float(intent.exit.stop_loss_pct),
                        limit_value=float(max_sl),
                        narrative=(
                            f"止损距离 {float(intent.exit.stop_loss_pct):.2%} "
                            f"超过强平安全边界 {float(max_sl):.2%}（杠杆 {intent.leverage}x）"
                        ),
                    )
                )

    if intent.intent_type in _OPENS_NEW_RISK:
        if not dynamic_weekly and exposure.open_position_count >= limits.max_open_positions:
            hits.append(
                RuleHit(
                    rule_id="MAX_OPEN_POSITIONS",
                    trigger_value=exposure.open_position_count,
                    limit_value=limits.max_open_positions,
                    narrative=(
                        f"持仓数 {exposure.open_position_count} "
                        f"已达上限 {limits.max_open_positions}"
                    ),
                )
            )
        if exposure.daily_pnl_pct <= Decimal(str(-limits.max_daily_loss_pct)):
            hits.append(
                RuleHit(
                    rule_id="MAX_DAILY_LOSS",
                    trigger_value=float(exposure.daily_pnl_pct),
                    limit_value=-limits.max_daily_loss_pct,
                    narrative=(
                        f"日亏损 {exposure.daily_pnl_pct:.2%} 已达上限，禁止新开仓"
                    ),
                )
            )
        if exposure.live_trading:
            capital = check_live_capital(
                exposure.equity_usdt, live_capital_min, live_capital_max
            )
            if not capital.passed:
                for reason in capital.reasons:
                    hits.append(
                        RuleHit(
                            rule_id="LIVE_CAPITAL",
                            trigger_value=float(exposure.equity_usdt),
                            narrative=reason,
                        )
                    )

    now = datetime.now(timezone.utc)
    valid_until = intent.valid_until
    if valid_until.tzinfo is None:
        valid_until = valid_until.replace(tzinfo=timezone.utc)
    if now > valid_until:
        hits.append(
            RuleHit(
                rule_id="INTENT_EXPIRED",
                narrative="TradeIntent 已过期",
            )
        )

    if intent.entry is None and intent.intent_type.value.startswith("open"):
        hits.append(
            RuleHit(
                rule_id="MISSING_ENTRY",
                narrative="开仓意图缺少 entry",
            )
        )

    return hits


def evaluate_post_rules(
    exposure: ExposureSnapshot,
    intent: TradeIntent,
    context: RiskContext,
    limits: RiskLimits,
    sizing: PortfolioSizingResult | None,
    confirm_price: Decimal | None,
    *,
    live_capital_min: Decimal = Decimal("100"),
    live_capital_max: Decimal = Decimal("500"),
) -> list[RuleHit]:
    # Caller (RiskEngine) re-runs pre_check first; this evaluates post-only rules.
    hits: list[RuleHit] = []

    if requires_approval(intent.intent_type) and confirm_price is not None:
        if intent.entry and intent.entry.price:
            drift = abs(confirm_price - intent.entry.price) / intent.entry.price
            if drift > Decimal(str(limits.price_drift_pct)):
                hits.append(
                    RuleHit(
                        rule_id="PRICE_DRIFT",
                        trigger_value=float(drift),
                        limit_value=limits.price_drift_pct,
                        narrative=(
                            f"价格漂移 {float(drift):.2%} "
                            f"超过阈值 {limits.price_drift_pct:.2%}"
                        ),
                    )
                )

    size_pct = exposure.authorized_size_pct
    if is_dynamic_weekly_intent(intent) and limits.dynamic_weekly.enabled:
        dyn = limits.dynamic_weekly
        if size_pct is not None and float(size_pct) > dyn.max_risk_per_trade_pct:
            hits.append(
                RuleHit(
                    rule_id="MAX_RISK_BUDGET_PCT",
                    trigger_value=float(size_pct),
                    limit_value=dyn.max_risk_per_trade_pct,
                    narrative=(
                        f"sizing 风险预算 {float(size_pct):.2%} "
                        f"超过上限 {dyn.max_risk_per_trade_pct:.2%}"
                    ),
                )
            )
        if sizing is not None and sizing.notional is not None and context.equity_usdt > 0 and intent.leverage > 0:
            margin_pct = float(sizing.notional / (context.equity_usdt * Decimal(intent.leverage)))
            if margin_pct > dyn.max_single_margin_pct:
                hits.append(
                    RuleHit(
                        rule_id="MAX_SINGLE_MARGIN_PCT",
                        trigger_value=margin_pct,
                        limit_value=dyn.max_single_margin_pct,
                        narrative=(
                            f"sizing 保证金占比 {margin_pct:.2%} 超过上限 {dyn.max_single_margin_pct:.2%}"
                        ),
                    )
                )
        return hits

    if size_pct is not None and float(size_pct) > limits.max_position_pct:
        hits.append(
            RuleHit(
                rule_id="MAX_POSITION_PCT",
                trigger_value=float(size_pct),
                limit_value=limits.max_position_pct,
                narrative=(
                    f"sizing 仓位 {float(size_pct):.2%} "
                    f"超过上限 {limits.max_position_pct:.2%}"
                ),
            )
        )

    return hits
