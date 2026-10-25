from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class FactorRow(BaseModel):
    symbol: str
    factors: dict[str, float] = Field(default_factory=dict)
    composite_score: float | None = None


class FactorRankResult(BaseModel):
    profile: str
    ts: str
    timeframe: str
    rows: list[FactorRow] = Field(default_factory=list)


class FactorICResult(BaseModel):
    factor_id: str
    horizon: str
    window_days: int
    ic_mean: float | None = None
    ic_ir: float | None = None
    hit_rate: float | None = None
    sample_n: int = 0
    # Spearman (rank) IC: robust to outliers and monotonic non-linear relations.
    rank_ic_mean: float | None = None
    rank_ic_ir: float | None = None
    # ``window_days`` is a count of panel timestamps when window_unit == "points"
    # (schema 1, historical meaning kept for evidence comparability) and calendar
    # days when window_unit == "days" (schema 2, HG-AUDIT-1025-06).
    window_unit: Literal["points", "days"] = "points"
    window_points: int | None = None  # panel timestamps the window selected
    ic_schema_version: int = 1
    # The span the IC samples actually cover.
    window_start_ts: str | None = None
    window_end_ts: str | None = None
    window_span_days: float | None = None


class ScanResult(BaseModel):
    profile: str
    ts: str
    timeframe: str
    symbols_scanned: int = 0
    ranked: list[FactorRow] = Field(default_factory=list)
    deep_analyzed: list[str] = Field(default_factory=list)


class FactorICSeriesPoint(BaseModel):
    ts: str
    ic: float


class QuintileSummary(BaseModel):
    q1_mean: float | None = None
    q2_mean: float | None = None
    q3_mean: float | None = None
    q4_mean: float | None = None
    q5_mean: float | None = None
    long_short_spread: float | None = None
    ts_count: int = 0


class FactorDecayResult(BaseModel):
    factor_id: str
    horizon: str
    recent_days: int = 15
    prior_days: int = 15
    recent_ic_mean: float | None = None
    prior_ic_mean: float | None = None
    decay_delta: float | None = None
    recent_n: int = 0
    prior_n: int = 0
    message: str = ""


class HorizonDecay(BaseModel):
    """Non-authoritative display evidence; half_life_hours == -1.0 means persistent."""

    half_life_hours: float | None = None
    points: int = 0
    ic_by_horizon: dict[str, float] = Field(default_factory=dict)
    reason: str | None = None


class FactorReport(BaseModel):
    factor_id: str
    horizon: str
    window_days: int
    ic: FactorICResult
    quintiles: QuintileSummary
    decay: FactorDecayResult
    ic_series: list[FactorICSeriesPoint] = Field(default_factory=list)
    horizon_decay: HorizonDecay | None = None
    value_percentiles: dict[str, float] | None = None
    # Mean Spearman correlation of the factor between consecutive panel ts:
    # near 1 = slow-moving (low turnover), near 0 or negative = high turnover.
    rank_autocorrelation: float | None = None
    message: str = ""


class CorrelationPair(BaseModel):
    factor_a: str
    factor_b: str
    correlation: float


class CorrelationResult(BaseModel):
    factor_ids: list[str]
    window_days: int
    matrix: dict[str, dict[str, float | None]]
    redundant_pairs: list[CorrelationPair] = Field(default_factory=list)
    sample_ts: int = 0


class FactorLeaderboardRow(BaseModel):
    factor_id: str
    ic_mean: float | None = None
    ic_ir: float | None = None
    hit_rate: float | None = None
    sample_n: int = 0
    long_short_spread: float | None = None
    decay_delta: float | None = None
    decay_flag: str = "unknown"
    redundant_with: list[str] = Field(default_factory=list)


class FactorLeaderboard(BaseModel):
    computed_at: str
    profile: str
    horizon: str
    window_days: int
    sort: str = "ic_ir"
    rows: list[FactorLeaderboardRow] = Field(default_factory=list)


class PortfolioBacktestPeriod(BaseModel):
    ts: str
    holdings: list[str] = Field(default_factory=list)
    gross_return: float = 0.0
    net_return: float = 0.0
    turnover: float = 0.0
    equity: float = 1.0


class PortfolioBacktestResult(BaseModel):
    profile: str
    horizon: str
    window_days: int
    top_k: int
    turnover_cost_bps: float = 5.0
    periods: int = 0
    total_return: float | None = None
    mean_period_return: float | None = None
    sharpe: float | None = None
    # Annualization factor behind ``sharpe`` (365-day crypto calendar / rebalance spacing).
    periods_per_year: float | None = None
    max_drawdown: float | None = None
    mean_turnover: float | None = None
    equity_curve: list[dict[str, float | str]] = Field(default_factory=list)
    period_details: list[PortfolioBacktestPeriod] = Field(default_factory=list)
    message: str = ""


class QuintileSeriesPoint(BaseModel):
    ts: str
    q1_mean: float | None = None
    q2_mean: float | None = None
    q3_mean: float | None = None
    q4_mean: float | None = None
    q5_mean: float | None = None
    long_short_spread: float | None = None


class ICHeatmapResult(BaseModel):
    profile: str
    horizon: str
    window_days: int
    timestamps: list[str] = Field(default_factory=list)
    factor_ids: list[str] = Field(default_factory=list)
    values: list[list[float | None]] = Field(default_factory=list)
