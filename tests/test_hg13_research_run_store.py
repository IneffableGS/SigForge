"""HG-13 ResearchRun / CanonicalSequence persistence tests (C3).

Proves the substrate is append-only, canonical-only and that BLOCK can never
become a consumable canonical sequence.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from sigforge.application.research_run_store import (
    BLOCK_KIND,
    RUN_KIND,
    ResearchRunStore,
    ResearchRunStoreError,
    verify_run_binding,
)
from sigforge.contracts.canonical_sequence import (
    EventPartitionProof,
    build_canonical_sequence,
)
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
)
from sigforge.contracts.lifecycle_identity import LifecycleIdentity
from sigforge.contracts.research_run import (
    ResearchRun,
    SequenceRef,
    compute_research_run_id,
)

H1 = "a" * 64
H2 = "b" * 64
H3 = "c" * 64
UNIT = "RG-HG13-STORE-UNIT"
UNIT_VERSION = "hg09-economic-unit-v1"


def _event(*, role: str, ts: str, component: str, price: str) -> EconomicExecutionEvent:
    return EconomicExecutionEvent(
        event_role=role,
        provenance="REAL_EXCHANGE_FILL",
        event_ts=ts,
        price_vwap=Decimal(price),
        qty=Decimal("2"),
        components=(component,),
        source_ref={"fill_id": component},
    )


def _sample(*, index: int = 0) -> EconomicSample:
    entry_component = f"fill-entry-{index}"
    exit_component = f"fill-exit-{index}"
    return EconomicSample(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity_fingerprint=H2,
        hypothesis_identity_fingerprint=H3,
        economic_unit_version=UNIT_VERSION,
        lifecycle_identity=LifecycleIdentity(
            lifecycle_grouping_rule_ref="position-lifecycle-v1",
            symbol="SOLUSDT",
            side="long",
            entry_components=(entry_component,),
            exit_components=(exit_component,),
        ),
        entry_event=_event(
            role="ENTRY",
            ts=f"2026-01-0{index + 1}T00:00:00.000000Z",
            component=entry_component,
            price="100",
        ),
        exit_event=_event(
            role="EXIT",
            ts=f"2026-01-0{index + 1}T06:00:00.000000Z",
            component=exit_component,
            price="105",
        ),
        entry_notional=Decimal("200"),
        gross_pnl=Decimal("10"),
        fee=Decimal("0.2"),
        slippage=Decimal("0.1"),
        funding=Decimal("0.05"),
        net_pnl=Decimal("9.65"),
        net_bps=Decimal("482.5"),
        state="COMPLETE",
    )


def _run_id() -> str:
    return compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity_fingerprint=_dataset().dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_mapping().mapping_fingerprint,
        economic_unit_version=UNIT_VERSION,
    )


def _sequence(*, sample_count: int = 1):
    samples = [_sample(index=i) for i in range(sample_count)]
    return build_canonical_sequence(
        research_run_id=_run_id(),
        samples=samples,
        event_partition_proof=EventPartitionProof(
            total_source_events=2 * sample_count,
            consumed_events=2 * sample_count,
            excluded_events=0,
        ),
    )


def _dataset() -> DatasetIdentity:
    return DatasetIdentity(
        dataset_ref="binance-usdm-1h",
        lock_sha256=H1,
        files=(DatasetFileEntry(path="data/sol/klines_1h.csv", sha256=H2, bytes=10),),
    )


def _mapping() -> HypothesisIdentity:
    return HypothesisIdentity.from_record(
        HypothesisMappingRecord(
            research_unit_ref=UNIT,
            lock_sha256=H1,
            research_hypothesis_ref="SEQ-DIR-3",
            production_hypothesis_id="H01",
            effective_version="v1",
        )
    )


def _run(*, sequence, produced_at: str = "", producer: str = "hg13-store-test") -> ResearchRun:
    return ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity=_dataset(),
        hypothesis_identity=_mapping(),
        economic_unit_version=UNIT_VERSION,
        sequence_ref=SequenceRef(
            sequence_id=sequence.sequence_id,
            sequence_fingerprint=sequence.sequence_fingerprint,
        ),
        produced_at_utc=produced_at,
        producer_identity=producer,
    )


# ---------------------------------------------------------------------------
# round trip
# ---------------------------------------------------------------------------


def test_save_then_find_round_trip(tmp_path) -> None:
    sequence = _sequence()
    run = _run(sequence=sequence)
    store = ResearchRunStore.from_root(tmp_path)

    path = store.save_run(run, sequence)
    assert path.exists()
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["kind"] == RUN_KIND

    loaded_run = store.find_run(run.research_run_id)
    loaded_sequence = store.load_sequence(sequence.sequence_id)
    assert loaded_run.research_run_id == run.research_run_id
    assert loaded_run.run_fingerprint == run.run_fingerprint
    assert loaded_sequence.sequence_id == sequence.sequence_id
    assert loaded_sequence.complete_count == 1


def test_save_is_idempotent_and_append_only(tmp_path) -> None:
    sequence = _sequence()
    run = _run(sequence=sequence)
    store = ResearchRunStore.from_root(tmp_path)
    first = store.save_run(run, sequence)
    again = store.save_run(run, sequence)
    assert first == again

    # same run id but different sequence payload -> refused (never overwritten)
    other_sequence = _sequence(sample_count=2)
    other_run = _run(sequence=other_sequence)
    assert other_run.research_run_id == run.research_run_id
    with pytest.raises(FileExistsError):
        store.save_run(other_run, other_sequence)


def test_metadata_only_difference_is_same_run_and_idempotent(tmp_path) -> None:
    sequence = _sequence()
    store = ResearchRunStore.from_root(tmp_path)
    first = store.save_run(_run(sequence=sequence, produced_at="", producer="a"), sequence)
    # identical identity inputs + identical sequence -> same run_fingerprint,
    # so the second write is idempotent even though the metadata differs
    # (metadata is explicitly not identity-bearing).
    again = store.save_run(
        _run(sequence=sequence, produced_at="2026-09-19T00:00:00.000000Z", producer="b"),
        sequence,
    )
    assert again == first
    assert again.exists()
    # and the stored artifact keeps the first metadata (append-only, no rewrite)
    assert store.find_run(_run_id()).producer_identity == "a"


# ---------------------------------------------------------------------------
# BLOCK semantics
# ---------------------------------------------------------------------------


def test_blocked_sequence_can_never_be_saved_as_canonical(tmp_path) -> None:
    sample = _sample()
    blocked = build_canonical_sequence(
        research_run_id=_run_id(),
        samples=[sample, sample],
        event_partition_proof=EventPartitionProof(
            total_source_events=4, consumed_events=4, excluded_events=0
        ),
    )
    assert blocked.blocked is True
    store = ResearchRunStore.from_root(tmp_path)
    run = ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity=_dataset(),
        hypothesis_identity=_mapping(),
        economic_unit_version=UNIT_VERSION,
        sequence_ref=SequenceRef(
            sequence_id=blocked.sequence_id, sequence_fingerprint=blocked.sequence_fingerprint
        ),
    )
    with pytest.raises(ResearchRunStoreError) as exc:
        store.save_run(run, blocked)
    assert "BLOCKED_SEQUENCE_IS_NOT_CANONICAL" in str(exc.value)
    assert store.files() == []


def test_block_record_is_non_canonical_and_invisible_to_the_loader(tmp_path) -> None:
    sample = _sample()
    blocked = build_canonical_sequence(
        research_run_id=_run_id(),
        samples=[sample, sample],
        event_partition_proof=EventPartitionProof(
            total_source_events=4, consumed_events=4, excluded_events=0
        ),
    )
    store = ResearchRunStore.from_root(tmp_path)
    path = store.save_block_record(blocked)
    doc = json.loads(path.read_text(encoding="utf-8"))
    assert doc["kind"] == BLOCK_KIND
    assert doc["non_authoritative"] is True

    # the canonical loader ignores block records entirely
    with pytest.raises(ResearchRunStoreError) as exc:
        store.load_sequence(blocked.sequence_id)
    assert "SEQUENCE_NOT_FOUND" in str(exc.value)
    assert store._load_pair(path) is None  # type: ignore[attr-defined]


def test_save_block_record_rejects_non_blocked_sequences(tmp_path) -> None:
    sequence = _sequence()
    store = ResearchRunStore.from_root(tmp_path)
    with pytest.raises(ResearchRunStoreError):
        store.save_block_record(sequence)


# ---------------------------------------------------------------------------
# binding + canonical-only parsing
# ---------------------------------------------------------------------------


def test_run_sequence_binding_is_recomputed_not_trusted(tmp_path) -> None:
    sequence = _sequence()
    run = _run(sequence=sequence)
    ok, reasons = verify_run_binding(run, sequence)
    assert ok and not reasons

    mismatched = ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity=_dataset(),
        hypothesis_identity=_mapping(),
        economic_unit_version=UNIT_VERSION,
        sequence_ref=SequenceRef(sequence_id=H2, sequence_fingerprint=H2),
    )
    ok, reasons = verify_run_binding(mismatched, sequence)
    assert not ok and "SEQUENCE_ID_MISMATCH" in reasons


def test_foreign_artifacts_are_invisible(tmp_path) -> None:
    (tmp_path / "foreign.json").write_text(
        json.dumps({"kind": "something_else", "value": 1}), encoding="utf-8"
    )
    (tmp_path / "garbage.json").write_text("{not json", encoding="utf-8")
    store = ResearchRunStore.from_root(tmp_path)
    with pytest.raises(ResearchRunStoreError) as exc:
        store.find_run(H1)
    assert "RESEARCH_RUN_NOT_FOUND" in str(exc.value)
    with pytest.raises(ResearchRunStoreError):
        store.load_sequence(H1)


def test_empty_store_root_is_rejected() -> None:
    with pytest.raises(ResearchRunStoreError):
        ResearchRunStore([])


def test_missing_reference_is_rejected(tmp_path) -> None:
    store = ResearchRunStore.from_root(tmp_path)
    with pytest.raises(ResearchRunStoreError):
        store.find_run("")
    with pytest.raises(ResearchRunStoreError):
        store.load_sequence("")
