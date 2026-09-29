"""EVQ-1 tests: frozen event qualification policy representation."""

from __future__ import annotations

import pytest

from sigforge.application.event_qualification_policy import (
    FROZEN_EVENT_QUALIFICATION_POLICY,
    EventQualificationPolicyError,
    validate_event_policy,
)


def _valid() -> dict:
    return dict(FROZEN_EVENT_QUALIFICATION_POLICY)


def test_valid_snapshot_accepted() -> None:
    assert validate_event_policy(_valid()) == FROZEN_EVENT_QUALIFICATION_POLICY


def test_missing_snapshot_rejected() -> None:
    with pytest.raises(EventQualificationPolicyError, match="EVENT_POLICY_MISSING"):
        validate_event_policy(None)


def test_non_mapping_snapshot_rejected() -> None:
    with pytest.raises(EventQualificationPolicyError, match="EVENT_POLICY_MALFORMED"):
        validate_event_policy(["min_n_per_direction", 50])  # type: ignore[arg-type]


def test_missing_key_rejected() -> None:
    snapshot = _valid()
    del snapshot["aggregation"]
    with pytest.raises(
        EventQualificationPolicyError, match="EVENT_POLICY_FIELD_MISSING"
    ):
        validate_event_policy(snapshot)


def test_unknown_key_rejected() -> None:
    snapshot = _valid()
    snapshot["min_n_total"] = 100
    with pytest.raises(
        EventQualificationPolicyError, match="EVENT_POLICY_UNKNOWN_KEY"
    ):
        validate_event_policy(snapshot)


@pytest.mark.parametrize(
    "key,bad",
    [
        ("min_n_per_direction", 30),
        ("min_net_bps", 22.0),
        ("confidence_level", 0.99),
        ("bootstrap_r_min", 5000),
        ("aggregation", "OR"),
        ("stability", "gated"),
        ("regime", "gated"),
        ("cost_basis", "realized_fills"),
        ("policy_ref", "event-qualification-policy-v9"),
        ("human_decision_ref", "other-decision"),
    ],
)
def test_value_deviation_rejected(key: str, bad: object) -> None:
    snapshot = _valid()
    snapshot[key] = bad
    with pytest.raises(
        EventQualificationPolicyError, match="EVENT_POLICY_MISMATCH"
    ):
        validate_event_policy(snapshot)


def test_type_deviation_rejected() -> None:
    snapshot = _valid()
    snapshot["min_n_per_direction"] = "50"
    with pytest.raises(
        EventQualificationPolicyError, match="EVENT_POLICY_MISMATCH"
    ):
        validate_event_policy(snapshot)
    snapshot = _valid()
    snapshot["aggregation"] = True
    with pytest.raises(
        EventQualificationPolicyError, match="EVENT_POLICY_MISMATCH"
    ):
        validate_event_policy(snapshot)


def test_frozen_values_match_human_decision() -> None:
    assert FROZEN_EVENT_QUALIFICATION_POLICY["min_n_per_direction"] == 50
    assert FROZEN_EVENT_QUALIFICATION_POLICY["min_net_bps"] == 0
    assert FROZEN_EVENT_QUALIFICATION_POLICY["confidence_level"] == 0.95
    assert FROZEN_EVENT_QUALIFICATION_POLICY["bootstrap_r_min"] == 2000
    assert FROZEN_EVENT_QUALIFICATION_POLICY["aggregation"] == "AND"
    assert FROZEN_EVENT_QUALIFICATION_POLICY["stability"] == "diagnostic-only"
    assert FROZEN_EVENT_QUALIFICATION_POLICY["regime"] == "diagnostic-only"
    assert FROZEN_EVENT_QUALIFICATION_POLICY["cost_basis"] == "conservative_tca"
