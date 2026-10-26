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
    mark_price: float | None = None
    index_price: float | None = None
    orderbook_imbalance: float | None = None
    spread_bps: float | None = None
    orderflow_cvd: float | None = None
    onchain_netflow_proxy: float | None = None
    whale_activity: str | None = None
    derivatives_long_short_ratio: float | None = None
    liquidation_24h_usd: float | None = None
    defi_stablecoin_mcap: float | None = None
    defi_eth_tvl: float | None = None
    defi_sol_tvl: float | None = None
    defi_primary_chain: str | None = None
    liquidation_heatmap_bias: str | None = None
    etf_flow_24h_usd: float | None = None
    active_addresses_24h: float | None = None
    hyperliquid_whale_alerts: int | None = None
    usd_strength_proxy: float | None = None
    treasury_10y_yield_pct: float | None = None
    direction_prob: float | None = None
    direction_prob_status: str | None = None
    forecast_quantile_low: float | None = None
    forecast_quantile_high: float | None = None
    forecast_models: dict[str, str] = Field(default_factory=dict)
    market_type: str = "future"
    sparkline: str = ""
    data_quality: DataQualityReport
    data_gate_line: str | None = None
    source_health_line: str | None = None
    regime_state_line: str | None = None


class IntelligenceSection(BaseModel):
    market_summary: str
    bull_case: str
    bear_case: str
    debate_summary: str
    cio_narrative: str = ""
    key_events: list[str] = Field(default_factory=list)
    risks: list[str] = Field(default_factory=list)
    catalysts: list[str] = Field(default_factory=list)
    news_digest: str = ""
    news_headlines: list[str] = Field(default_factory=list)
    news_signal: float | None = None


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
    tool_trace_summary: str = ""


class CommitteeSection(BaseModel):
    agent_summaries: list[AgentSummary] = Field(default_factory=list)
    agreement: float = 0.0
    dissent: list[str] = Field(default_factory=list)


class ScenarioSection(BaseModel):
    enabled: bool = False
    scenario_bull_prob: float | None = None
    scenario_bear_prob: float | None = None
    agent_consensus: str = ""
    key_triggers: list[str] = Field(default_factory=list)
    sentiment_path: list[float] = Field(default_factory=list)
    engine: str = ""
    model_divergence_note: str = ""


class TradeHint(BaseModel):
    suggested_action: str
    would_be_intent: str | None = None
    note: str = "仅参考；执行请用 sf trade"


class ProvenanceSection(BaseModel):
    """Data/model source attribution when primary paths degrade."""

    degraded: bool = False
    l1_sources: dict[str, str] = Field(default_factory=dict)
    l2_models: dict[str, str] = Field(default_factory=dict)
    l3_sources: dict[str, str] = Field(default_factory=dict)
    lines: list[str] = Field(default_factory=list)


class AnalysisReport(BaseModel):
    trace_id: str
    symbol: str
    timeframe: str = "1h"
    regime: str
    generated_at: datetime
    data_market_mode: str = "mainnet"
    execution_profile: str = "analysis"
    core_conclusion: CoreConclusion
    data_perspective: DataPerspective
    intelligence: IntelligenceSection
    watch_plan: WatchPlan
    committee: CommitteeSection
    scenario: ScenarioSection | None = None
    model_divergence: float = 0.0
    vs_baseline: bool | None = None
    trade_hint: TradeHint
    provenance: ProvenanceSection | None = None
