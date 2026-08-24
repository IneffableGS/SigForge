from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.provenance import DecisionProvenance


class IntentType(str, Enum):
    OPEN_LONG = "open_long"
    OPEN_SHORT = "open_short"
    ADD = "add_position"
    REVERSE = "reverse"
    CLOSE = "close"
    STOP_LOSS = "stop_loss"
    TAKE_PROFIT = "take_profit"
    TRAILING_STOP = "trailing_stop"
    FORCE_REDUCE = "force_reduce"
    ADJUST_SL = "adjust_sl"
    ADJUST_TP = "adjust_tp"


class EntrySpec(BaseModel):
    type: Literal["limit", "market"]
    price: Decimal | None = None
    size_pct_equity: Decimal = Field(ge=Decimal("0.01"), le=Decimal("0.10"))
    # Optional absolute notional (USDT) for fixed-notional intents (pilot
    # manual/HITL small-capital path). When set, sizing and order amount use
    # this fixed notional instead of live_equity * size_pct (which drifts when
    # the account equity differs from the request-time equity). Additive; None
    # keeps the legacy percentage-of-equity semantics unchanged.
    notional_usdt: Decimal | None = Field(default=None, gt=Decimal("0"))
    # Risk-budget sizing contract: fraction of equity at risk at the stop.
    # When set, the layer5 sizer MUST use risk-budget sizing (not equity-pct).
    risk_budget_pct: Decimal | None = Field(default=None, gt=Decimal("0"), le=Decimal("1"))


class ExitSpec(BaseModel):
    stop_loss_pct: Decimal = Field(gt=Decimal("0"), le=Decimal("0.10"))
    take_profit_pct: Decimal = Field(gt=Decimal("0"), le=Decimal("0.30"))
    trailing_pct: Decimal | None = None


class TradeIntent(BaseModel):
    intent_id: str
    symbol: str
    intent_type: IntentType
    intent_source: IntentSource | None = None
    correlation_id: str | None = None
    prediction_ref: str | None = None
    signal_ref: str | None = None
    alpha_ref: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    entry: EntrySpec | None = None
    exit: ExitSpec
    valid_until: datetime
    agent_votes: dict
    dissent: list[str]
    thesis_summary: str
    leverage: int = Field(default=1, ge=1)
    margin_mode: Literal["isolated", "cross"] = "isolated"
    strategy_source: dict | None = None
    decision_provenance: DecisionProvenance | None = None
