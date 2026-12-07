"""Isolated-margin leverage sizing, Binance Tier-1 liquidation math, and Decimal step quantization.

All rounding strictly truncates DOWN toward zero (never rounds up past risk budgets or
manufactures an illegal quantity). Pure math with zero exchange/network coupling.
"""

from __future__ import annotations

import math
from decimal import ROUND_DOWN, Decimal

from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    PerpetualVenueConstraint,
)


def compute_isolated_leverage(
    stop_dist: float,
    *,
    max_leverage: int = 15,
    safety_factor: float = 0.45,
) -> int:
    """Link isolated leverage automatically to stop distance: ``min(max_leverage, floor(0.45 / stop_dist))``.

    Guarantees liquidation distance remains >= ~2x stop distance (ignoring extreme fee/funding shocks,
    which are separately simulated via explicit Binance maintenance-margin liquidation checks).
    """
    if not math.isfinite(stop_dist) or stop_dist <= 0.0:
        raise ValueError(f"stop_dist must be finite and positive, got {stop_dist}")
    if max_leverage < 1:
        raise ValueError(f"max_leverage must be >= 1, got {max_leverage}")
    raw_lev = math.floor(float(safety_factor) / float(stop_dist))
    return int(max(1, min(int(max_leverage), raw_lev)))


def compute_isolated_liquidation_price(
    side: str,
    *,
    entry_price: float,
    qty: float,
    isolated_wallet_balance: float,
    constraint: PerpetualVenueConstraint,
) -> float:
    """Compute Binance USDT-M isolated-margin liquidation price.

    Trigger condition:
        ``isolated_wallet_balance + unrealized_pnl(P) <= abs(Q) * P * MMR - MA``

    - Long:  ``P_liq = (Q * P_entry - WB - MA) / (Q * (1 - MMR))``
    - Short: ``P_liq = (Q * P_entry + WB + MA) / (Q * (1 + MMR))``

    Returns ``0.0`` for longs if fully collateralized (liquidation unreachable), and
    ``math.inf`` for shorts if unreachable.
    """
    if side not in ("long", "short"):
        raise ValueError(f"invalid side: {side!r}")
    if entry_price <= 0.0 or qty <= 0.0:
        raise ValueError("entry_price and qty must be positive")
    mmr = float(constraint.maintenance_margin_rate)
    ma = float(constraint.maintenance_amount)
    wb = float(isolated_wallet_balance)

    if side == "long":
        denom = qty * (1.0 - mmr)
        if denom <= 0.0:
            return entry_price
        liq = (qty * entry_price - wb - ma) / denom
        return max(0.0, float(liq))

    denom = qty * (1.0 + mmr)
    liq = (qty * entry_price + wb + ma) / denom
    return max(0.0, float(liq))


def quantize_order_quantity(
    target_notional: float,
    entry_price: float,
    constraint: PerpetualVenueConstraint,
) -> tuple[float, float, str | None]:
    """Quantize target notional to venue ``step_size`` (ROUND_DOWN) and validate ``min_qty`` / ``min_notional``.

    Returns ``(qty, notional, rejection_reason)``. When rejected, ``qty == 0.0`` and ``notional == 0.0``.
    """
    if not (math.isfinite(target_notional) and math.isfinite(entry_price)):
        return 0.0, 0.0, "NON_FINITE_SIZING_INPUT"
    if target_notional <= 0.0 or entry_price <= 0.0:
        return 0.0, 0.0, "NON_POSITIVE_NOTIONAL"

    d_price = Decimal(str(entry_price))
    d_notional = Decimal(str(target_notional))
    d_step = Decimal(str(constraint.step_size))
    d_min_qty = Decimal(str(constraint.min_qty))
    d_min_notional = Decimal(str(constraint.min_notional))

    raw_qty = d_notional / d_price
    steps = (raw_qty / d_step).to_integral_value(rounding=ROUND_DOWN)
    q_qty = steps * d_step
    if q_qty < d_min_qty or q_qty <= 0:
        return 0.0, 0.0, "BELOW_MIN_QTY_OR_STEP_SIZE"

    q_notional = q_qty * d_price
    if q_notional < d_min_notional:
        return 0.0, 0.0, "BELOW_MIN_NOTIONAL"

    return float(q_qty), float(q_notional), None


__all__ = [
    "compute_isolated_leverage",
    "compute_isolated_liquidation_price",
    "quantize_order_quantity",
]
