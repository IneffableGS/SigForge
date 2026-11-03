"""PnLRecord — single derived PnL truth projection (truth invariant T1, ADR-0515)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class PnLRecord(BaseModel):
    """Canonical PnL projection derived from fills + fees + funding.

    ``status`` is fail-closed: complete only when every required input is
    present; partial when any input is missing (never a fake zero); unknown
    when there is no fill history. ``source_fill_ids`` and ``algorithm_version``
    make the derivation traceable (T6 replay evidence).
    """

    position_id: str
    symbol: str
    status: Literal["complete", "partial", "unknown"]
    algorithm_version: str = "pnl-v1"
    realized_pnl_usdt: Decimal | None = None
    unrealized_pnl_usdt: Decimal | None = None
    fees_usdt: Decimal | None = None
    funding_usdt: Decimal | None = None
    source_fill_ids: list[str] = Field(default_factory=list)
    missing: list[str] = Field(default_factory=list)
    computed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
