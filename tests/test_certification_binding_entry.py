"""P0-6 Commit 1 - canonical economic binding as a Certification Entry precondition.

DEC-CERTAUTH section 10 (Human Gate (a) APPROVED): the canonical economic
binding is enforced at ``evaluate_evidence_package`` as a PRECONDITION, before
any certification criterion runs.

    Binding PASS -> existing Certification Criteria -> CertificationDecision
    Binding FAIL -> existing _invalid(...) -> decision == "INVALID"
                    (criteria_results == {}, so a binding failure can never be
                     certified through criterion PASS)

The binding itself is not re-implemented here: ``verify_canonical_economic_binding``
is the single verifier and ``tests/test_evidence_binding.py`` already owns its
full reason-code matrix. This module only proves the ENTRY-level contract:
which failures block the entry, and what the blocked decision looks like.

Not covered here, by construction:
* ``BINDING_FINGERPRINT_MISMATCH`` - the entry never accepts a caller-supplied
  binding, so a stored binding can never be replayed through it (verifier-level
  coverage lives in ``tests/test_evidence_binding.py``).
* missing default ledger side effects - see
  ``test_evidence_type_certification.test_authority_does_not_create_a_missing_default_ledger``.
"""

from __future__ import annotations

from sigforge.application.research_certification import evaluate_evidence_package
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_run_store import ResearchRunStore
from tests.certauth_helpers import canonical_substrate, hex64

FAILED_PREFIX = "BINDING_VERIFICATION_FAILED:"

#: The frozen certification criterion key set (P0-6 must not add a criterion).
CRITERION_KEYS = {
    "oos",
    "robustness",
    "replication",
    "multiplicity",
    "evidence_integrity",
    "provenance_integrity",
    "evidence_type_directional",
    # layered certification standard (cert-v2, CHG-2026-11-012)
    "n_ge_50",
    "dsr_ge_0_95",
    "sharpe_annualized_gt_1_5",
    "capacity_within_validated_notional",
    "net_mean_gt_0_at_2x_cost",
    "cost_source_single",
}


class _UnreadableLedger:
    """A ledger whose read path fails (EVIDENCE_LEDGER_UNREADABLE)."""

    def by_kind(self, kind: str):  # noqa: ANN001, ANN201 - stub
        raise RuntimeError("ledger unreadable")


def _entry(substrate, **overrides):
    inputs = substrate.canonical_inputs()
    inputs.update(overrides)
    return evaluate_evidence_package(substrate.package(), **inputs)


def _expect_binding_block(decision) -> str:
    """A binding failure is INVALID and the criteria were never evaluated."""
    assert decision.decision == "INVALID"
    assert decision.criteria_results == {}
    assert decision.decision_reason.startswith(FAILED_PREFIX)
    return decision.decision_reason


# ---------------------------------------------------------------------------
# A. Binding PASS
# ---------------------------------------------------------------------------


def test_binding_pass_reaches_the_existing_certification_criteria(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=60)
    decision = _entry(substrate)
    # the frozen criterion set ran (binding is not a criterion and adds none)
    assert set(decision.criteria_results) == CRITERION_KEYS
    assert decision.certification_rules_version == "cert-v2"
    for name in ("n_ge_50", "dsr_ge_0_95", "sharpe_annualized_gt_1_5", "capacity_within_validated_notional",
                 "net_mean_gt_0_at_2x_cost", "cost_source_single"):
        assert decision.criteria_results[name] == "PASS", name
    assert decision.criteria_results["evidence_type_directional"] == "PASS"


def test_binding_is_not_a_criterion_and_does_not_fingerprint_the_package(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    package = substrate.package()
    decision = _entry(substrate)
    assert "binding" not in "".join(decision.criteria_results)
    # the sealed package fingerprint (and therefore the decision's binding of
    # it) is unchanged: the canonical binding stays a separate namespace.
    assert decision.evidence_fingerprint == package.evidence_fingerprint


def test_binding_pass_is_recomputed_not_trusted(tmp_path) -> None:
    """The same substrate always yields the same decision identity."""
    substrate = canonical_substrate(tmp_path, sample_count=2)
    first = _entry(substrate)
    second = _entry(substrate)
    assert first.decision == second.decision == "NOT_CERTIFIED"
    assert first.decision_id == second.decision_id


# ---------------------------------------------------------------------------
# B. Binding FAIL -> INVALID (criteria never evaluated)
# ---------------------------------------------------------------------------


def test_missing_run_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    empty_store = ResearchRunStore.from_root(tmp_path / "no-runs")
    decision = _entry(substrate, run=None, sequence=None, research_run_store=empty_store)
    assert "RESEARCH_RUN_MISSING" in _expect_binding_block(decision)


def test_missing_sequence_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    empty_store = ResearchRunStore.from_root(tmp_path / "no-runs")
    decision = _entry(substrate, sequence=None, research_run_store=empty_store)
    assert "CANONICAL_SEQUENCE_MISSING" in _expect_binding_block(decision)


def test_run_sequence_binding_invalid_blocks(tmp_path) -> None:
    first = canonical_substrate(tmp_path / "a", sample_count=2)
    # same run identity (the run id is content-addressed over the declaration,
    # not the sample set) but a different sequence
    other = canonical_substrate(tmp_path / "b", sample_count=3)
    decision = _entry(first, sequence=other.sequence)
    assert "RUN_SEQUENCE_BINDING_INVALID" in _expect_binding_block(decision)


def test_package_run_identity_mismatch_blocks(tmp_path) -> None:
    first = canonical_substrate(tmp_path / "a", sample_count=2)
    other = canonical_substrate(tmp_path / "b", unit="RG-OTHER-UNIT", sample_count=2)
    # a different but internally valid canonical world: the package still
    # declares the first run
    decision = _entry(
        first,
        run=other.run,
        sequence=other.sequence,
        mapping_store=other.mapping_store,
    )
    assert "PACKAGE_RUN_IDENTITY_MISMATCH" in _expect_binding_block(decision)


def test_package_dataset_identity_mismatch_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    package = substrate.package(dataset_fingerprint=hex64("other-dataset"))
    decision = evaluate_evidence_package(package, **substrate.canonical_inputs())
    assert "PACKAGE_DATASET_IDENTITY_MISMATCH" in _expect_binding_block(decision)


def test_package_hypothesis_identity_mismatch_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    package = substrate.package(hypothesis_id="H-OTHER")
    decision = evaluate_evidence_package(package, **substrate.canonical_inputs())
    assert "PACKAGE_HYPOTHESIS_IDENTITY_MISMATCH" in _expect_binding_block(decision)


def test_package_sample_count_mismatch_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    package = substrate.package(sample_count=substrate.sample_count + 1)
    decision = evaluate_evidence_package(package, **substrate.canonical_inputs())
    assert "PACKAGE_SAMPLE_COUNT_MISMATCH" in _expect_binding_block(decision)


def test_package_horizon_mismatch_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    package = substrate.package(horizon=99)
    decision = evaluate_evidence_package(package, **substrate.canonical_inputs())
    assert "TRACE_HORIZON_MISMATCH" in _expect_binding_block(decision)


def test_incomplete_economic_sample_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2, declared_cost=False)
    assert substrate.sample_count == 0
    package = substrate.package(sample_count=1)
    decision = evaluate_evidence_package(package, **substrate.canonical_inputs())
    assert "NO_COMPLETE_ECONOMIC_SAMPLE" in _expect_binding_block(decision)


def test_unreadable_evidence_ledger_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    decision = _entry(substrate, evidence_ledger=_UnreadableLedger())
    assert "EVIDENCE_LEDGER_UNREADABLE" in _expect_binding_block(decision)


def test_unresolved_validation_trace_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    ledger = substrate.ledger_with(
        substrate.row(trace_id="elsewhere-trace"), name="unresolved.db"
    )
    decision = _entry(substrate, evidence_ledger=ledger)
    assert "VALIDATION_TRACE_UNRESOLVED" in _expect_binding_block(decision)


def test_trace_identity_mismatch_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    ledger = substrate.ledger_with(
        substrate.row(sequence_id="9" * 64, sequence_fingerprint="9" * 64),
        name="trace-identity.db",
    )
    decision = _entry(substrate, evidence_ledger=ledger)
    assert "TRACE_CANONICAL_IDENTITY_MISMATCH" in _expect_binding_block(decision)


def test_trace_measurement_source_not_measured_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    ledger = substrate.ledger_with(
        substrate.row(measurement_source="injected"), name="injected.db"
    )
    decision = _entry(substrate, evidence_ledger=ledger)
    assert "TRACE_MEASUREMENT_SOURCE_NOT_MEASURED" in _expect_binding_block(decision)


def test_trace_evidence_type_missing_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    ledger = substrate.ledger_with(substrate.row(evidence_type=None), name="no-type.db")
    decision = _entry(substrate, evidence_ledger=ledger)
    assert "TRACE_EVIDENCE_TYPE_MISSING" in _expect_binding_block(decision)


def test_unregistered_hypothesis_mapping_blocks(tmp_path) -> None:
    substrate = canonical_substrate(tmp_path, sample_count=2)
    empty = HypothesisMappingStore.from_root(tmp_path / "empty-registries")
    decision = _entry(substrate, mapping_store=empty)
    assert "HYPOTHESIS_MAPPING_INVALID" in _expect_binding_block(decision)


def test_binding_failure_can_never_be_certified(tmp_path) -> None:
    """Even with otherwise-PASSing criteria, a binding failure stays INVALID."""
    substrate = canonical_substrate(tmp_path, sample_count=60)
    package = substrate.package(
        hypothesis_id="H-OTHER",
        qualification_criteria_claims={
            "oos": "PASS",
            "robustness": "PASS",
            "replication": "PASS",
            "multiplicity": "PASS",
        },
        net_ci_low_bps=99.0,
        net_edge_bps=99.0,
    )
    decision = evaluate_evidence_package(package, **substrate.canonical_inputs())
    assert decision.decision == "INVALID"
    assert decision.decision != "CERTIFIED"
