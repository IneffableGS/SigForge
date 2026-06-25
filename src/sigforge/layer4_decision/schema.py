from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ReasoningStep(BaseModel):
    agent_id: str
    step: str
    summary: str
    confidence: float = Field(ge=0.0, le=1.0, default=0.5)


class AnalystReport(BaseModel):
    agent_id: str
    bias: Literal["long", "short", "neutral"]
    confidence: float = Field(ge=0.0, le=1.0)
    thesis: str
    evidence: list[str] = Field(default_factory=list)
    metadata: dict = Field(default_factory=dict)


class DebateRound(BaseModel):
    round_num: int
    bull_thesis: str
    bear_thesis: str
    bull_confidence: float
    bear_confidence: float


class DebateConclusion(BaseModel):
    bias: Literal["long", "short", "neutral"]
    confidence: float
    summary: str
    rounds: list[DebateRound] = Field(default_factory=list)


class RiskAssessment(BaseModel):
    risk_score: float = Field(ge=0.0, le=1.0)
    approved: bool
    notes: list[str] = Field(default_factory=list)


class TradeDecision(BaseModel):
    symbol: str
    action: Literal["open_long", "open_short", "add", "reduce", "close", "reverse", "hold"]
    confidence: float = Field(ge=0.0, le=1.0)
    position_size: float = Field(ge=0.0, le=1.0, description="Fraction of equity")
    stop_loss_pct: float = Field(gt=0.0, le=0.10)
    take_profit_pct: float = Field(gt=0.0, le=0.30)
    leverage: int = Field(default=1, ge=1)
    rationale: str
    reasoning_chain: list[ReasoningStep] = Field(default_factory=list)
