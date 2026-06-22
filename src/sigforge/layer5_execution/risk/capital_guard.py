from __future__ import annotations

from decimal import Decimal

from sigforge.contracts.execution import RiskCheckResult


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
