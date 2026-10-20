from __future__ import annotations

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field, model_validator

from sigforge.contracts.trading_state import TradingState


class TradingMode(StrEnum):
    PAPER = "paper"
    DRY_RUN = "dry_run"
    TESTNET = "testnet"
    LIVE = "live"


class ExecutionBackend(StrEnum):
    NATIVE = "native"


class CapitalLimit(BaseModel):
    min_usdt: Decimal | None = None
    max_usdt: Decimal | None = None


class TradingContext(BaseModel):
    """ModeRuntime output — drives spine binding without forking the pipeline."""

    mode: TradingMode
    venue: str = Field(min_length=1)
    execution_backend: ExecutionBackend = ExecutionBackend.NATIVE
    risk_profile: str
    approval_policy: str
    capital_limit: CapitalLimit
    allow_real_order: bool = False
    kill_switch: bool = False
    trading_state: TradingState = TradingState.NORMAL
    promotion_locked: bool = False
    emergency_reason: str | None = None

    @model_validator(mode="after")
    def _dry_run_forbids_real_orders(self) -> TradingContext:
        if self.mode == TradingMode.DRY_RUN and self.allow_real_order:
            raise ValueError("allow_real_order must be False when mode is DRY_RUN")
        return self

