"""L1 adversarial re-audit (Phase 4, A1-A8) as executable checks.

Each test states an attack and the contract behaviour that must stop it. Items
that are only *partially* closed by construction are marked in the test name and
in the report -- a passing test here is not a proof of the whole attack class.
"""

from __future__ import annotations

import gzip
from datetime import datetime, timezone

import pytest

from sigforge.application.dataset_integrity import verify_day_dataset_bytes
from sigforge.application.dataset_state import build_day_state_record
from sigforge.application.research_eligibility import evaluate_eligibility
from sigforge.application.data_provider_registry import (
    BINANCE_REST_PROVIDER_ID,
    BINANCE_VISION_PROVIDER_ID,
    GATE_PROVIDER_ID,
    provider_identity,
)
from sigforge.application.replay_classification import (
    ReplayClassificationError,
    assert_governed_replay,
)
from sigforge.contracts.data_clock_semantics import (
    ARRIVAL_BBO_ATTRIBUTION_CLOCK,
    ClockSemantics,
    LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS,
    is_legacy_declaration,
)
from sigforge.contracts.dataset_identity_kind import MeasurementDatasetBinding
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.research_eligibility import EligibilityStatus
from sigforge.contracts.replay_manifest import ReplayManifest
from sigforge.contracts.research_data_requirement import (
    ByteIdentityRequirement,
    ResearchRequirement,
    SealRequirement,
)
from sigforge.layer1_data.sources.bookticker.manifest import build_day_manifest
from sigforge.layer1_data.sources.bookticker.worm import (
    normalized_csv_path,
    raw_jsonl_path,
)

SHA_DECL = "c" * 64
SHA_BYTES = "d" * 64
TS = "2026-09-27T00:00:00.000000Z"
GOVERNED = "l1_research_data_admission"


def _state(**overrides):
    kwargs = dict(
        dataset_ref="dataset-1",
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="adversarial-audit",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )
    kwargs.update(overrides)
    return build_day_state_record(**kwargs)


def _requirement(**overrides) -> ResearchRequirement:
    kwargs = dict(
        requirement_id="req-1",
        research_unit_ref="RU-1",
        required_provider="binance-ws",
    )
    kwargs.update(overrides)
    return ResearchRequirement(**kwargs)


# -- A1 identity substitution -------------------------------------------------


def test_a1_declaration_hash_cannot_be_used_as_a_market_data_byte_identity() -> None:
    with pytest.raises(ValueError, match="must never equal the market-data byte"):
        MeasurementDatasetBinding(
            measurement_dataset_ref="unit-measurement",
            declaration_identity=SHA_DECL,
            binds_market_data=True,
            market_data_dataset_ref="ds",
            market_data_byte_identity=SHA_DECL,
            market_data_provider_id="binance-ws",
        )


def test_a1_partial_byte_identity_cannot_satisfy_a_unit_that_requires_it() -> None:
    """Only the byte re-verification path can supply the real identity (A4)."""
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        state_record=_state(),
    )
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert "BYTE_IDENTITY_MISSING" in verdict.reasons


# -- A2 provider substitution -------------------------------------------------


def test_a2_declared_provider_is_enforced() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA_BYTES,
        provider_id="tardis.dev",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        state_record=_state(),
    )
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert "PROVIDER_MISMATCH" in verdict.reasons


def test_a2_operational_fallbacks_are_identity_visible() -> None:
    for provider_id in (BINANCE_VISION_PROVIDER_ID, GATE_PROVIDER_ID):
        provider = provider_identity(provider_id)
        assert provider.fallback_from == (BINANCE_REST_PROVIDER_ID,)
        assert provider.is_substituting is True


def test_a2_fallback_without_recorded_provenance_is_refused() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA_BYTES,
        provider_id=GATE_PROVIDER_ID,
        fallback_from=(BINANCE_REST_PROVIDER_ID,),
        replay_binding_ref="replay-1",
        state_record=_state(),
    )
    verdict = evaluate_eligibility(
        truth=truth, requirement=_requirement(required_provider=GATE_PROVIDER_ID)
    )
    assert "FALLBACK_WITHOUT_PROVENANCE" in verdict.reasons


# -- A3 state masquerade ------------------------------------------------------


def test_a3_unsealed_cannot_pass_as_sealed() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA_BYTES,
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        state_record=_state(manifest_present=False, manifest_verified=None,
                            byte_verification=None),
    )
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert "SEAL_NOT_SATISFIED" in verdict.reasons


def test_a3_partial_cannot_pass_as_clean_without_the_unit_allowing_it() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA_BYTES,
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        state_record=_state(
            expected_symbols=("SOLUSDT", "ETHUSDT"),
            present_symbols=("SOLUSDT",),
        ),
    )
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert "PARTIAL_DATASET_NOT_ACCEPTED" in verdict.reasons


def test_a3_gapped_cannot_pass_as_clean_without_the_unit_allowing_it() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA_BYTES,
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        state_record=_state(coverage_report={
            "per_symbol": {"SOLUSDT": {"problems": ["GAP_ABOVE_THRESHOLD:90000ms"]}}
        }),
    )
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert "GAP_ABOVE_REQUIREMENT" in verdict.reasons


# -- A4 manifest / file substitution -----------------------------------------


def test_a4_replaced_underlying_file_is_detected(tmp_path) -> None:
    day = datetime(2026, 9, 26, tzinfo=timezone.utc)
    raw = raw_jsonl_path(tmp_path, day, "SOLUSDT")
    csv = normalized_csv_path(tmp_path, day, "SOLUSDT")
    raw.parent.mkdir(parents=True, exist_ok=True)
    csv.parent.mkdir(parents=True, exist_ok=True)
    with gzip.open(raw, "wt", encoding="utf-8") as handle:
        handle.write('{"s": "SOLUSDT", "E": 1}\n')
    with gzip.open(csv, "wt", encoding="utf-8") as handle:
        handle.write("symbol,timestamp\n")
    build_day_manifest(root=tmp_path, day=day, symbols=["SOLUSDT"],
                        run_id="r", collector_version="0.1.0")

    assert verify_day_dataset_bytes(root=tmp_path, day=day)[0] is True
    with gzip.open(raw, "wt", encoding="utf-8") as handle:
        handle.write('{"s": "SOLUSDT", "E": 2}\n')
    ok, reasons = verify_day_dataset_bytes(root=tmp_path, day=day)
    assert ok is False
    assert any("BYTE_MISMATCH" in r for r in reasons)


# -- A5 clock substitution ----------------------------------------------------


def test_a5_arrival_attribution_clock_is_receive_time() -> None:
    assert ARRIVAL_BBO_ATTRIBUTION_CLOCK is ClockSemantics.RECEIVE_TIME
    assert is_legacy_declaration(LEGACY_ARRIVAL_BBO_CLOCK_SEMANTICS) is True
    assert is_legacy_declaration("receive_time_for_economic_attribution") is False


def test_a5_clock_mismatch_is_refused_by_a_unit_that_declares_one() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA_BYTES,
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        clock_semantics="receive_time",
        state_record=_state(),
    )
    verdict = evaluate_eligibility(
        truth=truth,
        requirement=_requirement(required_clock_semantics="venue_event_time"),
    )
    assert "CLOCK_SEMANTICS_MISMATCH" in verdict.reasons


# -- A6 replay substitution ---------------------------------------------------


def test_a6_replay_binds_the_dataset_identity_it_used() -> None:
    def manifest(byte_id: str) -> ReplayManifest:
        return ReplayManifest(
            replay_ref="replay-1",
            dataset_ref="ds",
            dataset_byte_identity=byte_id,
            provider_id="binance-ws",
            replay_source=("data/x.csv.gz",),
            produced_at_utc=TS,
            producer_identity="audit",
        )

    assert manifest("a" * 64).to_payload() != manifest("b" * 64).to_payload()


def test_a6_a_legacy_replay_cannot_reach_the_governed_gate() -> None:
    with pytest.raises(ReplayClassificationError, match="LEGACY_REPLAY_NOT_ADMISSIBLE"):
        assert_governed_replay(path="replay_backtest", admission=None)
    with pytest.raises(ReplayClassificationError, match="ADMISSION_REQUIRED"):
        assert_governed_replay(path=GOVERNED, admission=None)


# -- A7 silent fallback -------------------------------------------------------


def test_a7_a_provider_without_identity_cannot_be_used() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA_BYTES,
        provider_id=None,
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        state_record=_state(),
    )
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert "PROVIDER_UNKNOWN" in verdict.reasons


# -- A8 lossy normalization ---------------------------------------------------


def test_a8_a_unit_can_require_and_reject_a_normalization_version() -> None:
    truth = DatasetTruth(
        dataset_ref="dataset-1",
        dataset_sha256=SHA_BYTES,
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref="replay-1",
        state_record=_state(),
    )
    unknown = evaluate_eligibility(
        truth=truth,
        requirement=_requirement(required_normalization_version="normalization-v1"),
    )
    assert "NORMALIZATION_VERSION_UNKNOWN" in unknown.reasons

    mismatched = evaluate_eligibility(
        truth=DatasetTruth(**{**truth.model_dump(), "normalization_version": "v2"}),
        requirement=_requirement(required_normalization_version="normalization-v1"),
    )
    assert "NORMALIZATION_VERSION_MISMATCH" in mismatched.reasons


def test_a8_declaration_only_units_cannot_claim_byte_identity() -> None:
    truth = DatasetTruth(dataset_ref="dataset-1")
    verdict = evaluate_eligibility(
        truth=truth,
        requirement=_requirement(
            required_byte_identity=ByteIdentityRequirement.BYTE_IDENTITY_REQUIRED,
            required_seal=SealRequirement.UNSEALED_ALLOWED,
            tolerance_constraints=("measurement_declaration_only",),
            required_provenance=False,
            required_replay_semantics=False,
        ),
    )
    assert "BYTE_IDENTITY_MISSING" in verdict.reasons
