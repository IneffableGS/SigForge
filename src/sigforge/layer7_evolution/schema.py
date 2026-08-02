from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, Field


class TradeOutcome(BaseModel):
    trace_id: str
    symbol: str
    success: bool
    side: str = "long"
    pnl_usdt: Decimal | None = None
    pnl_pct: float = 0.0
    agent_votes: dict = Field(default_factory=dict)
    regime: str = ""
    regime_probability: dict[str, float] | None = None
    message: str = ""


class AgentAttribution(BaseModel):
    agent_id: str
    aligned_trades: int = 0
    aligned_wins: int = 0
    contribution_score: float = 0.0
    regime: str = ""


class Evaluation(BaseModel):
    trace_id: str
    symbol: str
    hit: bool
    pnl_pct: float
    success: bool
    agent_attributions: list[AgentAttribution] = Field(default_factory=list)
    summary: str = ""
    regime: str = ""
    regime_probability: dict[str, float] | None = None


class ConfigPatch(BaseModel):
    target_file: str = "sigforge_regime_weights.yaml"
    regime: str = "ranging"
    adjustments: dict[str, float] = Field(default_factory=dict)
    dry_run: bool = True
    message: str = ""
    downgrades: list[str] = Field(default_factory=list)


class Reflection(BaseModel):
    trace_id: str
    symbol: str
    text: str
    lessons: list[str] = Field(default_factory=list)