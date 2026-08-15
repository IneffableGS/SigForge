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
    DERIVATIVES = "derivatives"
    DEFI = "defi"
    NEWS = "news"
    SOCIAL = "social"
    MACRO = "macro"


class DataQuery(BaseModel):
    symbol: str
    kind: DataKind
    timeframe: str | None = None
    limit: int = Field(default=100, ge=1, le=1000)
    since: int | None = None


class SnapshotQuery(BaseModel):
    symbol: str
    timeframe: str = "1h"
    market_type: str = "future"
    ohlcv_limit: int = Field(default=100, ge=1, le=1000)
    news_limit: int = Field(default=10, ge=0, le=50)
    orderbook_depth: int = Field(default=20, ge=5, le=100)
    agg_trade_limit: int = Field(default=200, ge=10, le=1000)


class OHLCVBar(BaseModel):
    timestamp: int
    open: float
    high: float
    low: float
    close: float
    volume: float
    quote_volume: float | None = None
    taker_buy_volume: float | None = None
    trade_count: int | None = None
    is_closed: bool = True


class NewsItem(BaseModel):
    title: str
    url: str = ""
    published_at: datetime | None = None
    source: str = ""
    # P1-B: severity metadata produced by the news source layer but previously
    # dropped at the model boundary.
    impact_hint: str = ""
    regulatory_tag: str = ""
    coverage_hint: str = ""


class MarketSnapshot(BaseModel):
    symbol: str
    timeframe: str = "1h"
    market_type: str = "future"
    analysis_venue: str | None = None
    captured_at: datetime | None = None
    ohlcv: list[OHLCVBar] = Field(default_factory=list)
    funding_rate: float | None = None
    open_interest: float | None = None
    mark_price: float | None = None
    index_price: float | None = None
    orderbook: dict | None = None
    orderflow: dict | None = None
    fear_greed_index: int | None = None
    news: list[NewsItem] = Field(default_factory=list)
    onchain: dict | None = None
    derivatives: dict | None = None
    defi: dict | None = None
    macro: dict | None = None
    metadata: dict = Field(default_factory=dict)
