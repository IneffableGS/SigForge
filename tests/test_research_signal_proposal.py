"""Task 1/2: IntentSource.RESEARCH_ADVISORY + ResearchSignalProposal."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from sigforge.contracts.intent_source import IntentSource
from sigforge.contracts.research_signal_proposal import (
    ResearchSignalProposal,
    is_expired,
    proposal_fingerprint,
)


def test_research_advisory_source_exists():
    assert IntentSource.RESEARCH_ADVISORY == "RESEARCH_ADVISORY"


def _sample_proposal(**overrides):
    base = {
        "proposal_id": "adv-abc123",
        "analysis_id": "analysis-1",
        "unit_ref": None,
        "symbol": "BTCUSDT",
        "direction": "long",
        "confidence": 0.6,
        "rationale": "sealed research artifact advisory",
        "artifact_fingerprint": "0" * 64,
        "artifact_type": "sealed_analysis",
        "generated_at_utc": datetime(2026, 9, 6, tzinfo=timezone.utc),
        "expires_at_utc": datetime(2026, 9, 6, 1, tzinfo=timezone.utc),
    }
    base.update(overrides)
    return ResearchSignalProposal(**base)


def test_valid_proposal():
    p = _sample_proposal()
    assert p.advisory is True
    assert len(p.artifact_fingerprint) == 64


def test_missing_fingerprint_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(artifact_fingerprint=None)


def test_invalid_fingerprint_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(artifact_fingerprint="not-a-sha256")


def test_missing_analysis_id_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(analysis_id=None)


def test_invalid_direction_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(direction="sideways")


def test_confidence_out_of_range_rejected():
    with pytest.raises(ValidationError):
        _sample_proposal(confidence=1.5)


def test_advisory_cannot_be_false():
    with pytest.raises(ValidationError):
        _sample_proposal(advisory=False)


def test_fingerprint_deterministic_and_tamper_sensitive():
    p = _sample_proposal()
    assert proposal_fingerprint(p) == proposal_fingerprint(p)
    q = p.model_copy(update={"rationale": "tampered"})
    assert proposal_fingerprint(p) != proposal_fingerprint(q)


def test_fingerprint_same_across_versions():
    v1 = _sample_proposal(version=1)
    v2 = _sample_proposal(version=2)
    assert proposal_fingerprint(v1) == proposal_fingerprint(v2)


def test_artifact_and_proposal_fingerprints_are_distinct_concepts():
    p = _sample_proposal()
    assert len(p.artifact_fingerprint) == 64
    assert proposal_fingerprint(p) != p.artifact_fingerprint


def test_expired_proposal_detected():
    p = _sample_proposal(
        expires_at_utc=datetime(2020, 1, 1, tzinfo=timezone.utc)
    )
    assert is_expired(p, now=datetime(2021, 1, 1, tzinfo=timezone.utc))


def test_roundtrip_serialization():
    p = _sample_proposal()
    restored = ResearchSignalProposal.model_validate_json(p.model_dump_json())
    assert restored == p
