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
