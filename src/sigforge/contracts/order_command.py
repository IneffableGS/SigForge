from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, model_validator

from sigforge.contracts.intent import ExitSpec, IntentType


class OrderCommand(BaseModel):
    """Policy 通过后的授权执行指令。状态机 M1 不做。"""

    command_id: str
    intent_id: str
    policy_verdict_ref: str
    symbol: str
    side: Literal["long", "short"]
    intent_type: IntentType | None = None
    order_type: Literal["limit", "market"]
    price: Decimal | None = None
    requested_size_pct: Decimal
    authorized_quantity: Decimal | None = None
    authorized_size_pct: Decimal | None = None
    leverage: int = 1
    margin_mode: Literal["isolated", "cross"] = "isolated"
    exit: ExitSpec | None = None
    valid_until: datetime | None = None
    correlation_id: str | None = None

    @model_validator(mode="after")
    def require_authorized_size(self) -> "OrderCommand":
        if self.authorized_quantity is None and self.authorized_size_pct is None:
            raise ValueError("an authorized quantity or size percentage is required")
        return self
