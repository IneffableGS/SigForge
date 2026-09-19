"""HG-13 DatasetIdentity / HypothesisIdentity registry tests (C5)."""

from __future__ import annotations

import pytest

from sigforge.application.dataset_manifest import (
    REASON_BYTES_MISMATCH,
    REASON_FILE_MISSING,
    build_dataset_identity,
    lock_dataset_fingerprint_is_not_byte_identity,
    sha256_file,
    verify_dataset_identity,
)
from sigforge.application.research_registry_store import (
    ExecutionModelStore,
    HypothesisMappingStore,
    ResearchRegistryError,
)
from sigforge.contracts.execution_model_registry import ExecutionModelRecord
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
)

H1 = "a" * 64
H2 = "b" * 64
UNIT = "RG-HG13-C5"


def _write(root, name: str, text: str):
    path = root / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# dataset bytes identity
# ---------------------------------------------------------------------------


def test_dataset_identity_hashes_actual_bytes(tmp_path) -> None:
    _write(tmp_path, "data/sol/klines_1h.csv", "a,b\n1,2\n")
    _write(tmp_path, "data/sol/funding.csv", "t,r\n1,0.01\n")
    identity = build_dataset_identity(
        dataset_ref="binance-usdm-1h",
        files=["data/sol/klines_1h.csv", "data/sol/funding.csv"],
        lock_sha256=H1,
        root=tmp_path,
        rows=2,
    )
    assert len(identity.dataset_sha256) == 64
    assert identity.dataset_sha256 != H1
    ok, reasons = verify_dataset_identity(identity, root=tmp_path)
    assert ok and not reasons


def test_dataset_identity_is_file_order_independent(tmp_path) -> None:
    _write(tmp_path, "data/a.csv", "a\n")
    _write(tmp_path, "data/b.csv", "b\n")
    left = build_dataset_identity(
        dataset_ref="ds", files=["data/a.csv", "data/b.csv"], lock_sha256=H1, root=tmp_path
    )
    right = build_dataset_identity(
        dataset_ref="ds", files=["data/b.csv", "data/a.csv"], lock_sha256=H1, root=tmp_path
    )
    assert left.dataset_sha256 == right.dataset_sha256


def test_changed_bytes_are_detected_as_a_block_reason(tmp_path) -> None:
    path = _write(tmp_path, "data/a.csv", "a\n")
    identity = build_dataset_identity(
        dataset_ref="ds", files=["data/a.csv"], lock_sha256=H1, root=tmp_path
    )
    path.write_text("TAMPERED\n", encoding="utf-8")
    ok, reasons = verify_dataset_identity(identity, root=tmp_path)
    assert ok is False
    assert any(REASON_BYTES_MISMATCH in reason for reason in reasons)


def test_missing_file_fails_closed(tmp_path) -> None:
    with pytest.raises(FileNotFoundError) as exc:
        build_dataset_identity(
            dataset_ref="ds", files=["data/missing.csv"], lock_sha256=H1, root=tmp_path
        )
    assert REASON_FILE_MISSING in str(exc.value)

    _write(tmp_path, "data/a.csv", "a\n")
    identity = build_dataset_identity(
        dataset_ref="ds", files=["data/a.csv"], lock_sha256=H1, root=tmp_path
    )
    (tmp_path / "data" / "a.csv").unlink()
    ok, reasons = verify_dataset_identity(identity, root=tmp_path)
    assert ok is False and any(REASON_FILE_MISSING in r for r in reasons)


def test_empty_file_set_is_rejected() -> None:
    with pytest.raises(ValueError):
        build_dataset_identity(dataset_ref="ds", files=[], lock_sha256=H1)


def test_window_metadata_does_not_change_byte_identity(tmp_path) -> None:
    _write(tmp_path, "data/a.csv", "a\n")
    base = build_dataset_identity(
        dataset_ref="ds", files=["data/a.csv"], lock_sha256=H1, root=tmp_path
    )
    windowed = build_dataset_identity(
        dataset_ref="ds",
        files=["data/a.csv"],
        lock_sha256=H1,
        root=tmp_path,
        dataset_window={"first": "2026-01-01T00:00:00Z", "last": "2026-02-01T00:00:00Z"},
        rows=744,
    )
    assert windowed.dataset_sha256 == base.dataset_sha256
    assert windowed.dataset_identity_fingerprint == base.dataset_identity_fingerprint
    assert windowed.rows == 744


def test_lock_fingerprint_must_not_be_conflated_with_byte_identity(tmp_path) -> None:
    _write(tmp_path, "data/a.csv", "a\n")
    identity = build_dataset_identity(
        dataset_ref="ds", files=["data/a.csv"], lock_sha256=H1, root=tmp_path
    )
    ok, reason = lock_dataset_fingerprint_is_not_byte_identity(H1, identity)
    assert ok is True and reason == ""
    ok, reason = lock_dataset_fingerprint_is_not_byte_identity(
        identity.dataset_sha256, identity
    )
    assert ok is False and reason == "LOCK_FINGERPRINT_CONFLATED_WITH_DATASET_BYTES"


def test_sha256_file_matches_known_value(tmp_path) -> None:
    path = _write(tmp_path, "data/a.csv", "abc")
    assert sha256_file(path) == (
        "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
    )


# ---------------------------------------------------------------------------
# hypothesis mapping registry
# ---------------------------------------------------------------------------


def _mapping(**kw) -> HypothesisMappingRecord:
    base = dict(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        research_hypothesis_ref="SEQ-DIR-3",
        production_hypothesis_id="H01",
        effective_version="v1",
    )
    base.update(kw)
    return HypothesisMappingRecord(**base)


def test_mapping_registry_round_trip_and_validation(tmp_path) -> None:
    store = HypothesisMappingStore.from_root(tmp_path)
    assert store.records() == ()
    assert store.validate(
        HypothesisIdentity.from_record(_mapping())
    ) == (False, ("HYPOTHESIS_MAPPING_MISSING",))

    record = _mapping()
    store.register(record)
    assert [r.mapping_fingerprint for r in store.records()] == [record.mapping_fingerprint]
    ok, reasons = store.validate(HypothesisIdentity.from_record(record))
    assert ok and not reasons


def test_mapping_registry_is_idempotent_and_append_only(tmp_path) -> None:
    store = HypothesisMappingStore.from_root(tmp_path)
    record = _mapping()
    first = store.register(record)
    again = store.register(record)
    assert first == again
    assert len(store.records()) == 1

    # a superseding record is a NEW row (append-only), and the old one stays
    store.register(_mapping(status="SUPERSEDED"))
    assert len(store.records()) == 2


def test_caller_supplied_production_hypothesis_is_rejected(tmp_path) -> None:
    store = HypothesisMappingStore.from_root(tmp_path)
    store.register(_mapping())
    injected = HypothesisIdentity(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        research_hypothesis_ref="SEQ-DIR-3",
        production_hypothesis_id="H99",  # caller-invented
    )
    ok, reasons = store.validate(injected)
    assert ok is False
    assert "HYPOTHESIS_MAPPING_MISMATCH" in reasons
    assert "HYPOTHESIS_MAPPING_FINGERPRINT_MISMATCH" in reasons


def test_revoked_mapping_is_not_active(tmp_path) -> None:
    store = HypothesisMappingStore.from_root(tmp_path)
    store.register(_mapping(status="REVOKED"))
    ok, reasons = store.validate(HypothesisIdentity.from_record(_mapping()))
    assert ok is False
    assert "HYPOTHESIS_MAPPING_NOT_ACTIVE" in reasons


def test_mapping_store_rejects_empty_roots() -> None:
    with pytest.raises(ResearchRegistryError):
        HypothesisMappingStore([])


# ---------------------------------------------------------------------------
# execution model registry
# ---------------------------------------------------------------------------


def _model(**kw) -> ExecutionModelRecord:
    base = dict(
        model_id="recon-v1",
        version="1",
        parameter_fingerprint=H1,
        implementation_fingerprint=H2,
    )
    base.update(kw)
    return ExecutionModelRecord(**base)


def test_execution_model_registry_round_trip(tmp_path) -> None:
    store = ExecutionModelStore.from_root(tmp_path)
    assert store.validate(None)[1] == ("EXECUTION_MODEL_REF_MISSING",)

    record = _model()
    store.register(record)
    identity_ok, reasons = store.validate(record.ref())
    assert identity_ok and not reasons
    assert len(store.records()) == 1


def test_execution_model_registry_is_fail_closed(tmp_path) -> None:
    store = ExecutionModelStore.from_root(tmp_path)
    store.register(_model())
    assert store.validate(_model().ref())[0] is True

    other = _model(model_id="other-v1")
    ok, reasons = store.validate(other.ref())
    assert ok is False and reasons == ("EXECUTION_MODEL_UNKNOWN",)

    store.register(_model(status="REVOKED"))
    record = _model(status="REVOKED")
    ok, reasons = store.validate(record.ref())
    assert ok is False
    assert "EXECUTION_MODEL_NOT_ACTIVE" in reasons


def test_execution_model_registry_ignores_non_canonical_rows(tmp_path) -> None:
    path = tmp_path / "execution_models.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        '{"kind": "execution_model", "record": {"model_id": ""}}\n'
        '{"kind": "something_else", "record": {}}\n'
        "not json at all\n",
        encoding="utf-8",
    )
    store = ExecutionModelStore.from_root(tmp_path)
    assert store.records() == ()
