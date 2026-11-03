"""Focused slice: governance gates without Human Decision.

Static fixtures only. No network, no H03 LOCK, no real evidence claim.
Covers: Q-03 absent requirement, closed-candle unproven, missing replay
binding, canonical entry rejects missing replay manifest, multiplicity
single-test NOT_REQUIRED vs two-test BLOCKED, missing evidence fail-closed.
"""
from __future__ import annotations

from decimal import Decimal

import pytest

from sigforge.application.dataset_manifest import build_dataset_identity
from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    RealFill,
    parse_execution_fill,
)
from sigforge.application.hg13_research_run_builder import (
    ResearchRunRequest,
    ResearchRunRequestError,
    build_canonical_research_run,
)
from sigforge.application.dataset_state import build_day_state_record
from sigforge.application.research_eligibility import (
    REASON_CLOSED_CANDLES_UNPROVEN,
    REASON_REPLAY_BINDING_MISSING,
    REASON_REQUIREMENT_MISSING,
    evaluate_eligibility,
    produce_admission,
)
from sigforge.application.multiplicity_governance import evaluate_multiplicity
from sigforge.application.research_evidence_qualification import (
    ResearchEvidenceQualificationError,
    verify_research_evidence_for_qualification,
)
from sigforge.application.research_evidence_store import ResearchEvidenceStore
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.contracts.hypothesis_identity import HypothesisMappingRecord
from sigforge.contracts.dataset_truth import DatasetTruth
from sigforge.contracts.research_eligibility import EligibilityStatus
from sigforge.contracts.research_data_requirement import ResearchRequirement

H1 = "a" * 64
UNIT = "RG-GATES-SLICE"
HYP = "SEQ-DIR-3"
PROD = "H01"
TS = "2026-09-27T00:00:00.000000Z"
DATASET_REF = "binance-usdm-1h"
REPLAY_REF = "binance-usdm-1h-replay"
REQ_ID = "req-1"
SHA = "a" * 64
NO_COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))


def _state():
    return build_day_state_record(
        dataset_ref="dataset-1",
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="gates-slice",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )


def _truth(**overrides) -> DatasetTruth:
    kwargs = dict(
        dataset_ref="dataset-1",
        dataset_sha256=SHA,
        dataset_identity_fingerprint="c" * 64,
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref=REPLAY_REF,
        state_record=_state(),
    )
    kwargs.update(overrides)
    return DatasetTruth(**kwargs)


def _requirement(**overrides) -> ResearchRequirement:
    base = dict(
        requirement_id=REQ_ID,
        research_unit_ref=UNIT,
        required_provider="binance-ws",
    )
    base.update(overrides)
    return ResearchRequirement(**base)


def test_absent_requirement_is_ineligible_q03() -> None:
    verdict = evaluate_eligibility(truth=_truth(), requirement=None)
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert REASON_REQUIREMENT_MISSING in verdict.reasons
    assert verdict.admitted is False


def test_closed_candle_unproven_is_ineligible() -> None:
    truth = _truth(closed_candle_policy=None)
    requirement = _requirement(required_closed_candles=True)
    verdict = evaluate_eligibility(truth=truth, requirement=requirement)
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert REASON_CLOSED_CANDLES_UNPROVEN in verdict.reasons


def test_missing_replay_binding_is_ineligible() -> None:
    truth = _truth(replay_binding_ref=None)
    verdict = evaluate_eligibility(truth=truth, requirement=_requirement())
    assert verdict.status is EligibilityStatus.INELIGIBLE
    assert REASON_REPLAY_BINDING_MISSING in verdict.reasons


def _fill(fill_id: str, *, side: str = "buy", ts: str, price: str = "100") -> RealFill:
    return parse_execution_fill(
        {
            "fill_id": fill_id,
            "symbol": "SOLUSDT",
            "side": side,
            "amount": "2",
            "price": price,
            "filled_at": ts,
            "fee_usdt": "0.1",
        }
    )


def _materialize_dataset(root) -> None:
    path = root / "data" / "sol" / "klines_1h.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("ts,close\n1,100\n", encoding="utf-8")


def _mapping_store(tmp_path) -> HypothesisMappingStore:
    store = HypothesisMappingStore.from_root(tmp_path / "registries")
    store.register(
        HypothesisMappingRecord(
            research_unit_ref=UNIT,
            lock_sha256=H1,
            research_hypothesis_ref=HYP,
            production_hypothesis_id=PROD,
            effective_version="v1",
        )
    )
    return store


def _request(**kw) -> ResearchRunRequest:
    base = dict(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_ref=DATASET_REF,
        dataset_files=("data/sol/klines_1h.csv",),
        research_hypothesis_ref=HYP,
        production_hypothesis_id=PROD,
        fills=(
            _fill("e1", ts="2026-01-01T00:00:00Z"),
            _fill("x1", side="sell", ts="2026-01-01T06:00:00Z", price="105"),
        ),
        legs=(FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST),),
        produced_at_utc="2026-09-19T00:00:00Z",
        producer_identity="gates-slice",
    )
    base.update(kw)
    return ResearchRunRequest(**base)


def test_canonical_entry_rejects_missing_replay_manifest(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    identity = build_dataset_identity(
        dataset_ref=DATASET_REF,
        files=("data/sol/klines_1h.csv",),
        lock_sha256=H1,
        root=tmp_path,
    )
    state = build_day_state_record(
        dataset_ref=DATASET_REF,
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="gates-slice",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )
    truth = DatasetTruth(
        dataset_ref=DATASET_REF,
        dataset_sha256=identity.dataset_sha256,
        dataset_identity_fingerprint=identity.dataset_identity_fingerprint,
        provider_id="binance-ws",
        acquisition_manifest_ref="acq-1",
        replay_binding_ref=REPLAY_REF,
        state_record=state,
    )
    requirement = _requirement()
    admission = produce_admission(
        truth=truth,
        requirement=requirement,
        produced_at_utc=TS,
        producer_identity="gates-slice",
        replay_manifest_ref=REPLAY_REF,
    )
    assert admission.admitted
    with pytest.raises(ResearchRunRequestError, match="REPLAY_MANIFEST_INVALID"):
        build_canonical_research_run(
            _request(),
            admission=admission,
            mapping_store=_mapping_store(tmp_path),
            requirement=requirement,
            replay_manifest=None,
            dataset_root=tmp_path,
        )


def test_multiplicity_single_test_needs_no_correction() -> None:
    gov = evaluate_multiplicity(tests_conducted=1, enumerated_attempt_count=1)
    assert gov.correction_required is False
    assert gov.status == "NOT_REQUIRED"


def test_multiplicity_two_tests_without_method_is_blocked() -> None:
    gov = evaluate_multiplicity(tests_conducted=2, enumerated_attempt_count=1)
    assert gov.correction_required is True
    assert gov.status == "BLOCKED"


def test_missing_evidence_fails_closed(tmp_path) -> None:
    store = ResearchEvidenceStore.from_root(tmp_path / "evidence")
    with pytest.raises(
        ResearchEvidenceQualificationError, match="RESEARCH_EVIDENCE_UNRESOLVED"
    ):
        verify_research_evidence_for_qualification(
            "0" * 64,
            evidence_store=store,
        )
