from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
from sigforge.layer7_evolution.alpha.memory import ValidationEvidence
from tests.alpha_test_clock import freeze_alpha_clock, iso_before


@pytest.fixture(autouse=True)
def _freeze_alpha_freshness_clock(monkeypatch) -> None:
    """Stamp freshness fixtures relative to the fixed TEST_NOW clock."""
    freeze_alpha_clock(monkeypatch)


def _record(return_pct: float, **overrides) -> dict:
    record = {
        "hypothesis_id": "h1",
        "measurement_source": "measured",
        "sample_n": 60,
        "window_returns": [return_pct] * 60,
        "window_returns_source": "signal_bucket_mean_v0.1",
        "timestamp": iso_before(days=5),
        "horizon": "6",
        "_evidence_trace_id": "trace-1",
    }
    record.update(overrides)
    return record


def test_certified_false_when_ci_low_below_22():
    evidence = validate_alpha_evidence(
        _record(0.0038), hypothesis_id="h1", expected_horizon="6"
    )
    assert evidence is not None
    assert evidence.certified is False


def test_certified_true_when_ci_low_at_22():
    evidence = validate_alpha_evidence(
        _record(0.0039), hypothesis_id="h1", expected_horizon="6"
    )
    assert evidence is not None
    assert evidence.certified is True


def test_invalid_evidence_fails_closed():
    assert validate_alpha_evidence(None, hypothesis_id="h1") is None
    assert (
        validate_alpha_evidence(
            _record(0.0039, measurement_source="injected"), hypothesis_id="h1"
        )
        is None
    )
    assert (
        validate_alpha_evidence(
            _record(0.0039, window_returns_source=""), hypothesis_id="h1"
        )
        is None
    )
    assert (
        validate_alpha_evidence(
            _record(0.0039, _evidence_trace_id=""), hypothesis_id="h1"
        )
        is None
    )
    assert (
        validate_alpha_evidence(
            _record(0.0039), hypothesis_id="h1", expected_horizon="12"
        )
        is None
    )


def test_validation_evidence_persists_horizon():
    evidence = ValidationEvidence(
        hypothesis_id="h1",
        ic_mean=0.05,
        ic_ir=0.1,
        sample_n=60,
        verdict_status="passed",
        judgment="validated",
        horizon="6",
    )
    assert evidence.horizon == "6"
    assert evidence.to_dict()["horizon"] == "6"
