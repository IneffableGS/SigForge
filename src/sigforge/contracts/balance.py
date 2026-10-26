"""BalanceObservation — exchange-authoritative balance view (truth invariant T1, ADR-0515)."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class BalanceObservation(BaseModel):
    """A balance observation with explicit authority semantics.

    Only a venue (exchange) observation is authoritative
    (``is_authoritative=True``). Local projections/caches are never
    authoritative and must never be presented as exchange truth.
    """

    asset: str
    free: Decimal
    total: Decimal
    source: Literal["exchange", "local_projection"]
    observed_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @property
    def is_authoritative(self) -> bool:
        return self.source == "exchange"
