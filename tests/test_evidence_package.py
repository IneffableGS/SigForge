"""K1/K2/K3: EvidencePackage canonicalization + fingerprint determinism."""

from __future__ import annotations

import json

import pytest

from sigforge.contracts.evidence_package import (
    FINGERPRINT_TARGET,
    EvidencePackage,
    canonical_json,
)
from tests.certauth_helpers import hex64


def _package(**overrides) -> EvidencePackage:
    base = dict(
        research_run_id="run-1",
        hypothesis_id="H-1",
        candidate_id="cand-1",
        measurement_source="measured",
        window_returns_source="research:unit-test",
        alpha_validation_trace_ids=("trace-1",),
        dataset_fingerprint=hex64("dataset"),
        evidence_gate_passed=True,
        sample_count=60,
        net_edge_bps=33.0,
        net_ci_low_bps=25.0,
        horizon=6,
        qualification_result_ref="qual-1",
        producer_identity="test-producer",
        produced_at_utc="2026-09-16T00:00:00Z",
    )
    base.update(overrides)
    return EvidencePackage(**base)


# K1: canonical serialization is deterministic and serialization-independent
def test_canonical_json_sorted_and_tight() -> None:
    a = canonical_json({"b": 1, "a": 2})
    b = canonical_json({"a": 2, "b": 1})
    assert a == b == '{"a":2,"b":1}'


def test_fingerprint_independent_of_serialization(tmp_path) -> None:
    """K2/K1: key order / whitespace changes must not change the fingerprint."""
    p = _package()
    doc1 = json.dumps(p.model_dump(mode="json"), indent=4)
    doc2 = json.dumps(p.model_dump(mode="json"), sort_keys=False, separators=(", ", ": "))
    assert json.loads(doc1) == json.loads(doc2)
    assert p.evidence_fingerprint == _package().evidence_fingerprint


def test_package_id_equals_evidence_fingerprint() -> None:
    p = _package()
    assert p.package_id == p.evidence_fingerprint
    assert len(p.evidence_fingerprint) == 64


def test_fingerprint_target_locked() -> None:
    """Human Gate: fingerprint target is the sealed EvidencePackage itself."""
    assert FINGERPRINT_TARGET == "sealed_evidence_package_v1"
    assert FINGERPRINT_TARGET in canonical_json(_package().canonical_payload())


# K3: any certification-relevant field change must change the fingerprint
@pytest.mark.parametrize(
    "mutator",
    [
        lambda d: d.update({"hypothesis_id": "H-2"}),
        lambda d: d.update({"candidate_id": "cand-2"}),
        lambda d: d.update({"sample_count": 61}),
        lambda d: d.update({"net_ci_low_bps": 25.5}),
        lambda d: d.update({"net_edge_bps": 33.5}),
        lambda d: d.update({"dataset_fingerprint": hex64("other")}),
        lambda d: d.update({"alpha_validation_trace_ids": ("trace-2",)}),
        lambda d: d.update({"window_returns_source": "research:other"}),
        lambda d: d.update({"qualification_result_ref": "qual-2"}),
        lambda d: d.update({"evidence_gate_passed": False}),
    ],
)
def test_semantic_change_changes_fingerprint(mutator):
    payload = _package().canonical_payload()
    mutator(payload)
    changed = EvidencePackage(**{
        **_package().model_dump(),
        **{k: v for k, v in payload.items()},
    })
    assert changed.evidence_fingerprint != _package().evidence_fingerprint


def test_metadata_only_change_keeps_fingerprint():
    """produced_at is artifact metadata, not certification-relevant content."""
    assert (
        _package(produced_at_utc="2026-09-17T00:00:00Z").evidence_fingerprint
        == _package(produced_at_utc="2026-09-16T00:00:00Z").evidence_fingerprint
    )


# mechanical integrity criteria are derived, never declarable
def test_integrity_criteria_are_mechanical() -> None:
    p = _package()
    claims = p.criteria_for_authority({"oos": "PASS", "robustness": "PASS"})
    assert claims["evidence_integrity"] == "PASS"
    assert claims["provenance_integrity"] == "PASS"
    with pytest.raises(ValueError):
        p.criteria_for_authority({"evidence_integrity": "PASS"})


def test_failing_evidence_gate_breaks_integrity() -> None:
    p = _package(evidence_gate_passed=False)
    claims = p.criteria_for_authority()
    assert claims["evidence_integrity"] == "FAIL"


def test_non_measured_source_rejected() -> None:
    with pytest.raises(ValueError):
        _package(measurement_source="injected")


def test_save_load_roundtrip(tmp_path) -> None:
    p = _package()
    target = tmp_path / "pkg" / "evidence_package.json"
    p.save(target)
    loaded = EvidencePackage.load(target)
    assert loaded == p
    assert loaded.evidence_fingerprint == p.evidence_fingerprint
