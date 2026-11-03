"""Replay seam classification + governed gate tests (Q-06)."""

from __future__ import annotations

import pytest

from sigforge.application.research_eligibility import produce_admission
from sigforge.application.dataset_state import build_day_state_record
from sigforge.application.replay_classification import (
    CLASS_LEGACY_NON_ADMISSIBLE,
    LEGACY_NON_ADMISSIBLE_PATHS,
    ReplayClassificationError,
    assert_governed_replay,
    classify_replay_path,
    is_governed_replay_path,
)
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.research_data_requirement import ResearchRequirement

SHA = "a" * 64
TS = "2026-09-27T00:00:00.000000Z"


def _admission(admitted: bool = True):
    state = build_day_state_record(
        dataset_ref="dataset-1",
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="test-producer",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA,
        provider_id="gate.io" if not admitted else "binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        state_record=state,
    )
    requirement = ResearchRequirement(
        requirement_id="req-1",
        research_unit_ref="RU-1",
        required_provider="binance-ws",
    )
    return produce_admission(
        truth=truth,
        requirement=requirement,
        produced_at_utc=TS,
        producer_identity="test-producer",
    )


def test_legacy_replay_seams_are_explicitly_non_admissible() -> None:
    for path in (
        "replay_backtest",
        "full_replay_backtest",
        "execution_backtest",
        "backtest_spine",
        "research_paths_live_fallback",
    ):
        assert classify_replay_path(path) == CLASS_LEGACY_NON_ADMISSIBLE
        assert is_governed_replay_path(path) is False
        assert path in LEGACY_NON_ADMISSIBLE_PATHS


def test_legacy_seam_can_never_pass_the_governed_gate() -> None:
    with pytest.raises(ReplayClassificationError, match="LEGACY_REPLAY_NOT_ADMISSIBLE"):
        assert_governed_replay(path="replay_backtest", admission=_admission())


def test_governed_seam_requires_an_admitted_admission() -> None:
    path = "l1_research_data_admission"
    assert is_governed_replay_path(path) is True

    with pytest.raises(ReplayClassificationError, match="ADMISSION_REQUIRED"):
        assert_governed_replay(path=path, admission=None)

    with pytest.raises(
        ReplayClassificationError, match="RESEARCH_DATA_ADMISSION_NOT_ADMITTED"
    ):
        assert_governed_replay(path=path, admission=_admission(admitted=False))

    assert_governed_replay(path=path, admission=_admission()) is None


def test_unknown_replay_path_is_an_error_not_a_default() -> None:
    with pytest.raises(ValueError, match="unknown replay path"):
        classify_replay_path("some_new_replay")
