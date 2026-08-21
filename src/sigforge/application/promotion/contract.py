"""Promotion contract: R4/R5/R6/R7 stage machine (fail-closed, no jumps).

NOT_REACHED can never become PASSED; BLOCKED can never become PASSED; PASSED
requires the full exit-evidence list of the stage. Synthetic candidates only
exercise the chain, never certification.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum


class PromotionStage(StrEnum):
    R4_CANDIDATE_VALIDATION = "R4"
    R5_PAPER_SHADOW = "R5"
    R6_DEMO_TESTNET_SOAK = "R6"
    R7_SMALL_LIVE_READINESS = "R7"


class StageState(StrEnum):
    NOT_REACHED = "not_reached"
    BLOCKED = "blocked"
    RUNNING = "running"
    PASSED = "passed"
    FAILED = "failed"
    ELIGIBLE = "eligible"
    NOT_ELIGIBLE = "not_eligible"


@dataclass(frozen=True)
class PromotionContract:
    stage: PromotionStage
    input_names: tuple[str, ...]
    exit_evidence: tuple[str, ...]
    failure_state: StageState = StageState.FAILED
    rollback_state: StageState = StageState.NOT_REACHED


R4 = PromotionContract(
    stage=PromotionStage.R4_CANDIDATE_VALIDATION,
    input_names=("candidate",),
    exit_evidence=(
        "certification_evidence",
        "ci_lower_ge_22bps",
        "sample_count_ok",
        "positive_net_economics",
        "multiplicity_accounted",
        "no_leakage",
        "venue_verified_cost",
        "dataset_fingerprint",
        "reproducibility",
    ),
)
R5 = PromotionContract(
    stage=PromotionStage.R5_PAPER_SHADOW,
    input_names=("certified_candidate",),
    exit_evidence=("paper_shadow_pass_evidence",),
)
R6 = PromotionContract(
    stage=PromotionStage.R6_DEMO_TESTNET_SOAK,
    input_names=("paper_shadow_pass",),
    exit_evidence=(
        "demo_testnet_soak_pass_evidence",
        "soak_duration_ok",
        "restart_recovery_ok",
        "watchdog_ok",
        "reconciliation_ok",
        "execution_truth_ok",
        "tca_ok",
        "position_lifecycle_ok",
        "safety_gates_ok",
    ),
)
R7 = PromotionContract(
    stage=PromotionStage.R7_SMALL_LIVE_READINESS,
    input_names=("demo_testnet_pass",),
    exit_evidence=("small_live_readiness_evidence",),
)

STAGES: dict[PromotionStage, PromotionContract] = {
    R4.stage: R4,
    R5.stage: R5,
    R6.stage: R6,
    R7.stage: R7,
}


@dataclass(frozen=True)
class StageVerdict:
    stage: PromotionStage
    state: StageState
    blockers: tuple[str, ...] = field(default_factory=tuple)


def evaluate_stage(
    stage: PromotionStage,
    *,
    previous_state: StageState,
    inputs: dict[str, object],
    evidence: dict[str, bool],
    failed: bool = False,
) -> StageVerdict:
    contract = STAGES[stage]
    blockers: list[str] = []
    if previous_state not in (StageState.PASSED, StageState.ELIGIBLE):
        blockers.append("previous_stage_not_passed")
    for name in contract.input_names:
        if not bool(inputs.get(name)):
            blockers.append(f"missing_input:{name}")
    if not blockers:
        missing_evidence = [e for e in contract.exit_evidence if not bool(evidence.get(e))]
        if failed:
            return StageVerdict(stage, contract.failure_state, blockers)
        if not missing_evidence:
            state = StageState.ELIGIBLE if stage == PromotionStage.R7_SMALL_LIVE_READINESS else StageState.PASSED
            return StageVerdict(stage, state)
        return StageVerdict(stage, StageState.RUNNING, tuple(missing_evidence))
    return StageVerdict(stage, StageState.BLOCKED, tuple(blockers))
