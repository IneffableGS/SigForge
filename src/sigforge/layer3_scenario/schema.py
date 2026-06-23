from __future__ import annotations

from pydantic import BaseModel, Field


class ScenarioForecast(BaseModel):
    symbol: str
    scenario_bull_prob: float = Field(ge=0.0, le=1.0)
    scenario_bear_prob: float = Field(ge=0.0, le=1.0)
    sentiment_path: list[float] = Field(default_factory=list)
    key_triggers: list[str] = Field(default_factory=list)
    agent_consensus: str = "divided"  # divided | bullish | bearish
    entities: list[str] = Field(default_factory=list)
    engine: str = "mirofish-lite-rules"
    rounds: int = 0
