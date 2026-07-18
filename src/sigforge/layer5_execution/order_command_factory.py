from __future__ import annotations

from decimal import Decimal
from uuid import uuid4

from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.order_command import OrderCommand
from sigforge.contracts.policy import PolicyVerdict, PolicyVerdictPartial
from sigforge.layer5_execution.risk.sizing import compute_order_amount

_SIDE_BY_INTENT_TYPE: dict[IntentType, str] = {
    IntentType.OPEN_LONG: "long",
    IntentType.OPEN_SHORT: "short",
    IntentType.ADD: "long",
    IntentType.REVERSE: "long",
}


def from_intent_and_partial(
    intent: TradeIntent,
    partial: PolicyVerdictPartial,
    *,
    equity: Decimal,
    price: Decimal,
) -> OrderCommand | None:
    """Build an authorized OrderCommand from an allowed policy verdict.

    Never returns a command without ``partial.allowed`` — the policy verdict is the
    only source of execution authorization for the OrderCommand path.
    """
    if not partial.allowed:
        return None

    side = _SIDE_BY_INTENT_TYPE.get(intent.intent_type, "long")

    if intent.entry is not None:
        requested_size_pct = intent.entry.size_pct_equity
        order_type = intent.entry.type
        command_price = intent.entry.price
    else:
        requested_size_pct = Decimal("0")
        order_type = "market"
        command_price = None

    # M1: authorized ≈ requested (no independent portfolio sizing yet).
    authorized_size_pct = requested_size_pct
    authorized_quantity = None
    sizing_price = command_price or price
    if sizing_price and sizing_price > 0 and requested_size_pct > 0:
        authorized_quantity = compute_order_amount(
            equity, requested_size_pct, sizing_price, intent.leverage
        )

    return OrderCommand(
        command_id=str(uuid4()),
        intent_id=intent.intent_id,
        policy_verdict_ref=partial.partial_id,
        symbol=intent.symbol,
        side=side,
        intent_type=intent.intent_type,
        order_type=order_type,
        price=command_price,
        requested_size_pct=requested_size_pct,
        authorized_quantity=authorized_quantity,
        authorized_size_pct=authorized_size_pct,
        leverage=intent.leverage,
        margin_mode=intent.margin_mode,
        exit=intent.exit,
        correlation_id=intent.correlation_id,
    )


def from_intent_and_policy(
    intent: TradeIntent,
    verdict: PolicyVerdict,
    *,
    equity: Decimal,
    price: Decimal,
) -> OrderCommand | None:
    """Build an OrderCommand from a full PolicyVerdict (M3 spine path).

    Returns ``None`` when the verdict is not allowed. Authorized size comes from
    ``verdict.sizing`` when present; without sizing, falls back to requested size.
    """
    if not verdict.allowed:
        return None

    side = _SIDE_BY_INTENT_TYPE.get(intent.intent_type, "long")

    if intent.entry is not None:
        requested_size_pct = intent.entry.size_pct_equity
        order_type = intent.entry.type
        command_price = intent.entry.price
    else:
        requested_size_pct = Decimal("0")
        order_type = "market"
        command_price = None

    sizing = verdict.sizing
    if sizing is not None:
        authorized_size_pct = (
            sizing.target_size_pct
            if sizing.target_size_pct is not None
            else requested_size_pct
        )
        authorized_quantity = sizing.authorized_quantity
        if (
            authorized_quantity is None
            and authorized_size_pct is not None
            and authorized_size_pct > 0
        ):
            sizing_price = command_price or price
            if sizing_price and sizing_price > 0:
                authorized_quantity = compute_order_amount(
                    equity, authorized_size_pct, sizing_price, intent.leverage
                )
    else:
        # Prefer sizing when allowed; fallback keeps M1-compatible behavior.
        authorized_size_pct = requested_size_pct
        authorized_quantity = None
        sizing_price = command_price or price
        if sizing_price and sizing_price > 0 and requested_size_pct > 0:
            authorized_quantity = compute_order_amount(
                equity, requested_size_pct, sizing_price, intent.leverage
            )

    if authorized_quantity is None and authorized_size_pct is None:
        return None

    return OrderCommand(
        command_id=str(uuid4()),
        intent_id=intent.intent_id,
        policy_verdict_ref=verdict.verdict_id,
        symbol=intent.symbol,
        side=side,
        intent_type=intent.intent_type,
        order_type=order_type,
        price=command_price,
        requested_size_pct=requested_size_pct,
        authorized_quantity=authorized_quantity,
        authorized_size_pct=authorized_size_pct,
        leverage=intent.leverage,
        margin_mode=intent.margin_mode,
        exit=intent.exit,
        correlation_id=intent.correlation_id,
    )
