from __future__ import annotations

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


class FactorReport(BaseModel):
    factor_id: str
    horizon: str
    window_days: int
    ic: FactorICResult
    quintiles: QuintileSummary
    decay: FactorDecayResult
    ic_series: list[FactorICSeriesPoint] = Field(default_factory=list)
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
    redundant_with: list[str] = Field(default_factory=list)


class FactorLeaderboard(BaseModel):
    computed_at: str
    profile: str
    horizon: str
    window_days: int
    sort: str = "ic_ir"
    rows: list[FactorLeaderboardRow] = Field(default_factory=list)
