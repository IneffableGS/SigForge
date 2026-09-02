from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.execution import OrderResult
from sigforge.contracts.intent import IntentType, TradeIntent
from sigforge.contracts.position import Position
from sigforge.persistence.repository import Repository

_LONG_TYPES = (IntentType.OPEN_LONG, IntentType.ADD)


def build_position_from_execution(
    intent: TradeIntent,
    result: OrderResult,
    repository: Repository | None = None,
) -> Position:
    """Build an intent-preview Position from a single execution result.

    T1/Wave C (ADR-0515): preview-only — never persists and never becomes a
    Position authority. Canonical Position truth is the fill-history projection
    ``repository.recompute_position``. ``repository`` is retained for API
    compatibility and intentionally ignored for writes.
    """
    side = "long" if intent.intent_type in _LONG_TYPES else "short"
    take_profit_ids = [result.take_profit_order_id] if result.take_profit_order_id else []
    position = Position(
        position_id=result.position_id or f"pos-{uuid.uuid4().hex[:10]}",
        symbol=intent.symbol,
        side=side,
        size=result.amount or Decimal("0"),
        entry_price=result.fill_price or Decimal("0"),
        stop_loss_order_id=result.stop_loss_order_id,
        take_profit_order_ids=take_profit_ids,
        stop_loss_price=result.stop_loss_price,
        take_profit_price=result.take_profit_price,
        trailing_pct=intent.exit.trailing_pct,
        trailing_anchor=result.fill_price,
        signal_id=intent.intent_id,
        status="open",
        opened_at=datetime.now(timezone.utc),
        leverage=result.leverage,
        liquidation_price=result.liquidation_price,
    )
    return position
