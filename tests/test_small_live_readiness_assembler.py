"""HD-04d application-layer readiness assembler contract tests."""

from __future__ import annotations

import pytest

from sigforge.application.readiness.assembler import (
    SmallLiveReadinessAssemblerError,
    SmallLiveReadinessFacts,
    build_small_live_readiness_state,
    build_small_live_readiness_verdict,
)
from sigforge.application.readiness.small_live_readiness import (
    SmallLiveReadinessState,
)


def test_all_fields_missing_fails_closed() -> None:
    facts = SmallLiveReadinessFacts()
    verdict = build_small_live_readiness_verdict(facts)
    assert verdict.eligible is False
    assert len(verdict.blockers) == len(SmallLiveReadinessState.__dataclass_fields__)


def test_none_is_false_and_remains_a_blocker() -> None:
    fields = SmallLiveReadinessState.__dataclass_fields__
    facts = SmallLiveReadinessFacts(
        **{
            name: (None if name == "kill_switch_verified" else True)
            for name in fields
        },
    )
    verdict = build_small_live_readiness_verdict(facts)
    assert verdict.eligible is False
    assert verdict.blockers == ("kill_switch_verified",)


def test_all_verified_facts_assemble_eligible_state() -> None:
    fields = SmallLiveReadinessState.__dataclass_fields__
    facts = SmallLiveReadinessFacts(
        **{name: True for name in fields},
    )
    state = build_small_live_readiness_state(facts)
    assert all(getattr(state, name) is True for name in fields)
    assert build_small_live_readiness_verdict(facts).eligible is True


def test_assembler_does_not_default_any_fact_to_true() -> None:
    facts = SmallLiveReadinessFacts()
    state = build_small_live_readiness_state(facts)
    assert all(
        getattr(state, name) is False
        for name in SmallLiveReadinessState.__dataclass_fields__
    )


def test_invalid_fact_is_rejected_not_coerced() -> None:
    with pytest.raises(
        SmallLiveReadinessAssemblerError,
        match="SMALL_LIVE_READINESS_INVALID_FACT:kill_switch_verified",
    ):
        SmallLiveReadinessFacts(kill_switch_verified="yes")
