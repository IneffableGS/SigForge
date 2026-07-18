from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class AlphaAssessment(BaseModel):
    """Alpha 评估合同。M1 仅类型未接线；状态机 M1 不做。"""

    assessment_id: str
    prediction_ref: str
    score: float
    passed: bool | None = None
    reason_codes: list[str] = Field(default_factory=list)
    details: dict[str, Any] = Field(default_factory=dict)
