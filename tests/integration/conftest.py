"""Pytest fixtures for M1–M5 integration suite (WP-IT.0)."""

from __future__ import annotations

import pytest

from tests.integration.flags import (
    ACCEPTANCE_NOT_LIVE_READY,
    FLAGS_OFF,
    PAPER_SPINE_ON,
    IntegrationFlagProfile,
)
from tests.integration.spine_fixtures import (
    make_event_store,
    make_intent,
    make_ledger,
    make_pipeline,
    new_correlation_id,
)


@pytest.fixture
def paper_spine_on_profile() -> IntegrationFlagProfile:
    """Profile A — Paper + spine ON (≠ live ready)."""
    return PAPER_SPINE_ON


@pytest.fixture
def flags_off_profile() -> IntegrationFlagProfile:
    """Profile B — all related flags OFF."""
    return FLAGS_OFF


@pytest.fixture
def correlation_id() -> str:
    return new_correlation_id()


@pytest.fixture
def spine_intent(correlation_id: str):
    return make_intent(correlation_id=correlation_id)


@pytest.fixture
def paper_spine_pipeline(tmp_path, paper_spine_on_profile):
    return make_pipeline(tmp_path, profile=paper_spine_on_profile)


@pytest.fixture
def flags_off_pipeline(tmp_path, flags_off_profile):
    return make_pipeline(tmp_path, profile=flags_off_profile)


@pytest.fixture
def decision_ledger(tmp_path):
    return make_ledger(tmp_path)


@pytest.fixture
def event_store(tmp_path):
    return make_event_store(tmp_path)


@pytest.fixture
def acceptance_disclaimer() -> str:
    return ACCEPTANCE_NOT_LIVE_READY
