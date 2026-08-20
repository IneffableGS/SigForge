from __future__ import annotations

from decimal import Decimal

from sigforge.contracts.execution import RiskCheckResult
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.core.config.settings import CapitalThinLimitsSettings


def check_live_capital(
    equity_usdt: Decimal,
    minimum: Decimal,
    maximum: Decimal,
) -> RiskCheckResult:
    reasons: list[str] = []
    if equity_usdt < minimum:
        reasons.append(f"账户权益 {equity_usdt} USDT 低于下限 {minimum} USDT")
    if equity_usdt > maximum:
        reasons.append(f"账户权益 {equity_usdt} USDT 超过上限 {maximum} USDT")
    return RiskCheckResult(passed=len(reasons) == 0, reasons=reasons, phase="pre")


_OPEN_LIKE = frozenset(
    {
        IntentType.OPEN_LONG,
        IntentType.OPEN_SHORT,
        IntentType.ADD,
        IntentType.REVERSE,
    }
)


def check_thin_capital_limits(
    intent: TradeIntent,
    *,
    equity_usdt: Decimal,
    open_position_count: int,
    daily_pnl_pct: Decimal,
    total_open_notional_usdt: Decimal,
    limits: CapitalThinLimitsSettings,
) -> RiskCheckResult:
    """Small-capital live guards — OPEN only; CLOSE/REDUCE unaffected by caller."""
    reasons: list[str] = []
    max_capital = Decimal(str(limits.live_capital_max_usdt))
    if equity_usdt > max_capital:
        reasons.append(
            f"[THIN_CAPITAL] equity {equity_usdt} USDT exceeds live_capital_max {max_capital}"
        )

    max_orders = int(limits.max_open_orders)
    if open_position_count >= max_orders:
        reasons.append(
            f"[THIN_CAPITAL] open positions {open_position_count} >= max_open_orders {max_orders}"
        )

    max_exposure = Decimal(str(limits.max_total_exposure_usdt))
    if total_open_notional_usdt > max_exposure:
        reasons.append(
            f"[THIN_CAPITAL] total exposure {total_open_notional_usdt} USDT "
            f"> max_total_exposure {max_exposure}"
        )

    max_daily_loss = limits.effective_max_daily_loss_usdt()
    daily_loss_usdt = equity_usdt * daily_pnl_pct
    if daily_loss_usdt < -max_daily_loss:
        reasons.append(
            f"[THIN_CAPITAL] daily loss {daily_loss_usdt} USDT exceeds cap {max_daily_loss}"
        )

    if intent.intent_type in _OPEN_LIKE and intent.entry is not None:
        proposed = (
            equity_usdt
            * Decimal(str(intent.entry.size_pct_equity))
            * Decimal(int(intent.leverage))
        )
        max_notional = Decimal(str(limits.max_position_notional_usdt))
        if proposed > max_notional:
            reasons.append(
                f"[THIN_CAPITAL] proposed notional {proposed} USDT "
                f"> max_position_notional {max_notional}"
            )

    return RiskCheckResult(passed=len(reasons) == 0, reasons=reasons, phase="pre")
