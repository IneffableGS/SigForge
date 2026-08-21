"""Promotion contract: no jumps, no evidence-less passes."""

from __future__ import annotations

from sigforge.application.promotion.contract import (
    PromotionStage,
    StageState,
    evaluate_stage,
)


def _all_evidence(stage: PromotionStage) -> dict[str, bool]:
    from sigforge.application.promotion.contract import STAGES

    return {name: True for name in STAGES[stage].exit_evidence}


def test_not_reached_cannot_pass() -> None:
    verdict = evaluate_stage(
        PromotionStage.R5_PAPER_SHADOW,
        previous_state=StageState.NOT_REACHED,
        inputs={"certified_candidate": object()},
        evidence=_all_evidence(PromotionStage.R5_PAPER_SHADOW),
    )
    assert verdict.state == StageState.BLOCKED
    assert "previous_stage_not_passed" in verdict.blockers


def test_blocked_cannot_pass() -> None:
    verdict = evaluate_stage(
        PromotionStage.R4_CANDIDATE_VALIDATION,
        previous_state=StageState.ELIGIBLE,
        inputs={},
        evidence=_all_evidence(PromotionStage.R4_CANDIDATE_VALIDATION),
    )
    assert verdict.state == StageState.BLOCKED
    assert "missing_input:candidate" in verdict.blockers


def test_missing_evidence_is_running_not_passed() -> None:
    verdict = evaluate_stage(
        PromotionStage.R4_CANDIDATE_VALIDATION,
        previous_state=StageState.ELIGIBLE,
        inputs={"candidate": object()},
        evidence={},
    )
    assert verdict.state == StageState.RUNNING
    assert "ci_lower_ge_22bps" in verdict.blockers


def test_complete_r4_passes_and_r7_is_eligible() -> None:
    r4 = evaluate_stage(
        PromotionStage.R4_CANDIDATE_VALIDATION,
        previous_state=StageState.ELIGIBLE,
        inputs={"candidate": object()},
        evidence=_all_evidence(PromotionStage.R4_CANDIDATE_VALIDATION),
    )
    assert r4.state == StageState.PASSED
    r7 = evaluate_stage(
        PromotionStage.R7_SMALL_LIVE_READINESS,
        previous_state=StageState.PASSED,
        inputs={"demo_testnet_pass": object()},
        evidence=_all_evidence(PromotionStage.R7_SMALL_LIVE_READINESS),
    )
    assert r7.state == StageState.ELIGIBLE


def test_failure_state_and_rollback() -> None:
    verdict = evaluate_stage(
        PromotionStage.R6_DEMO_TESTNET_SOAK,
        previous_state=StageState.PASSED,
        inputs={"paper_shadow_pass": object()},
        evidence=_all_evidence(PromotionStage.R6_DEMO_TESTNET_SOAK),
        failed=True,
    )
    assert verdict.state == StageState.FAILED
