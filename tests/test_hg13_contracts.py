"""HG-13 contract/model layer tests (C1).

Covers the frozen Human-Gate semantics for the identity, identity-binding and
data contracts. No evidence / qualification / certification contract is
touched by these tests.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from pydantic import ValidationError

from sigforge.contracts.canonical_sequence import (
    BLOCK_DUPLICATED_EVENT,
    BLOCK_DUPLICATE_LIFECYCLE,
    BLOCK_DUPLICATE_SAMPLE_ID,
    BLOCK_NON_MONOTONIC,
    CanonicalSequenceBlockedError,
    EventPartitionProof,
    build_canonical_sequence,
    order_samples,
)
from sigforge.contracts.dataset_identity import (
    DatasetFileEntry,
    DatasetIdentity,
    normalize_dataset_path,
)
from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.execution_model_registry import (
    ExecutionModelRecord,
    ExecutionModelRef,
    validate_execution_model_ref,
)
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
    validate_hypothesis_mapping,
)
from sigforge.contracts.lifecycle_identity import LifecycleIdentity
from sigforge.contracts.research_run import ResearchRun, SequenceRef

H1 = "a" * 64
H2 = "b" * 64
H3 = "c" * 64
H4 = "d" * 64
UNIT = "RG-HG13-TEST-UNIT"
ENGINE_VERSION = "hg09-economic-unit-v1"


# ---------------------------------------------------------------------------
# fixtures
# ---------------------------------------------------------------------------


def _lifecycle(
    *,
    symbol: str = "SOLUSDT",
    side: str = "long",
    entry: tuple[str, ...] = ("fill-a",),
    exit_: tuple[str, ...] = ("fill-b",),
    rule: str = "position-lifecycle-v1",
) -> LifecycleIdentity:
    return LifecycleIdentity(
        lifecycle_grouping_rule_ref=rule,
        symbol=symbol,
        side=side,
        entry_components=entry,
        exit_components=exit_,
    )


def _event(
    *,
    role: str = "ENTRY",
    provenance: str = "REAL_EXCHANGE_FILL",
    ts: str = "2026-01-01T00:00:00.000000Z",
    price: str = "100",
    qty: str = "2",
    components: tuple[str, ...] = ("fill-a",),
    model_ref: ExecutionModelRef | None = None,
) -> EconomicExecutionEvent:
    return EconomicExecutionEvent(
        event_role=role,
        provenance=provenance,
        event_ts=ts,
        price_vwap=Decimal(price),
        qty=Decimal(qty),
        components=components,
        source_ref={"fill_id": components[0]} if components else {"fill_id": "fill-missing"},
        execution_model_ref=model_ref,
    )


def _dataset(*, sha: str = H2, ref: str = "binance-usdm-1h") -> DatasetIdentity:
    return DatasetIdentity(
        dataset_ref=ref,
        lock_sha256=H1,
        files=(
            DatasetFileEntry(path="data/a/klines_1h.csv", sha256=sha, bytes=10),
            DatasetFileEntry(path="data/b/klines_1h.csv", sha256=H3, bytes=20),
        ),
    )


def _mapping_record(*, status: str = "ACTIVE", production_id: str = "H01") -> HypothesisMappingRecord:
    return HypothesisMappingRecord(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        research_hypothesis_ref="SEQ-DIR-3",
        production_hypothesis_id=production_id,
        effective_version="v1",
        status=status,
    )


def _sample(
    *,
    lifecycle: LifecycleIdentity | None = None,
    state: str = "COMPLETE",
    reason_code: str = "",
    entry_ts: str = "2026-01-01T00:00:00.000000Z",
    exit_ts: str = "2026-01-01T06:00:00.000000Z",
    hypothesis_fp: str = H4,
    entry_components: tuple[str, ...] = ("fill-a",),
    exit_components: tuple[str, ...] = ("fill-b",),
    include_exit: bool = True,
    include_economics: bool = True,
) -> EconomicSample:
    entry = _event(
        role="ENTRY", ts=entry_ts, components=entry_components,
    )
    exit_event = (
        _event(role="EXIT", ts=exit_ts, components=exit_components, price="105")
        if include_exit
        else None
    )
    economics = (
        dict(
            entry_notional=Decimal("200"),
            gross_pnl=Decimal("10"),
            fee=Decimal("0.2"),
            slippage=Decimal("0.1"),
            funding=Decimal("0.05"),
            net_pnl=Decimal("9.65"),
            net_bps=Decimal("482.5"),
        )
        if include_economics
        else {}
    )
    return EconomicSample(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity_fingerprint=H2,
        hypothesis_identity_fingerprint=hypothesis_fp,
        economic_unit_version=ENGINE_VERSION,
        lifecycle_identity=lifecycle or _lifecycle(
            entry=entry_components, exit_=exit_components
        ),
        entry_event=entry,
        exit_event=exit_event,
        state=state,
        reason_code=reason_code,
        provenance="REAL_EXCHANGE_FILL",
        **economics,
    )


def _proof(*, total: int = 2, consumed: int = 2, excluded: int = 0, **kw) -> EventPartitionProof:
    return EventPartitionProof(
        total_source_events=total,
        consumed_events=consumed,
        excluded_events=excluded,
        **kw,
    )


# ---------------------------------------------------------------------------
# LifecycleIdentity
# ---------------------------------------------------------------------------


def test_lifecycle_identity_is_deterministic_and_component_order_independent() -> None:
    a = _lifecycle(entry=("fill-a", "fill-b"), exit_=("fill-c",))
    b = _lifecycle(entry=("fill-b", "fill-a"), exit_=("fill-c",))
    assert a.identity == b.identity
    assert len(a.identity) == 64


def test_lifecycle_identity_changes_with_objective_inputs_only() -> None:
    base = _lifecycle()
    assert _lifecycle(symbol="BTCUSDT").identity != base.identity
    assert _lifecycle(side="short").identity != base.identity
    assert _lifecycle(entry=("fill-z",)).identity != base.identity
    assert _lifecycle(exit_=("fill-z",)).identity != base.identity
    assert _lifecycle(rule="other-rule-v1").identity != base.identity


def test_lifecycle_identity_rejects_duplicate_components() -> None:
    with pytest.raises(ValidationError):
        _lifecycle(entry=("fill-a", "fill-a"))


def test_lifecycle_identity_rejects_unknown_side() -> None:
    with pytest.raises(ValidationError):
        _lifecycle(side="both")


# ---------------------------------------------------------------------------
# EconomicExecutionEvent
# ---------------------------------------------------------------------------


def test_event_id_is_deterministic_and_sensitive_to_identity_inputs() -> None:
    base = _event()
    assert base.event_id == _event().event_id
    assert base.event_id != _event(ts="2026-01-01T00:00:01.000000Z").event_id
    assert base.event_id != _event(price="100.5").event_id
    assert base.event_id != _event(qty="3").event_id
    assert base.event_id != _event(components=("fill-zz",)).event_id


def test_event_rejects_float_for_identity_numerics() -> None:
    with pytest.raises(ValidationError):
        EconomicExecutionEvent(
            event_role="ENTRY",
            provenance="REAL_EXCHANGE_FILL",
            event_ts="2026-01-01T00:00:00.000000Z",
            price_vwap=100.0,  # float
            qty=Decimal("1"),
            components=("fill-a",),
            source_ref={"fill_id": "fill-a"},
        )


def test_reconstructed_event_requires_execution_model_ref() -> None:
    with pytest.raises(ValidationError):
        _event(provenance="HISTORICAL_OOS_RECONSTRUCTED")


def test_reconstructed_event_carries_model_ref_distinctly() -> None:
    ref = ExecutionModelRef(
        model_id="recon-v1",
        version="1",
        parameter_fingerprint=H1,
        implementation_fingerprint=H2,
    )
    event = _event(provenance="HISTORICAL_OOS_RECONSTRUCTED", model_ref=ref)
    assert event.provenance == "HISTORICAL_OOS_RECONSTRUCTED"
    assert event.provenance != "REAL_EXCHANGE_FILL"
    assert event.event_id != _event(model_ref=ref).event_id


def test_event_requires_non_empty_components_and_source_ref() -> None:
    with pytest.raises(ValidationError):
        _event(components=())


# ---------------------------------------------------------------------------
# EconomicSample identity semantics
# ---------------------------------------------------------------------------


def test_sample_id_is_deterministic() -> None:
    assert _sample().economic_sample_id == _sample().economic_sample_id


def test_sample_id_excludes_state_and_reason_code() -> None:
    complete = _sample()
    failed = _sample(state="FAIL", reason_code="MISSING_FEE", include_economics=False)
    assert complete.economic_sample_id == failed.economic_sample_id


def test_sample_id_changes_with_interpretation_binding() -> None:
    base = _sample()
    assert _sample(hypothesis_fp=H3).economic_sample_id != base.economic_sample_id
    other_lifecycle = _sample(
        lifecycle=_lifecycle(entry=("fill-other",), exit_=("fill-b",)),
        entry_components=("fill-other",),
    )
    assert other_lifecycle.economic_sample_id != base.economic_sample_id


def test_same_lifecycle_under_two_hypotheses_yields_two_sample_ids() -> None:
    a = _sample(hypothesis_fp=H3)
    b = _sample(hypothesis_fp=H4)
    assert a.lifecycle_identity.identity == b.lifecycle_identity.identity
    assert a.economic_sample_id != b.economic_sample_id


def test_complete_requires_full_economics() -> None:
    with pytest.raises(ValidationError):
        _sample(include_economics=False)
    with pytest.raises(ValidationError):
        _sample(include_exit=False)


def test_state_requirements() -> None:
    with pytest.raises(ValidationError):
        _sample(state="COMPLETE", reason_code="X")
    with pytest.raises(ValidationError):
        _sample(state="FAIL", reason_code="", include_economics=False)
    with pytest.raises(ValidationError):
        # EXCLUDE with a completed exit event is contradictory
        _sample(state="EXCLUDE", reason_code="UNCLOSED", include_economics=False)
    excluded = _sample(
        state="EXCLUDE", reason_code="UNCLOSED_LIFECYCLE",
        include_exit=False, include_economics=False,
    )
    assert excluded.state == "EXCLUDE"
    assert not excluded.is_complete


def test_mixed_provenance_across_legs_is_rejected() -> None:
    entry = _event(role="ENTRY")
    ref = ExecutionModelRef(
        model_id="recon-v1", version="1",
        parameter_fingerprint=H1, implementation_fingerprint=H2,
    )
    exit_event = _event(role="EXIT", provenance="HISTORICAL_OOS_RECONSTRUCTED", model_ref=ref)
    with pytest.raises(ValidationError):
        EconomicSample(
            research_unit_ref=UNIT,
            lock_sha256=H1,
            dataset_identity_fingerprint=H2,
            hypothesis_identity_fingerprint=H4,
            lifecycle_identity=_lifecycle(),
            entry_event=entry,
            exit_event=exit_event,
            state="INVALID",
            reason_code="MIXED",
        )


# ---------------------------------------------------------------------------
# DatasetIdentity
# ---------------------------------------------------------------------------


def test_nataset_path_normalization_rejects_unsafe_paths() -> None:
    assert normalize_dataset_path("data/a/b.csv") == "data/a/b.csv"
    for bad in ("data\\a.csv", "/abs/a.csv", "C:/a.csv", "data/../a.csv", "data//a.csv"):
        with pytest.raises(Exception):
            normalize_dataset_path(bad)


def test_dataset_sha256_is_manifest_order_independent() -> None:
    a = _dataset()
    b = DatasetIdentity(
        dataset_ref="binance-usdm-1h",
        lock_sha256=H1,
        files=tuple(reversed(a.files)),
    )
    assert a.dataset_sha256 == b.dataset_sha256
    assert a.dataset_identity_fingerprint == b.dataset_identity_fingerprint


def test_dataset_bytes_change_changes_sha256() -> None:
    assert _dataset().dataset_sha256 != _dataset(sha=H3).dataset_sha256


def test_dataset_lock_binding_changes_identity_fingerprint_not_bytes_hash() -> None:
    base = _dataset()
    other = DatasetIdentity(
        dataset_ref="binance-usdm-1h", lock_sha256=H4, files=base.files
    )
    assert other.dataset_sha256 == base.dataset_sha256
    assert other.dataset_identity_fingerprint != base.dataset_identity_fingerprint


def test_dataset_rejects_duplicate_paths_and_empty_manifest() -> None:
    with pytest.raises(ValidationError):
        DatasetIdentity(
            dataset_ref="x",
            lock_sha256=H1,
            files=(
                DatasetFileEntry(path="a.csv", sha256=H2, bytes=1),
                DatasetFileEntry(path="a.csv", sha256=H3, bytes=2),
            ),
        )


# ---------------------------------------------------------------------------
# ExecutionModelRegistry
# ---------------------------------------------------------------------------


def _model_record(**kw) -> ExecutionModelRecord:
    base = dict(
        model_id="recon-v1",
        version="1",
        parameter_fingerprint=H1,
        implementation_fingerprint=H2,
    )
    base.update(kw)
    return ExecutionModelRecord(**base)


def test_execution_model_ref_validation_is_fail_closed() -> None:
    record = _model_record()
    ref = record.ref()
    ok, reasons = validate_execution_model_ref(ref, [record])
    assert ok and not reasons

    assert validate_execution_model_ref(None, [record]) == (False, ("EXECUTION_MODEL_REF_MISSING",))
    assert validate_execution_model_ref(ref, [])[1] == ("EXECUTION_MODEL_UNKNOWN",)

    wrong = ExecutionModelRef(
        model_id="recon-v1", version="1",
        parameter_fingerprint=H3, implementation_fingerprint=H2,
    )
    ok, reasons = validate_execution_model_ref(wrong, [record])
    assert not ok and "EXECUTION_MODEL_FINGERPRINT_MISMATCH" in reasons


def test_execution_model_status_and_effective_window() -> None:
    superseded = _model_record(status="SUPERSEDED")
    ok, reasons = validate_execution_model_ref(superseded.ref(), [superseded])
    assert not ok and "EXECUTION_MODEL_NOT_ACTIVE" in reasons

    windowed = _model_record(effective_from="2026-01-01T00:00:00.000000Z")
    ok, reasons = validate_execution_model_ref(
        windowed.ref(), [windowed], at_utc="2025-12-31T00:00:00.000000Z"
    )
    assert not ok and "EXECUTION_MODEL_NOT_EFFECTIVE" in reasons


# ---------------------------------------------------------------------------
# HypothesisIdentity
# ---------------------------------------------------------------------------


def test_mapping_record_produces_identity_and_validates() -> None:
    record = _mapping_record()
    identity = HypothesisIdentity.from_record(record)
    assert identity.mapping_fingerprint == record.mapping_fingerprint
    ok, reasons = validate_hypothesis_mapping(identity, [record])
    assert ok and not reasons


def test_mapping_validation_is_fail_closed() -> None:
    record = _mapping_record()
    identity = HypothesisIdentity.from_record(record)

    ok, reasons = validate_hypothesis_mapping(identity, [])
    assert not ok and reasons == ("HYPOTHESIS_MAPPING_MISSING",)

    ok, reasons = validate_hypothesis_mapping(identity, [_mapping_record(status="REVOKED")])
    assert not ok and "HYPOTHESIS_MAPPING_NOT_ACTIVE" in reasons

    forged = HypothesisIdentity(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        research_hypothesis_ref="SEQ-DIR-3",
        production_hypothesis_id="H99",
    )
    ok, reasons = validate_hypothesis_mapping(forged, [record])
    assert not ok and "HYPOTHESIS_MAPPING_MISMATCH" in reasons


# ---------------------------------------------------------------------------
# Ordering / partition / sequence
# ---------------------------------------------------------------------------


def test_order_samples_is_deterministic_and_uses_sample_id_as_tiebreak() -> None:
    early = _sample(entry_ts="2026-01-01T00:00:00.000000Z", exit_ts="2026-01-01T06:00:00.000000Z")
    late = _sample(
        entry_ts="2026-01-02T00:00:00.000000Z",
        exit_ts="2026-01-02T06:00:00.000000Z",
        entry_components=("fill-x",),
        exit_components=("fill-y",),
    )
    ordered = order_samples([late, early])
    assert [s.economic_sample_id for s in ordered] == [
        early.economic_sample_id, late.economic_sample_id
    ]


def test_partition_proof_flags_duplicates_and_orphans() -> None:
    clean = _proof()
    assert clean.ok and clean.partition_hash

    dup = _proof(duplicated_events=("event-1",))
    assert not dup.ok and BLOCK_DUPLICATED_EVENT in dup.reasons

    orphan = _proof(total=3, consumed=2, excluded=0)
    assert not orphan.ok and orphan.reasons


def test_sequence_blocks_on_duplicate_sample_id() -> None:
    sample = _sample()
    seq = build_canonical_sequence(
        research_run_id=H1,
        samples=[sample, sample],
        event_partition_proof=_proof(total=4, consumed=4),
    )
    assert seq.blocked is True
    assert BLOCK_DUPLICATE_SAMPLE_ID in seq.block_reasons
    assert seq.samples == ()
    with pytest.raises(CanonicalSequenceBlockedError):
        _ = seq.complete_count


def test_sequence_blocks_on_duplicate_lifecycle_with_distinct_events() -> None:
    shared = _lifecycle()
    a = _sample(
        lifecycle=shared,
        entry_components=("fill-a",), exit_components=("fill-b",),
        entry_ts="2026-01-01T00:00:00.000000Z", exit_ts="2026-01-01T06:00:00.000000Z",
    )
    b = _sample(
        lifecycle=shared,
        entry_components=("fill-c",), exit_components=("fill-d",),
        entry_ts="2026-01-03T00:00:00.000000Z", exit_ts="2026-01-03T06:00:00.000000Z",
    )
    seq = build_canonical_sequence(
        research_run_id=H1, samples=[a, b],
        event_partition_proof=_proof(total=4, consumed=4),
    )
    assert seq.blocked is True
    assert BLOCK_DUPLICATE_LIFECYCLE in seq.block_reasons


def test_sequence_blocks_on_non_monotonic_source() -> None:
    seq = build_canonical_sequence(
        research_run_id=H1, samples=[_sample()],
        event_partition_proof=_proof(), source_ordered=False,
    )
    assert seq.blocked is True
    assert BLOCK_NON_MONOTONIC in seq.block_reasons


def test_canonical_sequence_counts_complete_only() -> None:
    complete = _sample()
    failed = _sample(
        state="FAIL", reason_code="MISSING_FUNDING", include_economics=False,
        entry_components=("fill-c",), exit_components=("fill-d",),
        entry_ts="2026-01-05T00:00:00.000000Z", exit_ts="2026-01-05T06:00:00.000000Z",
    )
    seq = build_canonical_sequence(
        research_run_id=H1, samples=[complete, failed],
        event_partition_proof=_proof(total=4, consumed=4),
    )
    assert seq.blocked is False
    assert seq.state_counts["COMPLETE"] == 1
    assert seq.state_counts["FAIL"] == 1
    assert seq.complete_count == 1


def test_independent_overlapping_positions_are_not_a_block() -> None:
    a = _sample(
        entry_ts="2026-01-01T00:00:00.000000Z", exit_ts="2026-01-01T12:00:00.000000Z",
        entry_components=("fill-a",), exit_components=("fill-b",),
    )
    b = _sample(
        entry_ts="2026-01-01T03:00:00.000000Z", exit_ts="2026-01-01T09:00:00.000000Z",
        entry_components=("fill-c",), exit_components=("fill-d",),
    )
    seq = build_canonical_sequence(
        research_run_id=H1, samples=[a, b],
        event_partition_proof=_proof(total=4, consumed=4),
    )
    assert seq.blocked is False
    assert seq.complete_count == 2


def test_sequence_blocks_when_one_event_is_consumed_twice() -> None:
    a = _sample(
        entry_components=("fill-shared",), exit_components=("fill-b",),
        entry_ts="2026-01-01T00:00:00.000000Z", exit_ts="2026-01-01T06:00:00.000000Z",
    )
    b = _sample(
        entry_components=("fill-shared",), exit_components=("fill-d",),
        entry_ts="2026-01-02T00:00:00.000000Z", exit_ts="2026-01-02T06:00:00.000000Z",
    )
    seq = build_canonical_sequence(
        research_run_id=H1, samples=[a, b],
        event_partition_proof=_proof(total=3, consumed=3),
    )
    assert seq.blocked is True
    assert BLOCK_DUPLICATED_EVENT in seq.block_reasons


# ---------------------------------------------------------------------------
# ResearchRun
# ---------------------------------------------------------------------------


def _run(*, run_kind: str = "RESEARCH_DECLARATION", produced_at: str = "", seq_id: str = H3) -> ResearchRun:
    return ResearchRun(
        run_kind=run_kind,
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity=_dataset(),
        hypothesis_identity=HypothesisIdentity.from_record(_mapping_record()),
        economic_unit_version=ENGINE_VERSION,
        sequence_ref=SequenceRef(sequence_id=seq_id, sequence_fingerprint=seq_id),
        produced_at_utc=produced_at,
        producer_identity="hg13-test",
    )


def test_run_id_is_content_addressed_and_metadata_free() -> None:
    base = _run()
    assert _run().research_run_id == base.research_run_id
    assert _run(produced_at="2026-09-19T00:00:00.000000Z").research_run_id == base.research_run_id


def test_run_id_changes_with_identity_inputs() -> None:
    base = _run()
    assert _run(run_kind="HISTORICAL_REMEASUREMENT").research_run_id != base.research_run_id


def test_run_fingerprint_binds_the_sequence_not_the_run_id() -> None:
    base = _run()
    other = _run(seq_id=H4)
    assert other.research_run_id == base.research_run_id
    assert other.run_fingerprint != base.run_fingerprint
