# src/sigforge/layer7_evolution/alpha/loop.py
"""M3 Research Loop Wiring (A2 v0.1 · blueprint M3 layering principle).

Queryable chain, stopping at the eligible pool:

    Passed Hypothesis -> Research Strategy Candidate -> Bandit eligible pool

Layering constraints (hard):
- Hypothesis != Strategy != Bandit Arm.
- A passed hypothesis NEVER becomes a bandit arm directly; arms stay the fixed
  strategy schools (bandit.ARM_IDS).
- Reward stays counterfactual; real-outcome wiring (OutcomeRewardHook) is a
  B-phase concern and is not touched here.
"""
from __future__ import annotations

import json

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Literal

from sigforge.layer7_evolution.alpha.memory import HypothesisMemory, build_memory_view
from sigforge.layer7_evolution.bandit.arms import ARM_IDS

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.hypothesis_registry import HypothesisRegistry
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
    from sigforge.layer7_evolution.alpha.pruning import PruningConfig
    from sigforge.layer7_evolution.ledger import EvaluationLedger


@dataclass(frozen=True)
class ResearchStrategyCandidate:
    """Evidence-driven research strategy candidate (NOT a bandit arm).

    One candidate per passed hypothesis, carrying provenance: hypothesis 5
    elements + the most recent validated IC evidence + gate verdict/reason.
    """

    candidate_id: str
    hypothesis_id: str
    source: str
    effective_regime: str
    expected_direction: str
    ic_mean: float | None
    normalized_ic_mean: float | None
    ic_ir: float | None
    sample_n: int
    validation_timestamp: str
    verdict_status: str
    judgment: str
    reason_primary: str
    attributed_arm: str | None = None  # B5: arm-school attribution (None = no feedback)

    def to_dict(self) -> dict:
        return {
            "candidate_id": self.candidate_id,
            "hypothesis_id": self.hypothesis_id,
            "source": self.source,
            "effective_regime": self.effective_regime,
            "expected_direction": self.expected_direction,
            "ic_mean": self.ic_mean,
            "normalized_ic_mean": self.normalized_ic_mean,
            "ic_ir": self.ic_ir,
            "sample_n": self.sample_n,
            "validation_timestamp": self.validation_timestamp,
            "verdict_status": self.verdict_status,
            "judgment": self.judgment,
            "reason_primary": self.reason_primary,
            "attributed_arm": self.attributed_arm,
        }


@dataclass(frozen=True)
class BanditEligiblePool:
    """Queryable eligible pool: candidates the bandit COULD consider later.

    Explicitly NOT arms (layering guard asserted at construction).
    """

    candidates: tuple[ResearchStrategyCandidate, ...]
    generated_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @property
    def candidate_ids(self) -> list[str]:
        return [c.candidate_id for c in self.candidates]

    @property
    def count(self) -> int:
        return len(self.candidates)

    def by_hypothesis(self, hypothesis_id: str) -> ResearchStrategyCandidate | None:
        for candidate in self.candidates:
            if candidate.hypothesis_id == hypothesis_id:
                return candidate
        return None

    def to_dict(self) -> dict:
        return {
            "generated_at": self.generated_at,
            "count": self.count,
            "is_arms": False,
            "candidates": [c.to_dict() for c in self.candidates],
        }


def _school_from_creation(memory: HypothesisMemory) -> str | None:
    """B5 G-1: derive arm-school attribution from draft approval evidence.

    Reads the `school` field of the creation event's evidence JSON (written by
    approve_draft via _approval_evidence). No school / malformed evidence /
    builtin or legacy hypotheses -> None (no attribution, no guessing). Only a
    derived projection: no new truth source or persistent storage.
    """
    for event in memory.lifecycle:
        if event.from_status == "":
            try:
                evidence = json.loads(event.reason.evidence or "{}")
            except (ValueError, TypeError):
                return None
            school = evidence.get("school")
            return school if isinstance(school, str) and school else None
    return None


def build_strategy_candidates(
    memories: list[HypothesisMemory],
) -> list[ResearchStrategyCandidate]:
    """Evidence-driven candidates from the memory view.

    Only hypotheses that are BOTH passed AND carry a most-recent validation
    with judgment == "validated" become candidates (no evidence, no pool).
    """
    candidates: list[ResearchStrategyCandidate] = []
    for memory in memories:
        if memory.current_status != "passed":
            continue
        last_validation = memory.validation[-1] if memory.validation else None
        if last_validation is None or last_validation.judgment != "validated":
            continue
        hypothesis = memory.hypothesis
        terminal = memory.lifecycle[-1] if memory.lifecycle else None
        candidates.append(
            ResearchStrategyCandidate(
                candidate_id=f"CAND-{hypothesis.hypothesis_id}",
                hypothesis_id=hypothesis.hypothesis_id,
                source=hypothesis.source,
                effective_regime=hypothesis.effective_regime,
                expected_direction=hypothesis.expected_direction,
                ic_mean=last_validation.ic_mean,
                normalized_ic_mean=last_validation.normalized_ic_mean,
                ic_ir=last_validation.ic_ir,
                sample_n=last_validation.sample_n,
                validation_timestamp=last_validation.timestamp,
                verdict_status=last_validation.verdict_status,
                judgment=last_validation.judgment,
                reason_primary=terminal.reason.primary if terminal else "GATE_PASSED",
                attributed_arm=_school_from_creation(memory),
            )
        )
    return candidates


def feedback_eligible(
    candidates: list[ResearchStrategyCandidate],
) -> list[ResearchStrategyCandidate]:
    """B5 G-2: candidates allowed to produce Outcome feedback.

    Only candidates with a valid attributed_arm (a member of bandit ARM_IDS)
    qualify; None or unknown attribution never produces feedback.
    bandit_eligible_pool semantics are untouched (zero-change boundary).
    """
    return [c for c in candidates if c.attributed_arm in ARM_IDS]


def _assert_not_arms(candidate_ids: list[str]) -> None:
    overlap = sorted(set(candidate_ids) & set(ARM_IDS))
    if overlap:
        raise AssertionError(
            f"eligible-pool ids must never collide with bandit ARM_IDS: {overlap}"
        )


def bandit_eligible_pool(
    candidates: list[ResearchStrategyCandidate],
) -> BanditEligiblePool:
    """Eligible pool = candidates whose latest validation verdict is passed.

    Eligibility rule is single-sourced from ValidationEvidence.verdict_status
    (the Gate already enforces sample thresholds for a validated verdict, so no
    threshold is re-checked here). Layering guard: pool ids never collide with
    bandit ARM_IDS.
    """
    eligible = tuple(
        candidate
        for candidate in candidates
        if candidate.verdict_status == "passed" and candidate.judgment == "validated"
    )
    pool = BanditEligiblePool(candidates=eligible)
    _assert_not_arms(pool.candidate_ids)
    return pool


def run_research_loop(
    registry: "HypothesisRegistry",
    *,
    lifecycle_ledger: "LifecycleLedger | None" = None,
    evaluation_ledger: "EvaluationLedger | None" = None,
    pruning_config: "PruningConfig | None" = None,
    decay_provider=None,
) -> tuple[list[HypothesisMemory], list[ResearchStrategyCandidate], BanditEligiblePool]:
    """End-to-end wiring: memory view -> candidates -> eligible pool.

    A2 stops here; arm injection / execution policy / reward wiring are out of
    scope (see blueprint M3).
    """
    memories = build_memory_view(
        registry,
        lifecycle_ledger=lifecycle_ledger,
        evaluation_ledger=evaluation_ledger,
        pruning_config=pruning_config,
        decay_provider=decay_provider,
    )
    candidates = build_strategy_candidates(memories)
    pool = bandit_eligible_pool(candidates)
    return memories, candidates, pool