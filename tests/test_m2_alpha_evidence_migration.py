from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from sigforge.application.legacy_alpha_evidence_adapter import (
    LegacyAlphaEvidenceMigrationError,
    adapt_legacy_alpha_evidence,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.contracts.research_result import ResearchResult
from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence


def _result() -> ResearchResult:
    return ResearchResult(
        research_run_id="a" * 64,
        research_unit_ref="RU-1",
        hypothesis_ref="hyp-1",
        dataset_identity_fingerprint="b" * 64,
        validation_trace_ids=("trace-1",),
        validation_contract_ref="claim-v1",
        measurement_status="MEASURED",
        sample_count=10,
        window_returns_source="returns.json",
        producer_identity="result",
    )


def _alpha(sample_count: int = 10) -> AlphaEvidence:
    return AlphaEvidence(
        alpha_ref="alpha-1",
        hypothesis_id="hyp-1",
        edge_bps=1.0,
        gross_edge_bps=2.0,
        tca_bps=1.0,
        net_edge_bps=1.0,
        ci_low=0.1,
        ci_high=2.0,
        sample_count=sample_count,
        certified=False,
        derivation="legacy",
        provenance={"window_returns_source": "returns.json"},
        evidence_fingerprints={"validation_trace_id": "trace-1"},
        validated_at="2026-09-22T00:00:00Z",
    )


def test_legacy_adapter_requires_explicit_result_id(tmp_path: Path) -> None:
    with pytest.raises(LegacyAlphaEvidenceMigrationError, match="REF_MISSING"):
        adapt_legacy_alpha_evidence(
            _alpha(),
            research_result_id="",
            result_store=ResearchResultStore.from_root(tmp_path),
            producer_identity="adapter",
        )


def test_legacy_adapter_accepts_lossless_explicit_binding(tmp_path: Path) -> None:
    result = _result()
    store = ResearchResultStore.from_root(tmp_path)
    store.save(result)
    migrated = adapt_legacy_alpha_evidence(
        _alpha(),
        research_result_id=result.research_result_id,
        result_store=store,
        producer_identity="adapter",
    )
    assert migrated.research_result_id == result.research_result_id


def test_legacy_adapter_blocks_trace_mismatch(tmp_path: Path) -> None:
    result = _result()
    store = ResearchResultStore.from_root(tmp_path)
    store.save(result)
    bad = _alpha()
    bad.evidence_fingerprints["validation_trace_id"] = "other"
    with pytest.raises(LegacyAlphaEvidenceMigrationError, match="TRACE_MISMATCH"):
        adapt_legacy_alpha_evidence(
            bad,
            research_result_id=result.research_result_id,
            result_store=store,
            producer_identity="adapter",
        )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("hypothesis_id", "other"),
        ("sample_count", "malformed"),
    ],
)
def test_legacy_adapter_rejects_non_lossless_measurement_binding(
    tmp_path: Path, field: str, value: object
) -> None:
    result = _result()
    store = ResearchResultStore.from_root(tmp_path)
    store.save(result)
    evidence = replace(_alpha(), **{field: value})
    with pytest.raises(LegacyAlphaEvidenceMigrationError):
        adapt_legacy_alpha_evidence(
            evidence,
            research_result_id=result.research_result_id,
            result_store=store,
            producer_identity="adapter",
        )
