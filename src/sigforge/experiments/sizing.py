"""Experiment 0 venue-aware sizing (non-Frozen experiment plane).

Why this module exists
----------------------
The frozen layer5 execution path computes an entry order as

    amount = compute_order_amount(equity, size_pct, price, leverage,
                                  notional_usdt=entry.notional_usdt)
           = quantize_5dp(entry.notional_usdt * leverage / price)
    if entry.notional_usdt is not None:
        amount = exchange.amount_to_precision_ceil(symbol, amount)   # rounds UP

and takes ``price = confirm_price`` unless the intent carries ``entry.price``
(``oms.py::_execute_open``; ``layer5_execution`` is Frozen and is NOT modified
here).

Two consequences must be handled inside the experiment plane:

1. ``amount_to_precision_ceil`` may round the quantity UP to the venue step, so
   the executable notional can exceed the declared Experiment 0 cap whenever the
   raw quantity is not already a step multiple.
2. Without ``entry.price`` the sizing price is the confirm-time price, so no
   quantity chosen at propose time can bound the executable notional.

This module therefore:

* reads the venue step (``LOT_SIZE.stepSize``) read-only from the exchange;
* floors the quantity to an exact step multiple (>= the frozen 5-decimal OMS
  quantum, so the OMS quantization stays exact and its ceiling becomes a
  no-op);
* leaves headroom for the execution-price drift the risk plane permits
  (``price_drift_pct``; beyond that drift the existing PRICE_DRIFT rule rejects
  the order fail-closed);
* freezes that reference price in the intent (``EntrySpec.price``) so the
  frozen sizing is deterministic at execution time while the order stays MARKET.

Nothing here certifies, authorizes, sizes beyond the declared cap, or contacts
the venue.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_FLOOR, Decimal
from typing import Any

from sigforge.experiments.contracts import ExperimentalStrategyDefinition

# Frozen layer5 order-amount quantum (``compute_order_amount`` /
# ``_size_fixed_notional`` quantize to 5 decimals).
OMS_AMOUNT_QUANTUM = Decimal("0.00001")

# Experiment 0 execution-price drift allowance. MUST stay >= the drift the
# risk plane actually enforces for this profile
# (``config/research/experiment0/sigforge_risk.yaml: price_drift_pct``), which
# is asserted by tests/test_experiment0_venue_step_sizing.py.
EXPERIMENT_PRICE_DRIFT_PCT = Decimal("0.005")


@dataclass(frozen=True)
class VenueAlignedSizing:
    """One step-aligned entry sizing that cannot exceed the declared cap."""

    step_size: Decimal
    reference_price: Decimal
    quantity: Decimal
    pre_leverage_notional: Decimal
    executable_notional: Decimal
    worst_case_notional: Decimal
    declared_notional_cap: Decimal
    price_drift_pct: Decimal

    def manifest(self) -> dict[str, Any]:
        return {
            "step_size": str(self.step_size),
            "reference_price": str(self.reference_price),
            "quantity": str(self.quantity),
            "pre_leverage_notional": str(self.pre_leverage_notional),
            "executable_notional": str(self.executable_notional),
            "worst_case_notional": str(self.worst_case_notional),
            "declared_notional_cap": str(self.declared_notional_cap),
            "price_drift_pct": str(self.price_drift_pct),
        }


def _positive_decimal(value: Any) -> Decimal | None:
    if value is None:
        return None
    try:
        parsed = Decimal(str(value))
    except (ArithmeticError, ValueError):
        return None
    return parsed if parsed > 0 else None


def resolve_venue_step(exchange: Any, symbol: str) -> Decimal | None:
    """Read-only venue quantity step (``LOT_SIZE.stepSize``) or ``None``."""
    filters = getattr(exchange, "market_filters", None)
    if not callable(filters):
        return None
    try:
        info = filters(symbol) or {}
    except Exception:  # noqa: BLE001 - unavailable filters fail closed at the caller
        return None
    return _positive_decimal(info.get("step_size"))


def resolve_venue_min_notional(exchange: Any, symbol: str) -> Decimal | None:
    """Read-only venue ``MIN_NOTIONAL`` (best effort; ``None`` when unknown)."""
    filters = getattr(exchange, "market_filters", None)
    if not callable(filters):
        return None
    try:
        info = filters(symbol) or {}
    except Exception:  # noqa: BLE001
        return None
    return _positive_decimal(info.get("min_notional"))


def align_order_to_venue_step(
    *,
    definition: ExperimentalStrategyDefinition,
    step_size: Decimal,
    reference_price: Decimal,
    price_drift_pct: Decimal = EXPERIMENT_PRICE_DRIFT_PCT,
    min_notional: Decimal | None = None,
) -> VenueAlignedSizing | None:
    """Largest step-aligned sizing whose worst-case notional is within the cap.

    Returns ``None`` (fail closed) when the declared cap cannot be expressed as
    a legal venue order at this price/step.
    """
    step = _positive_decimal(step_size)
    price = _positive_decimal(reference_price)
    if step is None or price is None:
        return None
    # Keep the quantity exactly representable in the frozen 5-decimal
    # quantization so the OMS ``amount_to_precision_ceil`` cannot change it.
    effective_step = max(step, OMS_AMOUNT_QUANTUM)
    drift = max(Decimal("0"), Decimal(str(price_drift_pct)))
    cap = Decimal(str(definition.notional_cap_usdt))
    leverage = Decimal(int(definition.leverage))

    price_worst_case = price * (Decimal("1") + drift)
    max_quantity = (cap / price_worst_case / effective_step).to_integral_value(
        rounding=ROUND_FLOOR
    )
    if max_quantity <= 0:
        return None
    quantity = max_quantity * effective_step
    executable_notional = quantity * price
    if min_notional is not None and executable_notional < Decimal(str(min_notional)):
        # A legal order inside the cap is impossible at this price/step.
        return None
    return VenueAlignedSizing(
        step_size=effective_step,
        reference_price=price,
        quantity=quantity,
        pre_leverage_notional=executable_notional / leverage,
        executable_notional=executable_notional,
        worst_case_notional=quantity * price_worst_case,
        declared_notional_cap=cap,
        price_drift_pct=drift,
    )
