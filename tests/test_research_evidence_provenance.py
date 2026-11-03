from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.application.research_evidence_builder import (
    ResearchEvidenceBuildError,
    build_research_evidence,
)
from sigforge.application.research_evidence_store import (
    ResearchEvidenceStore,
    ResearchEvidenceStoreError,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.contracts.research_result import ResearchResult


def _result() -> ResearchResult:
    return ResearchResult(
        research_run_id="a" * 64,
        research_unit_ref="RU-1",
        hypothesis_ref="hyp-1",
        dataset_identity_fingerprint="b" * 64,
        validation_trace_ids=("trace-1",),
        validation_contract_ref="claim-policy-v1",
        measurement_status="MEASURED",
        sample_count=10,
        window_returns_source="returns.json",
        producer_identity="result-producer",
    )


def test_builder_uses_explicit_result_id_and_store(tmp_path: Path) -> None:
    results = ResearchResultStore.from_root(tmp_path / "results")
    result = _result()
    results.save(result)
    evidence = build_research_evidence(
        result.research_result_id,
        result_store=results,
        producer_identity="evidence-producer",
    )
    assert evidence.research_result_id == result.research_result_id


def test_builder_does_not_guess_from_run_or_trace(tmp_path: Path) -> None:
    with pytest.raises(ResearchEvidenceBuildError, match="RESEARCH_RESULT_REF_MISSING"):
        build_research_evidence(
            "",
            result_store=ResearchResultStore.from_root(tmp_path),
            producer_identity="producer",
        )


def test_builder_rejects_unknown_id_even_when_weak_fields_match(tmp_path: Path) -> None:
    result = _result()
    results = ResearchResultStore.from_root(tmp_path / "results")
    results.save(result)
    with pytest.raises(ResearchEvidenceBuildError, match="UNRESOLVED"):
        build_research_evidence(
            "f" * 64,
            result_store=results,
            producer_identity="producer",
        )


def test_builder_does_not_fallback_to_run_trace_lookup() -> None:
    class ExplicitOnlyStore:
        def find_by_id(self, _result_id: str) -> ResearchResult:
            raise RuntimeError("unknown")

        def find_by_run_and_trace(self, *_args: object) -> ResearchResult:
            raise AssertionError("weak lookup must not be called")

    with pytest.raises(ResearchEvidenceBuildError, match="UNRESOLVED"):
        build_research_evidence(
            "a" * 64,
            result_store=ExplicitOnlyStore(),
            producer_identity="producer",
        )


def test_store_is_append_only_and_metadata_idempotent(tmp_path: Path) -> None:
    result = _result()
    results = ResearchResultStore.from_root(tmp_path / "results")
    results.save(result)
    first = build_research_evidence(
        result.research_result_id,
        result_store=results,
        producer_identity="one",
        produced_at_utc="2026-09-22T00:00:00Z",
    )
    second = first.model_copy(
        update={"producer_identity": "two", "produced_at_utc": "2026-09-23T00:00:00Z"}
    )
    store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    path = store.save(first)
    assert store.save(second) == path
    assert store.find_by_result_id(result.research_result_id).research_evidence_id == first.research_evidence_id


def test_store_hides_unknown_and_malformed_artifacts(tmp_path: Path) -> None:
    root = tmp_path / "evidence"
    root.mkdir()
    (root / "unknown.json").write_text(json.dumps({"kind": "other"}), encoding="utf-8")
    (root / "broken.json").write_text("{", encoding="utf-8")
    with pytest.raises(ResearchEvidenceStoreError, match="NOT_FOUND"):
        ResearchEvidenceStore.from_root(root).find_by_id("f" * 64)


def test_store_rejects_ambiguous_reverse_result_resolution(tmp_path: Path) -> None:
    result = _result()
    results = ResearchResultStore.from_root(tmp_path / "results")
    results.save(result)
    evidence = build_research_evidence(
        result.research_result_id,
        result_store=results,
        producer_identity="producer",
    )
    store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    original = store.save(evidence)
    duplicate = original.with_name("duplicate.json")
    duplicate.write_text(original.read_text(encoding="utf-8"), encoding="utf-8")
    with pytest.raises(ResearchEvidenceStoreError, match="AMBIGUOUS"):
        store.find_by_result_id(result.research_result_id)
