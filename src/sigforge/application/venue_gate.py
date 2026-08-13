"""Application-level B1 venue gate (reject-only, never adjusts sizing)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from sigforge.application.venue_filters import VenueOrderValidator


@dataclass(frozen=True)
class VenueGateResult:
    blocked: bool
    message: str
    min_executable_notional: Decimal | None = None
    order_notional: Decimal | None = None


async def evaluate_intent_venue_gate(
    app: Any,
    intent: Any,
    *,
    dry_run: bool = False,
) -> VenueGateResult | None:
    """Block an intent whose executable order falls below venue minimums.

    Returns ``None`` when the intent passes; otherwise a blocked result.
    The validator computes the exact amount OMS would submit and NEVER rounds
    it upward: under-minimum orders are rejected fail-closed.
    """

    if str(getattr(app, "mode", "")).lower() != "live":
        return None
    if intent is None or getattr(intent, "entry", None) is None:
        return None
    pipeline = getattr(app, "pipeline", None)
    if pipeline is None:
        return None
    exchange = getattr(pipeline, "exchange", None)
    if exchange is None or not hasattr(exchange, "market_filters"):
        return None
    context = pipeline._context(intent)
    price = getattr(intent.entry, "price", None) or context.current_price
    result = VenueOrderValidator(exchange).validate_intent(
        intent,
        price=Decimal(str(price)),
        equity=Decimal(str(context.equity_usdt)),
    )
    if result.ok:
        return None
    prefix = "dry-run: " if dry_run else ""
    return VenueGateResult(
        blocked=True,
        message=(
            f"{prefix}venue filter blocked: {result.reason} "
            f"(order_notional={result.order_notional} "
            f"min_executable={result.min_executable_notional})"
        ),
        min_executable_notional=result.min_executable_notional,
        order_notional=result.order_notional,
    )
