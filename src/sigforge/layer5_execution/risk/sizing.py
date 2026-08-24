from __future__ import annotations

from decimal import Decimal


def compute_order_amount(
    equity_usdt: Decimal,
    size_pct_equity: Decimal,
    price: Decimal,
    leverage: int = 1,
    notional_usdt: Decimal | None = None,
) -> Decimal:
    if price <= 0:
        raise ValueError("price must be positive")
    if notional_usdt is not None:
        notional = Decimal(notional_usdt) * Decimal(leverage)
    else:
        notional = equity_usdt * size_pct_equity * Decimal(leverage)
    amount = notional / price
    return amount.quantize(Decimal("0.00001"))
