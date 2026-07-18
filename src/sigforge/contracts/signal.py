from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from sigforge.contracts.prediction import PredictionDirection


class SignalBundle(BaseModel):
    """交易信号合同。M1 仅类型未接线；状态机 M1 不做。"""

    signal_id: str
    symbol: str
    direction: PredictionDirection
    alpha_ref: str | None = None
    prediction_ref: str | None = None
    confidence: float = Field(ge=0.0, le=1.0)
    extensions: dict[str, Any] = Field(default_factory=dict)
