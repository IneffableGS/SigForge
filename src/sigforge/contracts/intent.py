from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

from sigforge.contracts.canonical_serialization import (
    canonical_decimal,
    canonical_timestamp,
    fingerprint,
)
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
    # Production authorization (HG-D7-PRODUCTION-EXECUTION-AUTHORIZATION-001): the canonical
    # ProductionExecutionAuthorization this execution intent is bound to.
    # CONDITIONAL identity key: an intent without an authorization binding keeps
    # its exact historical canonical payload / intent_id (empty -> key dropped),
    # while a production intent binds the authorization into its identity.
    authorization_id: str | None = None

    def canonical_payload(self) -> dict:
        """Return the replay-stable decision→intent adapter TradeIntent identity payload.

        ``intent_id`` and correlation are derived/runtime metadata.  The
        validity timestamp is likewise excluded so re-recording the same
        canonical intent does not manufacture a new identity.  The legacy
        ``strategy_source`` dict is deliberately excluded; decision→intent adapter uses the typed
        ``decision_provenance`` carrier instead.
        """

        payload = self.model_dump(mode="json")
        for field_name in ("intent_id", "correlation_id", "strategy_source"):
            payload.pop(field_name, None)
        if not str(payload.get("authorization_id") or ""):
            payload.pop("authorization_id", None)
        payload["confidence"] = canonical_decimal(
            Decimal(str(self.confidence)), field="trade_intent.confidence"
        )
        if payload.get("valid_until") is not None:
            payload["valid_until"] = canonical_timestamp(
                payload["valid_until"], field="trade_intent.valid_until"
            )
        if isinstance(payload.get("entry"), dict):
            for field_name in (
                "price",
                "size_pct_equity",
                "notional_usdt",
                "risk_budget_pct",
            ):
                value = payload["entry"].get(field_name)
                if value is not None:
                    payload["entry"][field_name] = canonical_decimal(
                        value, field=f"trade_intent.entry.{field_name}"
                    )
        if isinstance(payload.get("exit"), dict):
            for field_name in (
                "stop_loss_pct",
                "take_profit_pct",
                "trailing_pct",
            ):
                value = payload["exit"].get(field_name)
                if value is not None:
                    payload["exit"][field_name] = canonical_decimal(
                        value, field=f"trade_intent.exit.{field_name}"
                    )
        payload["fingerprint_target"] = "trade_intent_v1"
        return payload

    @property
    def computed_intent_id(self) -> str:
        return fingerprint(self.canonical_payload())
