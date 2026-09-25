from __future__ import annotations

import json
from pathlib import Path

import pytest

from sigforge.application.research_result_adapter import (
    research_result_from_validation_run,
)
from sigforge.application.research_result_store import (
    ResearchResultStore,
    ResearchResultStoreError,
)
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.hypothesis_identity import HypothesisIdentity
from sigforge.contracts.research_run import ResearchRun, SequenceRef
from sigforge.layer7_evolution.alpha.validation_runner import ValidationRun


def _run() -> ResearchRun:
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
    return ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref="RU-1",
        lock_sha256="b" * 64,
        dataset_identity=dataset,
        hypothesis_identity=hypothesis,
        economic_unit_version="economic-v1",
        sequence_ref=SequenceRef(sequence_id="c" * 64, sequence_fingerprint="c" * 64),
    )


def _result(*, contract: str = "claim-policy-v1"):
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
    return research_result_from_validation_run(
        validation,
        research_run=_run(),
        validation_contract_ref=contract,
        validation_trace_ids=("trace-1",),
        producer_identity="test",
    )


def _write_json(path: Path, payload: dict) -> None:
    path.write_text(json.dumps(payload), encoding="utf-8")


def test_round_trip_and_same_payload_idempotency(tmp_path: Path) -> None:
    store = ResearchResultStore.from_root(tmp_path)
    result = _result()
    first = store.save(result)
    assert store.save(result) == first
    assert store.find_by_id(result.research_result_id) == result


def test_same_id_different_payload_is_conflict(tmp_path: Path) -> None:
    store = ResearchResultStore.from_root(tmp_path)
    result = _result()
    store.save(result)
    path = tmp_path / f"{result.research_result_id}.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["result"]["ic_mean"] = 0.2
    path.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(ResearchResultStoreError, match="RESULT_ID_CONFLICT"):
        store.save(result)


def test_malformed_unknown_and_blocked_artifacts_are_hidden(
    tmp_path: Path,
) -> None:
    result = _result()
    _write_json(tmp_path / "bad.json", {"kind": "research_result", "result": {}})
    _write_json(
        tmp_path / "unknown.json",
        {"kind": "other", "result": result.model_dump(mode="json")},
    )
    _write_json(
        tmp_path / "blocked.json",
        {"kind": "research_result_block", "result": result.artifact_payload()},
    )
    with pytest.raises(ResearchResultStoreError, match="RESEARCH_RESULT_NOT_FOUND"):
        ResearchResultStore.from_root(tmp_path).find_by_id(result.research_result_id)


def test_duplicate_run_trace_is_ambiguous(tmp_path: Path) -> None:
    store = ResearchResultStore.from_root(tmp_path)
    first = _result()
    second = _result(contract="other-contract")
    store.save(first)
    store.save(second)
    with pytest.raises(ResearchResultStoreError, match="RESEARCH_RESULT_AMBIGUOUS"):
        store.find_by_run_and_trace(first.research_run_id, first.validation_trace_ids)
