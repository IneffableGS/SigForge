from __future__ import annotations

from pathlib import Path

import pytest

from sigforge.application.research_result_adapter import (
    research_result_from_validation_run,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.application.research_result_evidence import (
    ResearchEvidenceHandoffError,
    build_evidence_package_from_research_result,
)
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.hypothesis_identity import HypothesisIdentity
from sigforge.contracts.research_run import ResearchRun, SequenceRef
from sigforge.layer7_evolution.alpha.validation_runner import ValidationRun


def _result(tmp_path: Path):
    dataset = DatasetIdentity(
        dataset_ref="dataset-1",
        files=(DatasetFileEntry(path="data/a.csv", sha256="a" * 64, bytes=1),),
        lock_sha256="b" * 64,
    )
    hypothesis = HypothesisIdentity(
        research_unit_ref="RU-1",
        lock_sha256="b" * 64,
        research_hypothesis_ref="hyp-1",
        production_hypothesis_id="prod-hyp-1",
    )
    run = ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref="RU-1",
        lock_sha256="b" * 64,
        dataset_identity=dataset,
        hypothesis_identity=hypothesis,
        economic_unit_version="economic-v1",
        sequence_ref=SequenceRef(sequence_id="c" * 64, sequence_fingerprint="c" * 64),
    )
    validation = ValidationRun(
        hypothesis_id="hyp-1",
        measured=1,
        gate_status="passed",
        judgment="validated",
        ic_mean=0.1,
        normalized_ic_mean=0.1,
        sample_n=5,
        status_after="validated",
        reason_primary=None,
        window_returns_source="explicit",
    )
    result = research_result_from_validation_run(
        validation,
        research_run=run,
        validation_contract_ref="claim-policy-v1",
        validation_trace_ids=("trace-1",),
        producer_identity="test",
    )
    store = ResearchResultStore.from_root(tmp_path)
    store.save(result)
    return result, store


def test_research_result_cannot_create_candidate_bound_evidence(tmp_path: Path) -> None:
    result, store = _result(tmp_path)
    with pytest.raises(ResearchEvidenceHandoffError, match="CANDIDATE_BOUNDARY_REQUIRED"):
        build_evidence_package_from_research_result(
            result, result_store=store, candidate_id=None
        )


def test_unresolvable_research_result_binding_blocks(tmp_path: Path) -> None:
    result, store = _result(tmp_path)
    with pytest.raises(ResearchEvidenceHandoffError, match="RESULT_BINDING_UNRESOLVED"):
        build_evidence_package_from_research_result(
            result.model_copy(update={"validation_trace_ids": ("other-trace",)}),
            result_store=store,
            candidate_id=None,
        )
