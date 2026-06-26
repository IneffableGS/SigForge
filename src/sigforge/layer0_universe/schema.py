from __future__ import annotations

from pydantic import BaseModel, Field


class UniverseSymbolInfo(BaseModel):
    symbol: str
    volume_24h_usdt: float | None = None
    last_price: float | None = None
    percentage_24h: float | None = None


class UniverseStats(BaseModel):
    exchange: str
    market_type: str
    quote: str
    mode: str
    total_markets: int = 0
    after_filters: int = 0
    min_volume_24h_usdt: float = 0.0
    max_volume_24h_usdt: float = 0.0
    cached_at: str | None = None


class UniverseListResult(BaseModel):
    symbols: list[str] = Field(default_factory=list)
    total: int = 0
    limit: int = 50
    offset: int = 0
    mode: str = "watchlist"
