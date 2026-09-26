"""Canonical EvidenceIdentityV1 materialization (CORE-CONVERGENCE-R2 SG-01).

Covers the producer/persistence seam that was missing: deterministic identity,
idempotent materialization, read-after-write through the canonical read-only
store, and refusal of invalid substrate or an unreadable/tampered store.
"""

from __future__ import annotations

import json
from decimal import Decimal

import pytest

from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    SampleBinding,
    build_samples_and_partition,
    parse_execution_fill,
)
from sigforge.application.evidence_identity_materialization import (
    EvidenceIdentityMaterializationError,
    EvidenceIdentityWriter,
    materialize_evidence_identity,
)
from sigforge.application.evidence_identity_store import EvidenceIdentityStore
from sigforge.contracts.canonical_sequence import build_canonical_sequence
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
)
from sigforge.contracts.research_run import (
    ResearchRun,
    SequenceRef,
    compute_research_run_id,
)

LOCK = "a" * 64
FILE_SHA = "b" * 64
UNIT = "RG-EVIDENCE-IDENTITY-UNIT"
HYPOTHESIS = "SEQ-DIR-3"
PRODUCTION_HYPOTHESIS = "H01"
ECONOMIC_UNIT_VERSION = "hg09-economic-unit-v1"
NO_COST = {"slippage": Decimal("0.10"), "funding": Decimal("0.05")}


def _dataset() -> DatasetIdentity:
    return DatasetIdentity(
        dataset_ref="binance-usdm-1h",
        lock_sha256=LOCK,
        files=(DatasetFileEntry(path="data/sol/klines_1h.csv", sha256=FILE_SHA, bytes=10),),
    )


def _mapping() -> HypothesisIdentity:
    return HypothesisIdentity.from_record(
        HypothesisMappingRecord(
            research_unit_ref=UNIT,
            lock_sha256=LOCK,
            research_hypothesis_ref=HYPOTHESIS,
            production_hypothesis_id=PRODUCTION_HYPOTHESIS,
            effective_version="v1",
        )
    )


def _run_and_sequence(*, closed: bool = True, count: int = 2):
    legs = []
    fills = []
    for index in range(1, count + 1):
        entry_id = f"e{index}"
        exit_id = f"x{index}"
        fills.append(
            parse_execution_fill(
                {
                    "fill_id": entry_id,
                    "symbol": "SOLUSDT",
                    "side": "buy",
                    "amount": "2",
                    "price": "100",
                    "filled_at": f"2026-01-{index:02d}T00:00:00Z",
                    "fee_usdt": "0.1",
                }
            )
        )
        if closed:
            fills.append(
                parse_execution_fill(
                    {
                        "fill_id": exit_id,
                        "symbol": "SOLUSDT",
                        "side": "sell",
                        "amount": "2",
                        "price": "105",
                        "filled_at": f"2026-01-{index:02d}T06:00:00Z",
                        "fee_usdt": "0.1",
                    }
                )
            )
        legs.append(
            FillLegSpec(
                entry_fill_ids=(entry_id,),
                exit_fill_ids=(exit_id,) if closed else (),
                **NO_COST,
            )
        )
    binding = SampleBinding(
        research_unit_ref=UNIT,
        lock_sha256=LOCK,
        dataset_identity_fingerprint=_dataset().dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_mapping().mapping_fingerprint,
        economic_unit_version=ECONOMIC_UNIT_VERSION,
    )
    samples, proof = build_samples_and_partition(
        fills=tuple(fills), legs=tuple(legs), binding=binding
    )
    run_id = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=LOCK,
        dataset_identity_fingerprint=_dataset().dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_mapping().mapping_fingerprint,
        economic_unit_version=ECONOMIC_UNIT_VERSION,
    )
    sequence = build_canonical_sequence(
        research_run_id=run_id, samples=samples, event_partition_proof=proof
    )
    run = ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=LOCK,
        dataset_identity=_dataset(),
        hypothesis_identity=_mapping(),
        economic_unit_version=ECONOMIC_UNIT_VERSION,
        sequence_ref=SequenceRef(
            sequence_id=sequence.sequence_id,
            sequence_fingerprint=sequence.sequence_fingerprint,
        ),
    )
    return run, sequence


def _materialize(tmp_path, *, closed: bool = True, traces: tuple[str, ...] = ("val-1",)):
    run, sequence = _run_and_sequence(closed=closed)
    writer = EvidenceIdentityWriter.from_root(tmp_path)
    return materialize_evidence_identity(
        run=run,
        sequence=sequence,
        evidence_type="DIRECTIONAL_TRADE_EDGE",
        horizon=6,
        writer=writer,
        validation_trace_ids=traces,
    )


def test_materialize_is_deterministic_idempotent_and_readable(tmp_path) -> None:
    first = _materialize(tmp_path)
    second = _materialize(tmp_path)

    assert first.identity_id == second.identity_id
    assert first.canonical_payload() == second.canonical_payload()

    store_path = tmp_path / "evidence_identities.jsonl"
    rows = [line for line in store_path.read_text(encoding="utf-8").splitlines() if line.strip()]
    assert len(rows) == 1, "re-materializing the same identity must not append a second row"
    row = json.loads(rows[0])
    assert row["kind"] == "evidence_identity"
    assert row["version"] == 1
    assert row["identity_id"] == first.identity_id

    assert EvidenceIdentityStore(store_path).find_by_id(first.identity_id) == first


def test_identity_is_derived_from_substrate_and_not_invented(tmp_path) -> None:
    identity = _materialize(tmp_path)
    run, sequence = _run_and_sequence()

    assert identity.research_run_id == run.research_run_id
    assert identity.run_fingerprint == run.run_fingerprint
    assert identity.sequence_id == sequence.sequence_id
    assert identity.research_unit_ref == UNIT
    assert identity.lock_sha256 == LOCK
    assert identity.dataset_identity_fingerprint == _dataset().dataset_identity_fingerprint
    assert identity.hypothesis_identity_fingerprint == _mapping().mapping_fingerprint
    assert identity.production_hypothesis_id == PRODUCTION_HYPOTHESIS
    assert identity.economic_unit_version == ECONOMIC_UNIT_VERSION
    assert identity.sample_n == 2
    assert identity.evidence_type == "DIRECTIONAL_TRADE_EDGE"
    assert identity.horizon == 6
    assert identity.validation_trace_ids == ("val-1",)
    # candidate-free by construction: no candidate/qualification/certification inputs exist
    payload = identity.canonical_payload()
    for forbidden in ("candidate_id", "qualification_result_ref", "certification", "authority_id"):
        assert forbidden not in payload


def test_validation_traces_are_identity_bearing(tmp_path) -> None:
    first = _materialize(tmp_path, traces=("val-1",))
    other = EvidenceIdentityWriter.from_root(tmp_path / "other")
    run, sequence = _run_and_sequence()
    second = materialize_evidence_identity(
        run=run,
        sequence=sequence,
        evidence_type="DIRECTIONAL_TRADE_EDGE",
        horizon=6,
        writer=other,
        validation_trace_ids=("val-1", "val-2"),
    )
    assert first.identity_id != second.identity_id


def test_unbound_substrate_is_rejected(tmp_path) -> None:
    run, _ = _run_and_sequence()
    _, foreign_sequence = _run_and_sequence(count=3)

    with pytest.raises(EvidenceIdentityMaterializationError) as exc:
        materialize_evidence_identity(
            run=run,
            sequence=foreign_sequence,
            evidence_type="DIRECTIONAL_TRADE_EDGE",
            horizon=6,
            writer=EvidenceIdentityWriter.from_root(tmp_path),
        )
    assert "EVIDENCE_SUBSTRATE_INVALID" in str(exc.value)
    assert not (tmp_path / "evidence_identities.jsonl").exists()


def test_sequence_without_complete_samples_is_rejected(tmp_path) -> None:
    with pytest.raises(EvidenceIdentityMaterializationError) as exc:
        _materialize(tmp_path, closed=False)
    assert "EVIDENCE_SUBSTRATE_INVALID" in str(exc.value)
    assert not (tmp_path / "evidence_identities.jsonl").exists()


def test_non_canonical_object_is_refused(tmp_path) -> None:
    writer = EvidenceIdentityWriter.from_root(tmp_path)
    with pytest.raises(EvidenceIdentityMaterializationError, match="NON_CANONICAL"):
        writer.write({"identity_id": "0" * 64})  # type: ignore[arg-type]


def test_duplicate_rows_are_refused_instead_of_appended(tmp_path) -> None:
    identity = _materialize(tmp_path)
    store_path = tmp_path / "evidence_identities.jsonl"
    single = store_path.read_text(encoding="utf-8")
    store_path.write_text(single + single, encoding="utf-8")

    with pytest.raises(EvidenceIdentityMaterializationError) as exc:
        EvidenceIdentityWriter.from_root(tmp_path).write(identity)
    assert "EVIDENCE_IDENTITY_AMBIGUOUS" in str(exc.value)


def test_tampered_row_refuses_append(tmp_path) -> None:
    identity = _materialize(tmp_path)
    store_path = tmp_path / "evidence_identities.jsonl"
    row = json.loads(store_path.read_text(encoding="utf-8").strip())
    row["identity_id"] = "0" * 64
    store_path.write_text(json.dumps(row) + "\n", encoding="utf-8")

    with pytest.raises(EvidenceIdentityMaterializationError) as exc:
        EvidenceIdentityWriter.from_root(tmp_path).write(identity)
    assert "EVIDENCE_IDENTITY_TAMPERED" in str(exc.value)


def test_malformed_row_refuses_append(tmp_path) -> None:
    identity = _materialize(tmp_path)
    store_path = tmp_path / "evidence_identities.jsonl"
    store_path.write_text(
        '{"kind":"evidence_identity","version":1,"identity_id":"'
        + "0" * 64
        + '","identity":{}}\n',
        encoding="utf-8",
    )

    with pytest.raises(EvidenceIdentityMaterializationError) as exc:
        EvidenceIdentityWriter.from_root(tmp_path).write(identity)
    assert "EVIDENCE_IDENTITY_STORE_CORRUPT" in str(exc.value)
