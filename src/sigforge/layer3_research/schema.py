from __future__ import annotations

from pydantic import BaseModel, Field


class KeyEvent(BaseModel):
    title: str
    impact: float = Field(ge=-1.0, le=1.0)
    source: str = ""


class PartialResearch(BaseModel):
    sentiment_score: float = Field(ge=-1.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    key_events: list[KeyEvent] = Field(default_factory=list)
    event_impact: dict[str, float] = Field(default_factory=dict)
    market_summary: str = ""
    plugin_id: str = ""


class Research(BaseModel):
    symbol: str
    sentiment_score: float = Field(ge=-1.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    key_events: list[KeyEvent] = Field(default_factory=list)
    event_impact: dict[str, float] = Field(default_factory=dict)
    market_summary: str = ""
    news_signal: float | None = Field(
        default=None,
        ge=-1.0,
        le=1.0,
        description="Headline / news_intelligence signal mixed into L4 sentiment weight",
    )
    news_headline_count: int = Field(default=0, ge=0)
