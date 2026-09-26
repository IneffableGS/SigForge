"""L1 Dataset State contract tests (C-L1-02 / HG-L1-2 / Refinement R-12)."""

from __future__ import annotations

import pytest

from sigforge.application.l1_dataset_state import (
    BYTE_MISMATCH,
    MANIFEST_INVALID,
    DatasetStateError,
    DatasetStateStore,
    build_day_state_record,
)
from sigforge.contracts.l1_dataset_state import (
    IntegrityStatus,
    LifecycleState,
)

TS = "2026-09-27T00:00:00.000000Z"

_COVERAGE_GAPPED = {
    "overall": {"verdict": "FAIL"},
    "per_symbol": {
        "SOLUSDT": {
            "verdict": "FAIL",
            "problems": ["GAP_ABOVE_THRESHOLD:90000ms"],
        }
    },
}


def _record(**overrides):
    kwargs = dict(
        dataset_ref="dataset-1",
        expected_symbols=("SOLUSDT",),
        present_symbols=("SOLUSDT",),
        observed_at_utc=TS,
        producer_identity="test-producer",
        manifest_present=True,
        manifest_verified=True,
        byte_verification=True,
    )
    kwargs.update(overrides)
    return build_day_state_record(**kwargs)


def test_sealed_with_gap_and_valid_integrity_is_legal() -> None:
    record = _record(coverage_report=_COVERAGE_GAPPED)
    assert record.lifecycle is LifecycleState.SEALED
    assert record.qualifiers.gapped is True
    assert record.qualifiers.unsealed is False
    assert record.integrity is IntegrityStatus.VALID


def test_partial_gapped_unsealed_never_imply_invalid() -> None:
    record = _record(
        manifest_present=False,
        manifest_verified=None,
        byte_verification=None,
        expected_symbols=("SOLUSDT", "ETHUSDT"),
        present_symbols=("SOLUSDT",),
        coverage_report=_COVERAGE_GAPPED,
    )
    assert record.qualifiers.partial is True
    assert record.qualifiers.gapped is True
    assert record.qualifiers.unsealed is True
    assert record.integrity is IntegrityStatus.UNKNOWN
    assert "INVALID" not in record.reasons


def test_lifecycle_progression_from_evidence() -> None:
    assert _record(manifest_present=False, manifest_verified=None,
                   byte_verification=None, present_symbols=(),
                   ).lifecycle is LifecycleState.ACQUIRED
    assert _record(manifest_present=False, manifest_verified=None,
                   byte_verification=None,
                   ).lifecycle is LifecycleState.NORMALIZED
    assert _record(manifest_present=False, manifest_verified=None,
                   byte_verification=None,
                   coverage_report={"overall": {"verdict": "PASS"}},
                   ).lifecycle is LifecycleState.VALIDATED
    assert _record().lifecycle is LifecycleState.SEALED


def test_invalid_requires_a_real_integrity_failure() -> None:
    with pytest.raises(ValueError, match="INVALID requires"):
        _record(byte_verification=False).__class__(
            dataset_ref="dataset-1",
            lifecycle="SEALED",
            qualifiers={"unsealed": False},
            integrity="INVALID",
            reasons=("PARTIAL_SYMBOLS_MISSING",),
            observed_at_utc=TS,
            producer_identity="test-producer",
        )


def test_integrity_failures_produce_invalid_findings() -> None:
    byte = _record(byte_verification=False)
    assert byte.integrity is IntegrityStatus.INVALID
    assert BYTE_MISMATCH in byte.reasons

    manifest = _record(manifest_verified=False)
    assert manifest.integrity is IntegrityStatus.INVALID
    assert MANIFEST_INVALID in manifest.reasons


def test_sealed_and_unsealed_is_rejected_by_the_contract() -> None:
    from sigforge.contracts.l1_dataset_state import DatasetStateRecord

    with pytest.raises(ValueError, match="SEALED dataset cannot carry"):
        DatasetStateRecord(
            dataset_ref="dataset-1",
            lifecycle="SEALED",
            qualifiers={"unsealed": True},
            observed_at_utc=TS,
            producer_identity="test-producer",
        )


def test_identity_refs_may_only_reference_existing_namespaces() -> None:
    from sigforge.contracts.l1_dataset_state import DatasetStateRecord

    with pytest.raises(ValueError, match="not an existing identity namespace"):
        DatasetStateRecord(
            dataset_ref="dataset-1",
            lifecycle="ACQUIRED",
            qualifiers={"unsealed": True},
            identity_refs={"l1_dataset_truth_id": "a" * 64},
            observed_at_utc=TS,
            producer_identity="test-producer",
        )


def test_store_is_append_only_idempotent_and_forward_only(tmp_path) -> None:
    store = DatasetStateStore.from_root(tmp_path)
    acquired = _record(
        manifest_present=False,
        manifest_verified=None,
        byte_verification=None,
    )
    store.append(acquired)
    store.append(acquired)  # idempotent
    assert len(store.records_for("dataset-1")) == 1

    sealed = _record()
    store.append(sealed)
    assert len(store.records_for("dataset-1")) == 2
    assert store.latest_for("dataset-1").lifecycle is LifecycleState.SEALED

    with pytest.raises(DatasetStateError, match="DATASET_STATE_REGRESSION"):
        store.append(
            _record(
                manifest_present=False,
                manifest_verified=None,
                byte_verification=None,
                observed_at_utc="2026-09-27T01:00:00.000000Z",
            )
        )


def test_store_ignores_foreign_and_malformed_rows(tmp_path) -> None:
    store = DatasetStateStore.from_root(tmp_path)
    store.append(_record())
    with store.path.open("a", encoding="utf-8") as handle:
        handle.write("\n")
        handle.write("not json\n")
        handle.write('{"kind": "something_else"}\n')
    assert len(store.records()) == 1
