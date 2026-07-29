from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class PredictionDirection(str, Enum):
    LONG = "LONG"
    SHORT = "SHORT"
    NEUTRAL = "NEUTRAL"


class ModelOutput(BaseModel):
    model_name: str
    value: float | None = None
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    details: dict[str, Any] = Field(default_factory=dict)


class Prediction(BaseModel):
    """认知面预测合同，不表达订单动作。状态机 M1 不做。"""

    prediction_id: str
    symbol: str
    horizon: str
    asof: datetime
    direction: PredictionDirection
    probability: float | None = Field(default=None, ge=0.0, le=1.0)
    confidence: float = Field(ge=0.0, le=1.0)
    expected_return: float
    expected_drawdown: float | None = None
    regime_probability: dict[str, float] = Field(default_factory=dict)
    model_outputs: list[ModelOutput] = Field(default_factory=list)
    model_health: dict[str, str] = Field(default_factory=dict)
    snapshot_ref: str | None = None
    feature_ref: str | None = None
    extensions: dict[str, Any] = Field(default_factory=dict)
