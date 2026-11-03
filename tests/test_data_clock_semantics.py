"""Data layer clock semantics tests (C-L1-06 / HG-L1-4 / Q-08)."""

from __future__ import annotations

import inspect

from sigforge.application import bbo_truth
from sigforge.contracts.data_clock_semantics import (
    ARRIVAL_BBO_ATTRIBUTION_CLOCK,
    ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION,
    ARRIVAL_BBO_DATASET_WINDOW_CLOCK,
    ClockSemantics,
    LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS,
    LEGACY_ARRIVAL_BBO_OBSERVATION_COUNT,
    historical_semantic_exception,
    is_legacy_declaration,
)


def test_arrival_bbo_attribution_clock_is_receive_time() -> None:
    assert ARRIVAL_BBO_ATTRIBUTION_CLOCK is ClockSemantics.RECEIVE_TIME
    assert ARRIVAL_BBO_DATASET_WINDOW_CLOCK is ClockSemantics.VENUE_EVENT_TIME


def test_declarations_are_distinct_and_self_describing() -> None:
    assert (
        ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION
        != LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS
    )
    assert ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION.startswith("receive_time_for_")
    assert is_legacy_declaration(LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS)
    assert not is_legacy_declaration(ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION)


def test_bbo_truth_writes_the_corrected_declaration_for_new_observations() -> None:
    """The persisted label now matches the binding that production actually uses."""
    assert bbo_truth.CLOCK_SEMANTICS == ARRIVAL_BBO_CLOCK_SEMANTICS_DECLARATION


def test_historical_observations_cannot_be_rewritten_by_this_store() -> None:
    """Immutability is structural: the arrival-BBO store has no UPDATE/DELETE."""
    source = inspect.getsource(bbo_truth)
    assert "UPDATE " not in source
    assert "DELETE " not in source
    assert "arrival_bbo_observations" in source


def test_historical_semantic_exception_is_recorded_not_resolved() -> None:
    record = historical_semantic_exception()
    assert record["id"] == "L1-HSE-ARRIVAL-BBO-CLOCK-1"
    assert record["observation_count"] == LEGACY_ARRIVAL_BBO_OBSERVATION_COUNT == 28_417
    assert record["observed_declaration"] == LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS
    assert record["actual_attribution_clock"] == "receive_time"
    assert record["mutation_authorized"] is False
    assert set(record["requires_new_human_gate"]) == {
        "reclassification",
        "regeneration",
        "migration",
    }
