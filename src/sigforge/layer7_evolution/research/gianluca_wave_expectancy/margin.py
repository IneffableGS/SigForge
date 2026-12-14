"""Isolated-margin leverage sizing, Binance Tier-1 liquidation math, and Decimal step quantization.

All rounding strictly truncates DOWN toward zero (never rounds up past risk budgets or
manufactures an illegal quantity). Pure math with zero exchange/network coupling.
"""

from __future__ import annotations

import math
from decimal import ROUND_DOWN, Decimal

from sigforge.layer7_evolution.research.gianluca_wave_expectancy.config import (
    DEFAULT_BINANCE_LEVERAGE_BRACKETS,
    DEFAULT_GENERIC_LEVERAGE_BRACKETS,
    CompoundingSizingConfig,
    EquityMode,
    LeverageBracketTier,
    PerpetualVenueConstraint,
)


def compute_effective_equity(
    current_equity: float,
    *,
    initial_equity: float,
    compounding: CompoundingSizingConfig,
) -> float:
    """Compute effective sizing equity respecting compounding mode, allocation fraction, and equity cap."""
    if not (math.isfinite(current_equity) and math.isfinite(initial_equity)):
        return 0.0
    if current_equity <= 0.0 or initial_equity <= 0.0:
        return 0.0

    if compounding.equity_mode is EquityMode.FIXED_BASE_EQUITY:
        base = float(initial_equity)
    else:
        base = float(current_equity)

    allocated = base * float(compounding.equity_allocation_pct)
    if compounding.max_equity_cap_usdt is not None:
        allocated = min(allocated, float(compounding.max_equity_cap_usdt))
    return max(0.0, float(allocated))


def resolve_leverage_bracket(
    notional: float,
    constraint: PerpetualVenueConstraint,
) -> LeverageBracketTier:
    """Resolve Binance USDT-M notional leverage bracket tier for ``notional``.

    Uses explicit ``constraint.leverage_brackets`` when provided; otherwise falls back to the
    built-in Binance symbol table while preserving any custom Tier-1 ``maintenance_margin_rate``
    or ``maintenance_amount`` set on ``constraint``.
    """
    tiers = constraint.leverage_brackets
    if not tiers:
        sym = str(constraint.symbol).strip().upper()
        base_tiers = DEFAULT_BINANCE_LEVERAGE_BRACKETS.get(sym, DEFAULT_GENERIC_LEVERAGE_BRACKETS)
        first = base_tiers[0]
        if (
            abs(float(constraint.maintenance_margin_rate) - first.maint_margin_ratio) > 1e-12
            or abs(float(constraint.maintenance_amount) - first.cum) > 1e-12
        ):
            custom_first = LeverageBracketTier(
                bracket=first.bracket,
                notional_floor=first.notional_floor,
                notional_cap=first.notional_cap,
                initial_leverage=first.initial_leverage,
                maint_margin_ratio=float(constraint.maintenance_margin_rate),
                cum=float(constraint.maintenance_amount),
            )
            tiers = (custom_first, *base_tiers[1:])
        else:
            tiers = base_tiers

    n = max(0.0, float(notional)) if math.isfinite(notional) else 0.0
    for tier in tiers:
        if tier.notional_floor <= n < tier.notional_cap:
            return tier
    return tiers[-1]


def compute_dynamic_isolated_leverage(
    stop_dist: float,
    *,
    target_notional: float,
    constraint: PerpetualVenueConstraint,
    max_leverage: int = 15,
    safety_factor: float = 0.45,
) -> tuple[int, LeverageBracketTier, bool]:
    """Compute isolated leverage capped by user limit, Binance notional bracket, and stop distance.

    Returns ``(effective_leverage, matched_tier, was_bracket_downgraded)``.
    """
    stop_linked = compute_isolated_leverage(
        stop_dist,
        max_leverage=max_leverage,
        safety_factor=safety_factor,
    )
    tier = resolve_leverage_bracket(target_notional, constraint)
    eff_lev = int(max(1, min(stop_linked, int(tier.initial_leverage))))
    was_downgraded = int(tier.initial_leverage) < stop_linked
    return eff_lev, tier, was_downgraded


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
    maint_margin_rate: float | None = None,
    maint_amount: float | None = None,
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
    mmr = float(constraint.maintenance_margin_rate if maint_margin_rate is None else maint_margin_rate)
    ma = float(constraint.maintenance_amount if maint_amount is None else maint_amount)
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
    "compute_dynamic_isolated_leverage",
    "compute_effective_equity",
    "compute_isolated_leverage",
    "compute_isolated_liquidation_price",
    "quantize_order_quantity",
    "resolve_leverage_bracket",
]
