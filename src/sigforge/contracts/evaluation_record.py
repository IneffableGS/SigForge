"""Target EvaluationRecord — Evolution input metrics (Design §5.3 / DRIFT-3).

Moved from ``layer7_evolution.evaluation_record`` (which re-exports it, as
``layer7_evolution.schema`` re-exports ``AgentAttribution``) so the decision layer drift
controls do not import the evolution layer (OI-13).
"""

from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from pydantic import BaseModel, Field


class AgentAttribution(BaseModel):
    agent_id: str
    aligned_trades: int = 0
    aligned_wins: int = 0
    contribution_score: float = 0.0
    regime: str = ""


class EvaluationMetrics(BaseModel):
    """Four metric families + governance observables (M5 v0 minimum set)."""

    # Evidence Quality
    evidence_quality: float | None = None
    # Outcome Correlation
    hit: bool | None = None
    pnl_pct: float | None = None
    prediction_accuracy: float | None = None
    # Cost Efficiency
    cost_efficiency: float | None = None
    cost_per_decision: float | None = None
    tokens_in: int = 0
    tokens_out: int = 0
    tool_calls: int = 0
    # Risk / Execution quality refs (from Outcome; not Hard Verdict recompute)
    risk_decision_quality: float | None = None
    execution_quality: float | None = None
    # Governance
    promoted_to_l3: bool | None = None
    supervisor_rejected: bool | None = None
    aborted: bool | None = None


class EvaluationRecord(BaseModel):
    evaluation_id: str = Field(default_factory=lambda: f"evr-{uuid4().hex[:12]}")
    correlation_id: str
    symbol: str
    asof: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    outcome_ref: str | None = None
    metrics: EvaluationMetrics = Field(default_factory=EvaluationMetrics)
    agent_attributions: list[AgentAttribution] = Field(default_factory=list)
    summary: str = ""
    schema_version: str = "m5.v0"


def evaluation_meets_production_gate(
    record: EvaluationRecord,
    *,
    min_evidence_quality: float = 0.0,
) -> bool:
    """DRIFT-3 / Evaluation Gate: block Production elevate without minimum quality.

    Activate still requires separate approval. This gate only answers
    whether Propose→Production is allowed to even be considered.
    """
    m = record.metrics
    if m.aborted:
        return False
    has_signal = m.evidence_quality is not None or m.hit is not None
    if not has_signal:
        return False
    if m.evidence_quality is not None and m.evidence_quality < min_evidence_quality:
        return False
    return True
