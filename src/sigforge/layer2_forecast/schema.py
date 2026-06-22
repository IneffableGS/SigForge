from __future__ import annotations

from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, Field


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
