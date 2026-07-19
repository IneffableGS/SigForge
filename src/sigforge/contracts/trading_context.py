from __future__ import annotations

from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, Field

from sigforge.contracts.trading_state import TradingState


class TradingMode(StrEnum):
    PAPER = "paper"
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
