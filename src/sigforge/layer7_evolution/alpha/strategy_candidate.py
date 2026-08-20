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


def candidate_from_research(
    result: ResearchResult,
    *,
    strategy_id: str,
    min_samples: int = 50,
) -> StrategyCandidate | None:
    """Promote a leak-free research result into a candidate (evidence-gated)."""
    if not result.has_sufficient_evidence(min_samples=min_samples):
        return None
    return StrategyCandidate(
        candidate_id=f"cand-{uuid4().hex[:12]}",
        strategy_id=strategy_id,
        model_version=result.model_version,
        feature_version=result.feature_version,
        dataset_version=result.dataset_version,
        cost_model_version=result.cost_model_version,
        symbol=result.symbol,
        horizon=result.horizon,
        direction=result.direction,
        regime_scope=result.regime,
        expected_gross_edge_bps=result.gross_edge_bps,
        expected_cost_bps=result.cost_bps,
        expected_net_edge_bps=result.net_edge_bps,
        net_ci_low_bps=result.ci_low_bps,
        net_ci_high_bps=result.ci_high_bps,
        sample_count=result.sample_count,
        confidence=None,
        evidence_id=result.evidence_id,
        created_at=result.timestamp,
        status=CandidateStatus.EVALUATING,
    )


def certify_candidate(
    candidate: StrategyCandidate,
    *,
    min_net_ci_low_bps: Decimal = Decimal(str(PRODUCTION_MIN_EDGE_BPS)),
    min_samples: int = 50,
) -> tuple[bool, list[str]]:
    """Certification contract: net CI lower >= 22 bps + sufficient samples."""
    reasons: list[str] = []
    if candidate.net_ci_low_bps is None:
        reasons.append("CI_UNAVAILABLE")
    elif candidate.net_ci_low_bps < min_net_ci_low_bps:
        reasons.append(f"CI_BELOW_THRESHOLD:{candidate.net_ci_low_bps}")
    if candidate.sample_count < min_samples:
        reasons.append(f"INSUFFICIENT_SAMPLE:{candidate.sample_count}")
    if candidate.expected_net_edge_bps is None or candidate.expected_net_edge_bps <= 0:
        reasons.append("NEGATIVE_NET_EDGE")
    return (not reasons, reasons)
