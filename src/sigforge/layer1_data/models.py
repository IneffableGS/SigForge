from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field


class DataKind(StrEnum):
    OHLCV = "ohlcv"
    TICK = "tick"
    ORDERBOOK = "orderbook"
    FUNDING = "funding"
    OPEN_INTEREST = "open_interest"
    ONCHAIN = "onchain"
    NEWS = "news"
    SOCIAL = "social"
    MACRO = "macro"


class DataQuery(BaseModel):
    symbol: str
    kind: DataKind
    timeframe: str | None = None
    limit: int = Field(default=100, ge=1, le=1000)


class SnapshotQuery(BaseModel):
    symbol: str
    timeframe: str = "1h"
    ohlcv_limit: int = Field(default=100, ge=1, le=1000)
    news_limit: int = Field(default=10, ge=0, le=50)


class OHLCVBar(BaseModel):
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float


class NewsItem(BaseModel):
    title: str
    url: str = ""
    published_at: datetime | None = None
    source: str = ""


class MarketSnapshot(BaseModel):
    symbol: str
    timeframe: str = "1h"
    ohlcv: list[OHLCVBar] = Field(default_factory=list)
    funding_rate: float | None = None
    open_interest: float | None = None
    fear_greed_index: int | None = None
    news: list[NewsItem] = Field(default_factory=list)
    onchain: dict | None = None
    macro: dict | None = None
    metadata: dict = Field(default_factory=dict)
