"""B1: runtime Binance venue-filter validation (reject-only, never adjusts).

The validator reads the venue's LOT_SIZE / MARKET_LOT_SIZE / MIN_NOTIONAL
filters at runtime and rejects any order intent whose executable quantity /
notional falls below the venue minimum. It NEVER rounds quantities up or
changes PM sizing: an under-minimum intent is blocked fail-closed so the
caller cannot submit an illegal order.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import ROUND_CEILING, Decimal
from typing import Any

from sigforge.layer5_execution.risk.sizing import compute_order_amount


class VenueFiltersUnavailableError(RuntimeError):
    """Venue filters could not be resolved (fail-closed)."""


@dataclass(frozen=True)
class VenueOrderFilters:
    min_qty: Decimal
    step_size: Decimal
    min_notional: Decimal


@dataclass(frozen=True)
class VenueValidationResult:
    ok: bool
    reason: str
    min_executable_notional: Decimal | None = None
    order_notional: Decimal | None = None


def parse_market_filters(raw: dict[str, Any]) -> VenueOrderFilters:
    """Normalize an adapter ``market_filters`` payload into Decimals.

    Missing mandatory filters are a hard fail: the validator must never guess
    a minimum when the venue did not provide one.
    """

    min_qty = raw.get("min_qty")
    step_size = raw.get("step_size")
    min_notional = raw.get("min_notional")
    missing = [
        name
        for name, value in (
            ("min_qty", min_qty),
            ("step_size", step_size),
            ("min_notional", min_notional),
        )
        if value is None
    ]
    if missing:
        raise VenueFiltersUnavailableError(
            f"venue filters incomplete (missing: {', '.join(missing)})"
        )
    return VenueOrderFilters(
        min_qty=Decimal(str(min_qty)),
        step_size=Decimal(str(step_size)),
        min_notional=Decimal(str(min_notional)),
    )


def compute_min_executable_notional(
    filters: VenueOrderFilters, price: Decimal
) -> Decimal:
    """Smallest legal market-order notional for the current price.

    ``max(ceil(minQty / stepSize) * stepSize * price, MIN_NOTIONAL)``.
    """

    if price <= 0:
        raise ValueError("price must be positive")
    if filters.step_size <= 0:
        raise VenueFiltersUnavailableError("venue step_size must be positive")
    qty = (
        filters.min_qty / filters.step_size
    ).to_integral_value(rounding=ROUND_CEILING) * filters.step_size
    return max(qty * price, filters.min_notional)


def compute_venue_min_size_pct(
    filters: VenueOrderFilters,
    price: Decimal,
    equity: Decimal,
) -> Decimal:
    """Step-aware venue minimum order size as a fraction of equity.

    The floor is ``ceil(minExec / (step * price)) * step * price / equity`` so
    that after ``amount_to_precision`` (which rounds down to the venue step)
    the executable notional is still >= the venue minimum. Pure math: the PM
    consumes this value and never couples to the exchange.
    """

    if equity <= 0:
        raise ValueError("equity must be positive")
    min_exec = compute_min_executable_notional(filters, price)
    step = filters.step_size
    if step <= 0:
        raise VenueFiltersUnavailableError("venue step_size must be positive")
    qty = (min_exec / (step * price)).to_integral_value(
        rounding=ROUND_CEILING
    ) * step
    floor = qty * price / equity
    # Pre-align UP to the 4-decimal precision the intent path applies
    # (intent_builder rounds size_pct_equity to 4dp). Without this, a
    # 4dp-down rounding could push the final qty below the step boundary
    # (P1 precision hole); B1 remains the reject-only backstop.
    return (floor * Decimal("10000")).to_integral_value(
        rounding=ROUND_CEILING
    ) / Decimal("10000")


class VenueOrderValidator:
    """Reject-only validator using the exact amount OMS would submit."""

    def __init__(self, exchange: Any) -> None:
        self._exchange = exchange
        self._filters_cache: dict[str, VenueOrderFilters] = {}

    def _filters(self, symbol: str) -> VenueOrderFilters:
        if symbol not in self._filters_cache:
            try:
                raw = self._exchange.market_filters(symbol)
            except Exception as exc:  # noqa: BLE001 - fail-closed on resolution
                raise VenueFiltersUnavailableError(
                    f"cannot resolve venue filters for {symbol}: {exc}"
                ) from exc
            self._filters_cache[symbol] = parse_market_filters(raw)
        return self._filters_cache[symbol]

    def validate_intent(
        self,
        intent: Any,
        *,
        price: Decimal,
        equity: Decimal,
    ) -> VenueValidationResult:
        if intent.entry is None:
            return VenueValidationResult(ok=True, reason="no entry to size")
        amount = compute_order_amount(
            equity,
            Decimal(str(intent.entry.size_pct_equity)),
            price,
            int(getattr(intent, "leverage", 1) or 1),
        )
        amount = Decimal(
            str(self._exchange.amount_to_precision(intent.symbol, amount))
        )
        filters = self._filters(intent.symbol)
        min_exec = compute_min_executable_notional(filters, price)
        order_notional = amount * price
        if amount < filters.min_qty or order_notional < min_exec:
            reason = (
                f"{intent.symbol} order below Binance minimums "
                f"(qty {amount} < minQty {filters.min_qty} or "
                f"notional {order_notional} < minExec {min_exec})"
            )
            if order_notional < min_exec:
                # Explicit provenance marker for event-shock / sizing reductions
                # that fall below the venue minimum (design §5.5).
                reason += " size_below_venue_min"
            return VenueValidationResult(
                ok=False,
                reason=reason,
                min_executable_notional=min_exec,
                order_notional=order_notional,
            )
        return VenueValidationResult(
            ok=True,
            reason="venue filters satisfied",
            min_executable_notional=min_exec,
            order_notional=order_notional,
        )
