from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


class HorizonSlice(BaseModel):
    horizon: int = Field(ge=1)
    trend: Literal["up", "down", "flat"]
    direction_prob: float | None = Field(default=None, ge=0.0, le=1.0)
    forecast_return: float = 0.0
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)


class RawForecast(BaseModel):
    forecast_price: Decimal
    forecast_return: float
    confidence: float = Field(ge=0.0, le=1.0)
    volatility: float = Field(ge=0.0)
    risk_score: float = Field(ge=0.0, le=1.0)
    trend: Literal["up", "down", "flat"]
    horizon: int = Field(ge=1)
    model_id: str
    details: dict = Field(default_factory=dict)
    forecast_path: list[float] = Field(default_factory=list)
    direction_prob: float | None = Field(default=None, ge=0.0, le=1.0)
    quantiles: dict[str, float] = Field(default_factory=dict)


class Forecast(BaseModel):
    symbol: str
    forecast_price: Decimal
    forecast_return: float
    confidence: float = Field(ge=0.0, le=1.0)
    volatility: float = Field(ge=0.0)
    risk_score: float = Field(ge=0.0, le=1.0)
    trend: Literal["up", "down", "flat"]
    horizon: int = Field(ge=1)
    model_ensemble: dict = Field(default_factory=dict)
    forecast_path: list[float] = Field(default_factory=list)
    direction_prob: float | None = Field(default=None, ge=0.0, le=1.0)
    # Why direction_prob is (not) set (OI-11 step 2); None = no gating configured.
    direction_prob_status: str | None = None
    quantiles: dict[str, float] = Field(default_factory=dict)
    model_health: dict[str, str] = Field(default_factory=dict)
    term_structure: list[HorizonSlice] = Field(default_factory=list)
    term_consistency: float | None = Field(default=None, ge=0.0, le=1.0)
