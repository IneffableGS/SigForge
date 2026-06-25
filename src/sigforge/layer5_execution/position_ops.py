from __future__ import annotations

from decimal import Decimal

from sigforge.contracts.position import Position

REDUCE_FRACTION = Decimal("0.5")


def exit_side_for(position: Position) -> str:
    return "sell" if position.side == "long" else "buy"


def entry_side_for_intent(intent_type, open_position: Position | None) -> str | None:
    from sigforge.contracts.intent import IntentType

    if intent_type in (IntentType.OPEN_LONG, IntentType.ADD):
        if open_position and open_position.side == "short":
            return "sell"
        return "buy"
    if intent_type == IntentType.OPEN_SHORT:
        return "sell"
    if intent_type == IntentType.REVERSE and open_position:
        return "buy" if open_position.side == "short" else "sell"
    return None


def reduce_amount(position: Position, fraction: Decimal = REDUCE_FRACTION) -> Decimal:
    return position.size * fraction
