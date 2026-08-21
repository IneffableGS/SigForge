"""R7: small-live readiness contract is fail-closed and single-gate."""

from __future__ import annotations

from sigforge.application.readiness.small_live_readiness import (
    SmallLiveReadinessState,
    current_readiness_verdict,
    evaluate_small_live_readiness,
)


def test_current_state_is_not_eligible_with_all_blockers_reported() -> None:
    verdict = current_readiness_verdict()
    assert verdict.eligible is False
    assert "certified_candidate" in verdict.blockers
    assert "paper_shadow_pass" in verdict.blockers
    assert "venue_cost_verified" in verdict.blockers


def test_fully_satisfied_state_is_eligible() -> None:
    state = SmallLiveReadinessState(
        **{name: True for name in SmallLiveReadinessState.__dataclass_fields__}
    )
    verdict = evaluate_small_live_readiness(state)
    assert verdict.eligible is True
    assert verdict.blockers == ()


def test_single_missing_capability_blocks() -> None:
    state = SmallLiveReadinessState(
        **{name: True for name in SmallLiveReadinessState.__dataclass_fields__}
    )
    state = SmallLiveReadinessState(
        **{
            name: (False if name == "kill_switch_verified" else True)
            for name in SmallLiveReadinessState.__dataclass_fields__
        }
    )
    verdict = evaluate_small_live_readiness(state)
    assert verdict.eligible is False
    assert verdict.blockers == ("kill_switch_verified",)
