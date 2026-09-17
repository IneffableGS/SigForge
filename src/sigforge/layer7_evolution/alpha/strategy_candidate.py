from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import Decimal
from enum import StrEnum
from typing import Literal
from uuid import uuid4

from sigforge.layer7_evolution.alpha.production_contract import PRODUCTION_MIN_EDGE_BPS
from sigforge.layer7_evolution.alpha.research_evaluation import ResearchResult


class CandidateStatus(StrEnum):
    RESEARCH = "research"
    EVALUATING = "evaluating"
    QUALIFIED = "qualified"
    CERTIFIED = "certified"
    EXPIRED = "expired"
    REJECTED = "rejected"


@dataclass(frozen=True)
class StrategyCandidate:
    """A validated economic opportunity, never a raw model prediction."""

    candidate_id: str
    strategy_id: str
    model_version: str
    feature_version: str
    dataset_version: str
    cost_model_version: str
    symbol: str
    horizon: int
    direction: Literal["long", "short"]
    regime_scope: str
    expected_gross_edge_bps: Decimal | None
    expected_cost_bps: Decimal | None
    expected_net_edge_bps: Decimal | None
    net_ci_low_bps: Decimal | None
    net_ci_high_bps: Decimal | None
    sample_count: int
    confidence: Decimal | None
    evidence_id: str
    created_at: datetime
    status: CandidateStatus

    def why(self) -> str:
        return (
            f"{self.symbol} {self.direction} h{self.horizon}: "
            f"net_edge={self.expected_net_edge_bps}bps "
            f"CI[{self.net_ci_low_bps},{self.net_ci_high_bps}] "
            f"samples={self.sample_count}"
        )
