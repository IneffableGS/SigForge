"""HG-04 (Human Gate, APPROVED) — Certification economic evidence-type enforcement.

Scope of this test module (Commit 2):

* ``evaluate_certification`` fails closed when the economic evidence type has
  not been verified: missing / unknown / non-DIRECTIONAL_TRADE_EDGE => FAIL.
* The economic thresholds (22 bps / n>=50 / net>0) are byte-for-byte unchanged:
  with a verified type, the same boundary cases still decide the same way.
* ``evaluate_evidence_package`` resolves the type from the BOUND ledger
  evidence only. It accepts no caller-supplied type string.
* P0-6 Commit 1: the same entry first enforces the canonical economic binding
  as a PRECONDITION, so deficient ledger provenance now blocks the decision as
  INVALID before any criterion is evaluated.

H-3 boundary: no DIRECTIONAL_TRADE_EDGE producer is created here or anywhere.
The type is always a declared input supplied by a fixture.
"""

from __future__ import annotations

import inspect

import pytest

from sigforge.application.research_certification import (
    evaluate_certification,
    evaluate_evidence_package,
)
from sigforge.layer7_evolution.alpha.production_contract import (
    DIRECTIONAL_TRADE_EDGE,
)
from tests.certauth_helpers import canonical_substrate

HYP = "H-TEST"
TRACE = "trace-hg04-1"
NO_TYPE_LEDGER = "no-type.db"
UNBOUND_LEDGER = "unbound.db"
CROSS_SECTIONAL_LEDGER = "cross-sectional.db"


def _package(**overrides) -> dict:
    pkg = {
        "candidate_id": "cand-1",
        "research_run_id": "run-1",
        "hypothesis_id": HYP,
        "evidence_fingerprint": "0" * 64,
        "qualification_result_ref": "qual-ref-1",
        "criteria": {
            name: "PASS"
            for name in (
                "oos",
                "robustness",
                "replication",
                "multiplicity",
                "evidence_integrity",
                "provenance_integrity",
            )
        },
        "numbers": {
            "net_ci_low_bps": 25.0,
            "sample_count": 100,
            "net_edge_bps": 40.0,
        },
        "mechanical_checks": {
            "fingerprints_valid": True,
            "evidence_refs_resolved": True,
            "provenance_complete": True,
            "evidence_gate_passed": True,
        },
    }
    pkg.update(overrides)
    return pkg


def _substrate(root):
    """The canonical HG-13 substrate the certification entry now requires."""
    return canonical_substrate(
        root,
        production_hypothesis_id=HYP,
        sample_count=100,
        trace_id=TRACE,
    )


# ---------------------------------------------------------------------------
# fail-closed default
# ---------------------------------------------------------------------------


def test_missing_verified_type_fails_closed() -> None:
    decision = evaluate_certification(_package())
    assert decision.decision == "NOT_CERTIFIED"
    assert decision.criteria_results["evidence_type_directional"] == "FAIL"
    assert "evidence_type_directional=FAIL" in decision.decision_reason


@pytest.mark.parametrize(
    "declared",
    ["", "CROSS_SECTIONAL_PORTFOLIO_EDGE", "directional_trade_edge", "unknown"],
)
def test_non_directional_or_unknown_type_fails_closed(declared: str) -> None:
    decision = evaluate_certification(_package(), evidence_type_verified=declared)
    assert decision.decision == "NOT_CERTIFIED"
    assert decision.criteria_results["evidence_type_directional"] == "FAIL"


def test_verified_directional_type_passes_the_type_criterion() -> None:
    decision = evaluate_certification(
        _package(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE
    )
    assert decision.criteria_results["evidence_type_directional"] == "PASS"
    assert decision.decision == "CERTIFIED"


# ---------------------------------------------------------------------------
# economic thresholds unchanged (22 / 50 / net>0)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ci_low", "samples", "net_edge", "expected"),
    [
        (25.0, 120, 30.0, "PASS"),
        (22.0, 50, 1.0, "PASS"),
        (21.999, 120, 30.0, "FAIL"),
        (25.0, 49, 30.0, "FAIL"),
        (25.0, 120, 0.0, "FAIL"),
        (25.0, 120, -1.0, "FAIL"),
    ],
)
def test_economic_threshold_semantics_unchanged(
    ci_low: float, samples: int, net_edge: float, expected: str
) -> None:
    decision = evaluate_certification(
        _package(
            numbers={
                "net_ci_low_bps": ci_low,
                "sample_count": samples,
                "net_edge_bps": net_edge,
            }
        ),
        evidence_type_verified=DIRECTIONAL_TRADE_EDGE,
    )
    assert decision.criteria_results["ci_low_ge_22bps"] == (
        "PASS" if ci_low >= 22.0 else "FAIL"
    )
    assert decision.criteria_results["n_ge_50"] == (
        "PASS" if samples >= 50 else "FAIL"
    )
    assert decision.criteria_results["net_gt_0"] == (
        "PASS" if net_edge > 0 else "FAIL"
    )
    assert decision.criteria_results["evidence_type_directional"] == "PASS"
    assert decision.decision == ("CERTIFIED" if expected == "PASS" else "NOT_CERTIFIED")


# ---------------------------------------------------------------------------
# authority entry resolves the type from bound ledger evidence
# ---------------------------------------------------------------------------


def test_authority_resolves_type_from_bound_ledger(tmp_path) -> None:
    substrate = _substrate(tmp_path)
    decision = evaluate_evidence_package(
        substrate.package(), **substrate.canonical_inputs()
    )
    assert decision.criteria_results["evidence_type_directional"] == "PASS"
    # No qualification_result_ref on this fixture: the qualification-backed
    # criteria are NOT_RUN, so the overall decision stays NOT_CERTIFIED for a
    # reason unrelated to the evidence type.
    assert "evidence_type_directional" not in decision.decision_reason


def test_authority_rejects_ledger_row_without_type(tmp_path) -> None:
    """P0-6: a bound row without a declared type cannot back the binding."""
    substrate = _substrate(tmp_path)
    ledger = substrate.ledger_with(
        substrate.row(evidence_type=None), name=NO_TYPE_LEDGER
    )
    decision = evaluate_evidence_package(
        substrate.package(), **substrate.canonical_inputs(evidence_ledger=ledger)
    )
    assert decision.decision == "INVALID"
    assert decision.criteria_results == {}
    assert "BINDING_VERIFICATION_FAILED" in decision.decision_reason
    assert "TRACE_EVIDENCE_TYPE_MISSING" in decision.decision_reason


def test_authority_rejects_unbound_trace_id(tmp_path) -> None:
    """P0-6: a trace id the ledger does not hold cannot back the binding."""
    substrate = _substrate(tmp_path)
    ledger = substrate.ledger_with(
        substrate.row(trace_id="other-trace"), name=UNBOUND_LEDGER
    )
    decision = evaluate_evidence_package(
        substrate.package(), **substrate.canonical_inputs(evidence_ledger=ledger)
    )
    assert decision.decision == "INVALID"
    assert "VALIDATION_TRACE_UNRESOLVED" in decision.decision_reason


def test_authority_rejects_non_directional_ledger_type(tmp_path) -> None:
    substrate = _substrate(tmp_path)
    ledger = substrate.ledger_with(
        substrate.row(evidence_type="CROSS_SECTIONAL_PORTFOLIO_EDGE"),
        name=CROSS_SECTIONAL_LEDGER,
    )
    decision = evaluate_evidence_package(
        substrate.package(), **substrate.canonical_inputs(evidence_ledger=ledger)
    )
    assert decision.criteria_results["evidence_type_directional"] == "FAIL"


def test_authority_does_not_accept_a_caller_supplied_type() -> None:
    """The entry point must not expose a type parameter at all."""
    params = inspect.signature(evaluate_evidence_package).parameters
    assert "evidence_type_verified" not in params
    assert "evidence_type" not in params
    with pytest.raises(TypeError):
        evaluate_evidence_package(  # type: ignore[call-arg]
            object(), evidence_type_verified=DIRECTIONAL_TRADE_EDGE
        )


def test_authority_does_not_create_a_missing_default_ledger(tmp_path, monkeypatch) -> None:
    """A missing ledger is unresolvable, never created as a side effect."""
    substrate = _substrate(tmp_path / "substrate")
    monkeypatch.chdir(tmp_path)
    decision = evaluate_evidence_package(
        substrate.package(), **substrate.canonical_inputs(evidence_ledger=None)
    )
    assert decision.decision == "INVALID"
    assert "EVIDENCE_LEDGER_MISSING" in decision.decision_reason
    assert not (tmp_path / "data" / "sigforge_evaluation.db").exists()
