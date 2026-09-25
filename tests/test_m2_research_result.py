from __future__ import annotations

import pytest

from sigforge.application.research_result_adapter import (
    ResearchResultAdapterError,
    research_result_from_validation_run,
)
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.hypothesis_identity import HypothesisIdentity
from sigforge.contracts.research_run import ResearchRun, SequenceRef
from sigforge.layer7_evolution.alpha.validation_runner import ValidationRun


def _run() -> ResearchRun:
    dataset = DatasetIdentity(
        dataset_ref="dataset-1",
        files=(
            DatasetFileEntry(path="data/a.csv", sha256="a" * 64, bytes=1),
        ),
        lock_sha256="b" * 64,
    )
    hypothesis = HypothesisIdentity(
        research_unit_ref="RU-1",
        lock_sha256="b" * 64,
        research_hypothesis_ref="hyp-1",
        production_hypothesis_id="prod-hyp-1",
    )
    return ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref="RU-1",
        lock_sha256="b" * 64,
        dataset_identity=dataset,
        hypothesis_identity=hypothesis,
        economic_unit_version="economic-v1",
        sequence_ref=SequenceRef(sequence_id="c" * 64, sequence_fingerprint="c" * 64),
    )


def _validation(gate_status: str) -> ValidationRun:
    return ValidationRun(
        hypothesis_id="hyp-1",
        measured=0 if gate_status == "skipped" else 1,
        gate_status=gate_status,  # type: ignore[arg-type]
        judgment=None,
        ic_mean=None,
        normalized_ic_mean=None,
        sample_n=0,
        status_after=None,
        reason_primary=None,
        window_returns_source="",
        skipped_reason=(
            "no_ic_points" if gate_status in {"skipped", "backlog"} else ""
        ),
    )


@pytest.mark.parametrize(
    ("gate", "status"),
    [
        ("passed", "MEASURED"),
        ("killed", "KILLED"),
        ("backlog", "BACKLOG"),
        ("skipped", "SKIPPED"),
    ],
)
def test_validation_run_status_maps_without_remeasurement(
    gate: str, status: str
) -> None:
    result = research_result_from_validation_run(
        _validation(gate),
        research_run=_run(),
        validation_contract_ref="claim-policy-v1",
        validation_trace_ids=("trace-1",),
        producer_identity="test",
    )
    assert result.measurement_status == status
    assert result.ic_mean is None
    assert result.sample_count == 0


def test_metadata_only_change_keeps_research_result_id() -> None:
    result = research_result_from_validation_run(
        _validation("passed"),
        research_run=_run(),
        validation_contract_ref="claim-policy-v1",
        validation_trace_ids=("trace-1",),
        producer_identity="test",
    )
    changed = result.model_copy(
        update={"producer_identity": "other", "produced_at_utc": "2026-09-23T00:00:00Z"}
    )
    assert changed.research_result_id == result.research_result_id


def test_measurement_payload_change_changes_research_result_id() -> None:
    result = research_result_from_validation_run(
        _validation("passed"),
        research_run=_run(),
        validation_contract_ref="claim-policy-v1",
        validation_trace_ids=("trace-1",),
        producer_identity="test",
    )
    changed = result.model_copy(update={"ic_mean": 0.01})
    assert changed.research_result_id != result.research_result_id


def test_injected_measurement_requires_trace_and_source_fingerprint() -> None:
    with pytest.raises(
        ResearchResultAdapterError, match="INJECTED_SOURCE_FINGERPRINT_MISSING"
    ):
        research_result_from_validation_run(
            _validation("passed"),
            research_run=_run(),
            validation_contract_ref="claim-policy-v1",
            validation_trace_ids=(),
            injected_measurement=True,
            producer_identity="test",
        )


def test_missing_window_returns_is_preserved_as_missing() -> None:
    result = research_result_from_validation_run(
        _validation("skipped"),
        research_run=_run(),
        validation_contract_ref="claim-policy-v1",
        validation_trace_ids=("trace-1",),
        producer_identity="test",
    )
    assert result.window_returns_source == ""
    assert result.skip_or_failure_reason == "no_ic_points"


def test_hypothesis_binding_mismatch_is_blocked() -> None:
    validation = _validation("passed")
    validation = ValidationRun(**{**validation.to_dict(), "hypothesis_id": "other"})
    with pytest.raises(ResearchResultAdapterError, match="HYPOTHESIS_BINDING_MISMATCH"):
        research_result_from_validation_run(
            validation,
            research_run=_run(),
            validation_contract_ref="claim-policy-v1",
            validation_trace_ids=("trace-1",),
            producer_identity="test",
        )
