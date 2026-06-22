from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from sigforge.layer1_data.quality import DataQualityReport


class CoreConclusion(BaseModel):
    bias: Literal["bullish", "bearish", "neutral"]
    trend: Literal["up", "down", "flat", "uncertain"]
    confidence: float = Field(ge=0.0, le=1.0)
    one_liner: str
    horizon: str = "short"


class DataPerspective(BaseModel):
    price: float
    change_pct: float | None = None
    vs_ma20: str | None = None
    vs_ma60: str | None = None
    forecast_trend: str | None = None
    forecast_return: float | None = None
    funding_rate: float | None = None
    open_interest: float | None = None
    fear_greed_index: int | None = None
    rsi: float | None = None
    bb_position: str | None = None
    sparkline: str = ""
    data_quality: DataQualityReport


class IntelligenceSection(BaseModel):
    market_summary: str
    bull_case: str
    bear_case: str
    debate_summary: str
    cio_narrative: str = ""
    key_events: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    catalysts: list[str] = Field(default_factory=list)


class WatchPlan(BaseModel):
    support_levels: list[float] = Field(default_factory=list)
    resistance_levels: list[float] = Field(default_factory=list)
    invalidation: str = ""
    triggers: list[str] = Field(default_factory=list)
    checklist: list[str] = Field(default_factory=list)


class AgentSummary(BaseModel):
    agent_id: str
    bias: str
    confidence: float
    thesis: str


class CommitteeSection(BaseModel):
    agent_summaries: list[AgentSummary] = Field(default_factory=list)
    agreement: float = 0.0
    dissent: list[str] = Field(default_factory=list)


class TradeHint(BaseModel):
    suggested_action: str
    would_be_intent: str | None = None
    note: str = "仅参考；执行请用 sig-forge trade"


class AnalysisReport(BaseModel):
    trace_id: str
    symbol: str
    regime: str
    generated_at: datetime
    core_conclusion: CoreConclusion
    data_perspective: DataPerspective
    intelligence: IntelligenceSection
    watch_plan: WatchPlan
    committee: CommitteeSection
    trade_hint: TradeHint
