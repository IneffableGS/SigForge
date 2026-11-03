"""Data layer → research-unit layer eligibility tests (C-L1-04 / C-L1-10, HG-L1-1..5, Q-03)."""

from __future__ import annotations

import pytest

from sigforge.application.dataset_state import (
    DatasetStateStore,
    build_day_state_record,
)
from sigforge.application.research_eligibility import (
    ABSENT_REQUIREMENT_ID,
    CONSTRAINT_GAPS_ACCEPTED,
    CONSTRAINT_PARTIAL_ACCEPTED,
    CONSTRAINT_UNSEALED_ACCEPTED,
    REASON_REQUIREMENT_MISSING,
    evaluate_eligibility,
    produce_admission,
)
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.research_eligibility import EligibilityStatus
from sigforge.contracts.research_data_requirement import (
    ByteIdentityRequirement,
    OrderingRequirement,
    ResearchRequirement,
    SealRequirement,
)

SHA = "a" * 64
TS = "2026-09-27T00:00:00.000000Z"


def _state(
    *,
    manifest_present: bool = True,
    present_symbols=("SOLUSDT",),
    expected_symbols=("SOLUSDT",),
    coverage_report=None,
    byte_verification: bool | None = True,
    manifest_verified: bool | None = True,
):
    return build_day_state_record(
        dataset_ref="dataset-1",
        expected_symbols=expected_symbols,
        present_symbols=present_symbols,
        observed_at_utc=TS,
        producer_identity="test-producer",
        manifest_present=manifest_present,
        manifest_verified=manifest_verified,
        byte_verification=byte_verification,
        coverage_report=coverage_report,
    )


def _truth(**overrides) -> DatasetTruth:
    kwargs = dict(
        dataset_ref="dataset-1",
        dataset_sha256=SHA,
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-manifest-1",
        clock_semantics="venue_event_time",
        schema_ref="tardis-book-ticker-v1",
        normalization_version="normalization-v1",
        observed_completeness=0.99,
        replay_binding_ref="replay-1",
        state_record=_state(),
    )
    kwargs.update(overrides)
    return DatasetTruth(**kwargs)


def _requirement(**overrides) -> ResearchRequirement:
    kwargs = dict(
        requirement_id="req-1",
        research_unit_ref="RU-1",
        required_provider="binance-ws",
        required_clock_semantics="venue_event_time",
    )
    kwargs.update(overrides)
    return ResearchRequirement(**kwargs)


def test_fully_satisfied_is_eligible() -> None:
    verdict = evaluate_eligibility(truth=_truth(), requirement=_requirement())
    assert verdict.status is EligibilityStatus.ELIGIBLE
    assert verdict.admitted is True
    assert verdict.reasons == () and verdict.constraints == ()


# -- Q-03 ---------------------------------------------------------------------


def test_locked_unit_without_a_requirement_is_ineligible() -> None:
    verdict = evaluate_eligibility(truth=_truth(), requirement=None)
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert verdict.reasons == (REASON_REQUIREMENT_MISSING,)
    assert verdict.requirement_id == ABSENT_REQUIREMENT_ID
    assert verdict.admitted is False


# -- provider / provenance ----------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"provider_id": "tardis.dev"}, "PROVIDER_MISMATCH"),
        ({"provider_id": None}, "PROVIDER_UNKNOWN"),
        ({"acquisition_manifest_ref": None}, "PROVENANCE_MISSING"),
    ],
)
def test_provider_and_provenance_violations(overrides, reason) -> None:
    verdict = evaluate_eligibility(
        truth=_truth(**overrides), requirement=_requirement()
    )
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert reason in verdict.reasons


def test_fallback_without_recorded_provenance_is_ineligible() -> None:
    truth = _truth(acquisition_manifest_ref=None, fallback_from=("binance-rest-fapi",))
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert "FALLBACK_WITHOUT_PROVENANCE" in verdict.reasons


def test_declared_fallback_with_provenance_is_allowed_when_the_unit_asks_for_it() -> None:
    truth = _truth(
        provider_id="gate.io",
        fallback_from=("binance-rest-fapi",),
    )
    verdict = evaluate_eligibility(
        truth=truth, requirement=_requirement(required_provider="gate.io")
    )
    assert verdict.status is EligibilityStatus.ELIGIBLE


# -- seal / partial / gaps / integrity ---------------------------------------


def test_unsealed_is_not_accepted_when_seal_is_required() -> None:
    truth = _truth(
        state_record=_state(manifest_present=False, manifest_verified=None,
                            byte_verification=None)
    )
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert "SEAL_NOT_SATISFIED" in verdict.reasons


def test_partial_is_conditionally_eligible_only_when_the_unit_allows_it() -> None:
    truth = _truth(
        state_record=_state(present_symbols=("SOLUSDT",),
                            expected_symbols=("SOLUSDT", "ETHUSDT"))
    )
    strict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert strict.status is EligibilityStatus.INELIGIBLE
    assert "PARTIAL_DATASET_NOT_ACCEPTED" in strict.reasons

    tolerant = evaluate_eligibility(
        truth=truth,
        requirement=_requirement(
            required_seal=SealRequirement.PARTIAL_ALLOWED,
            tolerance_constraints=("exclude_missing_symbols",),
        ),
    )
    assert tolerant.status is EligibilityStatus.CONDITIONALLY_ELIGIBLE
    assert CONSTRAINT_PARTIAL_ACCEPTED in tolerant.constraints
    assert tolerant.admitted is True


def test_unsealed_is_conditionally_eligible_when_explicitly_allowed() -> None:
    truth = _truth(
        state_record=_state(manifest_present=False, manifest_verified=None,
                            byte_verification=None)
    )
    verdict = evaluate_eligibility(
        truth=truth,
        requirement=_requirement(
            required_seal=SealRequirement.UNSEALED_ALLOWED,
            tolerance_constraints=("consume_partial_day",),
        ),
    )
    assert verdict.status is EligibilityStatus.CONDITIONALLY_ELIGIBLE
    assert CONSTRAINT_UNSEALED_ACCEPTED in verdict.constraints


def test_gap_tolerance_is_a_unit_decision() -> None:
    gapped = _state(coverage_report={
        "per_symbol": {"SOLUSDT": {"problems": ["GAP_ABOVE_THRESHOLD:90000ms"]}}
    })
    truth = _truth(state_record=gapped)

    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert "GAP_ABOVE_REQUIREMENT" in verdict.reasons

    tolerant = evaluate_eligibility(
        truth=truth,
        requirement=_requirement(
            gaps_tolerated=True,
            tolerance_constraints=("exclude_gap_windows",),
        ),
    )
    assert tolerant.status is EligibilityStatus.CONDITIONALLY_ELIGIBLE
    assert CONSTRAINT_GAPS_ACCEPTED in tolerant.constraints


def test_integrity_invalid_is_never_admitted() -> None:
    truth = _truth(state_record=_state(byte_verification=False))
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert "DATASET_INTEGRITY_INVALID" in verdict.reasons


def test_missing_state_cannot_be_evaluated() -> None:
    verdict = evaluate_eligibility(
        truth=_truth(state_record=None), requirement=_requirement()
    )
    assert "DATASET_STATE_MISSING" in verdict.reasons


# -- ordering / identity / clock / replay ------------------------------------


def test_ordering_requirement_is_fail_closed() -> None:
    pre_audit = _state(manifest_present=False, manifest_verified=None,
                       byte_verification=None)
    unknown = evaluate_eligibility(
        truth=_truth(state_record=pre_audit),
        requirement=_requirement(required_ordering=OrderingRequirement.MONOTONIC_REQUIRED),
    )
    assert "ORDERING_STATUS_UNKNOWN" in unknown.reasons

    violating = _state(coverage_report={
        "per_symbol": {"SOLUSDT": {"problems": ["MONOTONICITY_VIOLATIONS:3"]}}
    })
    broken = evaluate_eligibility(
        truth=_truth(state_record=violating),
        requirement=_requirement(required_ordering=OrderingRequirement.MONOTONIC_REQUIRED),
    )
    assert "ORDERING_NOT_MONOTONIC" in broken.reasons


def test_declaration_only_identity_cannot_satisfy_a_byte_identity_requirement() -> None:
    truth = _truth(dataset_sha256=None)
    strict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert "BYTE_IDENTITY_MISSING" in strict.reasons

    relaxed = evaluate_eligibility(
        truth=truth,
        requirement=_requirement(
            required_byte_identity=ByteIdentityRequirement.DECLARATION_IDENTITY_ONLY
        ),
    )
    assert relaxed.status is EligibilityStatus.ELIGIBLE


def test_clock_and_replay_requirements() -> None:
    mismatch = evaluate_eligibility(
        truth=_truth(clock_semantics="receive_time"), requirement=_requirement()
    )
    assert "CLOCK_SEMANTICS_MISMATCH" in mismatch.reasons

    unbound = evaluate_eligibility(
        truth=_truth(replay_binding_ref=None), requirement=_requirement()
    )
    assert "REPLAY_BINDING_MISSING" in unbound.reasons


def test_requirement_rejects_unconstrained_degradation() -> None:
    with pytest.raises(ValueError, match="must declare tolerance_constraints"):
        _requirement(required_seal=SealRequirement.PARTIAL_ALLOWED)


# -- admission ---------------------------------------------------------------


def test_admission_records_an_ineligible_verdict_instead_of_hiding_it() -> None:
    admission = produce_admission(
        truth=_truth(provider_id="tardis.dev"),
        requirement=_requirement(),
        produced_at_utc=TS,
        producer_identity="test-producer",
    )
    assert admission.admitted is False
    payload = admission.to_payload()
    assert payload["admitted"] is False
    assert "PROVIDER_MISMATCH" in payload["verdict"]["reasons"]


def test_admission_state_store_round_trip_is_consistent(tmp_path) -> None:
    store = DatasetStateStore.from_root(tmp_path)
    record = _state()
    store.append(record)
    restored = store.latest_for("dataset-1")
    assert restored is not None
    admission = produce_admission(
        truth=_truth(state_record=restored),
        requirement=_requirement(),
        produced_at_utc=TS,
        producer_identity="test-producer",
    )
    assert admission.admitted is True
