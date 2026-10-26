"""HG-04 (Human Gate, APPROVED) — evidence_type data model + round-trip.

Scope of this test module (Commit 1):

* ``ValidationEvidence`` carries a declared ``evidence_type`` and survives the
  ledger dict round-trip (``to_dict`` -> payload -> ``_evidence_from_payload``).
* ``AlphaEvidence`` carries the declared type on the evidence envelope.
* ``validate_alpha_evidence`` passes the declared type through verbatim and
  never infers one: a missing declaration stays empty.
* ``run_validation`` persists the declared type so it can be read back.

Nothing here tests the Certification decision (that is Commit 2), and nothing
here creates a DIRECTIONAL_TRADE_EDGE producer (H-3 = BLOCKED): the type is a
declared input supplied by the caller/test, never derived.
"""

from __future__ import annotations

import pytest

from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
from sigforge.layer7_evolution.alpha.hypothesis_registry import (
    AlphaHypothesis,
    HypothesisRegistry,
)
from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
from sigforge.layer7_evolution.alpha.memory import (
    ValidationEvidence,
    _evidence_from_payload,
    load_validation_evidence,
)
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)
from sigforge.layer7_evolution.alpha.spec import SourceSpec
from sigforge.layer7_evolution.alpha.validation_runner import run_validation
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.layer7_evolution.alpha.policy import ValidationPolicy

# Flow and parity tests on per-period scorecards (injected ICs carry no sampling
# frequency, so annualization is UNKNOWN): pin the pre-HG-OI02-1026 basis.
_PER_PERIOD = ValidationPolicy(risk_metric_basis="per_period")
from tests.alpha_test_clock import freeze_alpha_clock, iso_before

HYP = "h1"
# Varying series so the scorecard can produce sharpe / max_dd / calmar
# (constant series yield a zero std and would leave those metrics missing).
RETURNS = [0.006, 0.008, -0.002, 0.009, 0.005] * 44
ICS = [0.06, 0.07, -0.02, 0.05, 0.04] * 44


@pytest.fixture(autouse=True)
def _freeze_alpha_freshness_clock(monkeypatch) -> None:
    freeze_alpha_clock(monkeypatch)


def _record(return_pct: float, **overrides) -> dict:
    record = {
        "hypothesis_id": HYP,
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


# ---------------------------------------------------------------------------
# ValidationEvidence ledger round-trip
# ---------------------------------------------------------------------------


def test_validation_evidence_roundtrip_preserves_declared_type() -> None:
    evidence = ValidationEvidence(
        hypothesis_id=HYP,
        ic_mean=0.05,
        ic_ir=0.4,
        sample_n=60,
        verdict_status="passed",
        judgment="ok",
        evidence_type=DIRECTIONAL_TRADE_EDGE,
    )
    restored = _evidence_from_payload(evidence.to_dict(), "2026-01-01T00:00:00+00:00")
    assert restored.evidence_type == DIRECTIONAL_TRADE_EDGE
    assert restored.evidence_type == evidence.evidence_type


def test_validation_evidence_roundtrip_default_is_empty() -> None:
    evidence = ValidationEvidence(
        hypothesis_id=HYP,
        ic_mean=None,
        ic_ir=None,
        sample_n=0,
        verdict_status="backlog",
        judgment=None,
    )
    assert evidence.evidence_type == ""
    payload = evidence.to_dict()
    assert payload["evidence_type"] == ""
    restored = _evidence_from_payload(payload, "2026-01-01T00:00:00+00:00")
    assert restored.evidence_type == ""


def test_validation_evidence_roundtrip_preserves_unknown_declaration() -> None:
    """A declared-but-unsupported type is preserved verbatim, never inferred.

    The Certification Authority (Commit 2) is what fails closed on a
    non-DIRECTIONAL_TRADE_EDGE value; the ledger must not silently rewrite it,
    so the rejection stays auditable.
    """
    evidence = ValidationEvidence(
        hypothesis_id=HYP,
        ic_mean=0.05,
        ic_ir=0.4,
        sample_n=60,
        verdict_status="passed",
        judgment="ok",
        evidence_type="SOME_OTHER_DECLARED_TYPE",
    )
    restored = _evidence_from_payload(evidence.to_dict(), "2026-01-01T00:00:00+00:00")
    assert restored.evidence_type == "SOME_OTHER_DECLARED_TYPE"


# ---------------------------------------------------------------------------
# AlphaEvidence envelope carries the declared type
# ---------------------------------------------------------------------------


def test_alpha_evidence_to_dict_carries_declared_type() -> None:
    evidence = AlphaEvidence(
        alpha_ref="",
        hypothesis_id=HYP,
        edge_bps=30.0,
        gross_edge_bps=47.0,
        tca_bps=17.0,
        net_edge_bps=30.0,
        ci_low=25.0,
        ci_high=35.0,
        sample_count=60,
        certified=True,
        derivation="test",
        provenance={},
        evidence_fingerprints={"validation_trace_id": "t1"},
        validated_at="2026-01-01T00:00:00+00:00",
        evidence_gate_passed=True,
        evidence_type=DIRECTIONAL_TRADE_EDGE,
    )
    assert evidence.to_dict()["evidence_type"] == DIRECTIONAL_TRADE_EDGE


def test_validate_alpha_evidence_carries_declared_type() -> None:
    evidence = validate_alpha_evidence(
        _record(0.0039, evidence_type=DIRECTIONAL_TRADE_EDGE),
        hypothesis_id=HYP,
        expected_horizon="6",
    )
    assert evidence is not None
    assert evidence.evidence_type == DIRECTIONAL_TRADE_EDGE


def test_validate_alpha_evidence_missing_type_stays_empty() -> None:
    """No declaration -> empty. The gate never infers a type."""
    evidence = validate_alpha_evidence(_record(0.0039), hypothesis_id=HYP, expected_horizon="6")
    assert evidence is not None
    assert evidence.evidence_type == ""


def test_validate_alpha_evidence_preserves_unknown_declaration() -> None:
    evidence = validate_alpha_evidence(
        _record(0.0039, evidence_type="SOME_OTHER_DECLARED_TYPE"),
        hypothesis_id=HYP,
        expected_horizon="6",
    )
    assert evidence is not None
    assert evidence.evidence_type == "SOME_OTHER_DECLARED_TYPE"


# ---------------------------------------------------------------------------
# run_validation -> ledger -> read-back
# ---------------------------------------------------------------------------


def _registry(tmp_path) -> HypothesisRegistry:
    ledger = LifecycleLedger(str(tmp_path / "lifecycle.db"))
    registry = HypothesisRegistry(hypotheses=[], ledger=ledger)
    registry.register(
        AlphaHypothesis(
            hypothesis_id=HYP,
            name="h1",
            source="return_7d",
            expected_direction="long",
            effective_regime="all",
            falsifiable_ic_range=(-0.02, 0.02),
            invalidation_condition="IC inside range for 200+ samples OOS",
        )
    )
    return registry


def _run_injected(tmp_path, *, evidence_type: str):
    registry = _registry(tmp_path)
    evaluation = EvaluationLedger(str(tmp_path / "eval.db"))
    result = run_validation(
        registry,
        evaluation,
        hypothesis_id=HYP,
        source_spec=SourceSpec.for_factor("return_7d"),
        ics=list(ICS),
        window_returns=list(RETURNS),
        evidence_type=evidence_type,
        policy=_PER_PERIOD,
    )
    return result, evaluation


def test_run_validation_persists_declared_type_to_ledger(tmp_path) -> None:
    run, evaluation = _run_injected(tmp_path, evidence_type=DIRECTIONAL_TRADE_EDGE)
    assert run.gate_status == "passed"

    grouped = load_validation_evidence(evaluation)
    rows = grouped[HYP]
    assert rows
    assert rows[-1].evidence_type == DIRECTIONAL_TRADE_EDGE


def test_run_validation_without_declaration_persists_empty(tmp_path) -> None:
    _result, evaluation = _run_injected(tmp_path, evidence_type="")
    rows = load_validation_evidence(evaluation)[HYP]
    assert rows
    assert rows[-1].evidence_type == ""


def test_run_validation_declared_type_is_the_callers_value_not_derived(tmp_path) -> None:
    """H-3 boundary: the runner records what the caller declares; it derives nothing."""
    _result, evaluation = _run_injected(tmp_path, evidence_type="SOME_OTHER_DECLARED_TYPE")
    rows = load_validation_evidence(evaluation)[HYP]
    assert rows[-1].evidence_type == "SOME_OTHER_DECLARED_TYPE"
    assert rows[-1].window_returns_source == "explicit"
