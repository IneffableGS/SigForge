"""HG-13 internal ResearchRun orchestration tests (C6).

Proves the builder wires the substrate correctly AND that the deferred
EvidencePackage boundary is respected (no evidence / alpha_validation / package
artifact is produced).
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
    EVIDENCE_PACKAGE_BINDING_DEFERRED,
    ResearchRunBlockedError,
    ResearchRunRequest,
    ResearchRunRequestError,
    build_research_run,
)
from sigforge.application.research_registry_store import (
    ExecutionModelStore,
    HypothesisMappingStore,
)
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.contracts.execution_model_registry import ExecutionModelRecord
from sigforge.contracts.hypothesis_identity import HypothesisMappingRecord

H1 = "a" * 64
H2 = "b" * 64
UNIT = "RG-HG13-C6"
HYP = "SEQ-DIR-3"
PROD = "H01"
NO_COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))


def _fill(fill_id: str, *, side: str = "buy", ts: str, price: str = "100", fee: str = "0.1") -> RealFill:
    return parse_execution_fill(
        {
            "fill_id": fill_id,
            "symbol": "SOLUSDT",
            "side": side,
            "amount": "2",
            "price": price,
            "filled_at": ts,
            "fee_usdt": fee,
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


def _request(tmp_path, **kw) -> ResearchRunRequest:
    base = dict(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_ref="binance-usdm-1h",
        dataset_files=("data/sol/klines_1h.csv",),
        research_hypothesis_ref=HYP,
        production_hypothesis_id=PROD,
        fills=(
            _fill("e1", ts="2026-01-01T00:00:00Z"),
            _fill("x1", side="sell", ts="2026-01-01T06:00:00Z", price="105"),
        ),
        legs=(FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST),),
        produced_at_utc="2026-09-19T00:00:00Z",
        producer_identity="hg13-c6",
    )
    base.update(kw)
    return ResearchRunRequest(**base)


# ---------------------------------------------------------------------------
# happy path
# ---------------------------------------------------------------------------


def test_builder_produces_canonical_run_and_sequence(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    result = build_research_run(
        _request(tmp_path),
        mapping_store=_mapping_store(tmp_path),
        dataset_root=tmp_path,
    )
    assert result.run is not None
    assert result.sequence.blocked is False
    assert result.sequence.complete_count == 1
    assert result.run.research_run_id == result.sequence.research_run_id
    assert result.run.sequence_ref.sequence_id == result.sequence.sequence_id
    assert result.dataset_identity.dataset_sha256
    assert result.hypothesis_identity.production_hypothesis_id == PROD


def test_result_declares_the_deferred_evidence_binding(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    result = build_research_run(
        _request(tmp_path), mapping_store=_mapping_store(tmp_path), dataset_root=tmp_path
    )
    assert result.evidence_package_binding == EVIDENCE_PACKAGE_BINDING_DEFERRED


def test_builder_persists_only_to_the_hg13_substrate(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    store = ResearchRunStore.from_root(tmp_path / "runs")
    result = build_research_run(
        _request(tmp_path),
        mapping_store=_mapping_store(tmp_path),
        dataset_root=tmp_path,
        run_store=store,
    )
    assert result.persisted_path is not None and result.persisted_path.exists()
    assert store.find_run(result.run.research_run_id).research_run_id == result.run.research_run_id
    # only the HG-13 substrate exists under the run root
    kinds = {
        __import__("json").loads(path.read_text(encoding="utf-8")).get("kind")
        for path in store.files()
    }
    assert kinds == {"research_run"}


def test_run_id_is_reproducible_across_metadata_changes(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    mapping = _mapping_store(tmp_path)
    first = build_research_run(_request(tmp_path), mapping_store=mapping, dataset_root=tmp_path)
    second = build_research_run(
        _request(tmp_path, produced_at_utc="2026-09-20T00:00:00Z", producer_identity="other"),
        mapping_store=mapping,
        dataset_root=tmp_path,
    )
    assert first.run.research_run_id == second.run.research_run_id
    assert first.sequence.sequence_id == second.sequence.sequence_id


# ---------------------------------------------------------------------------
# fail-closed boundaries
# ---------------------------------------------------------------------------


def test_unregistered_hypothesis_mapping_is_rejected(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    empty_store = HypothesisMappingStore.from_root(tmp_path / "empty")
    with pytest.raises(ResearchRunRequestError) as exc:
        build_research_run(
            _request(tmp_path), mapping_store=empty_store, dataset_root=tmp_path
        )
    assert "HYPOTHESIS_MAPPING_INVALID" in str(exc.value)


def test_caller_supplied_production_hypothesis_is_rejected(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    with pytest.raises(ResearchRunRequestError) as exc:
        build_research_run(
            _request(tmp_path, production_hypothesis_id="H99"),
            mapping_store=_mapping_store(tmp_path),
            dataset_root=tmp_path,
        )
    assert "HYPOTHESIS_MAPPING_INVALID" in str(exc.value)


def test_missing_dataset_file_is_fail_closed(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    with pytest.raises(FileNotFoundError) as exc:
        build_research_run(
            _request(tmp_path, dataset_files=("data/sol/missing.csv",)),
            mapping_store=_mapping_store(tmp_path),
            dataset_root=tmp_path,
        )
    assert "DATASET_FILE_MISSING" in str(exc.value)


def test_byte_verification_failure_blocks_the_run(tmp_path, monkeypatch) -> None:
    """The builder's defensive byte re-check is a BLOCK, never FAIL/EXCLUDE.

    The builder hashes the actual bytes when it constructs the dataset
    identity, so this branch is only reachable if verification disagrees with
    the just-built identity (e.g. the files change between the two steps).
    """
    import sigforge.application.hg13_research_run_builder as builder

    _materialize_dataset(tmp_path)
    monkeypatch.setattr(
        builder,
        "verify_dataset_identity",
        lambda identity, root=None: (False, ("DATASET_BYTES_MISMATCH:data/sol/klines_1h.csv",)),
    )
    with pytest.raises(ResearchRunBlockedError) as exc:
        build_research_run(
            _request(tmp_path),
            mapping_store=_mapping_store(tmp_path),
            dataset_root=tmp_path,
        )
    assert exc.value.sequence.blocked is True
    assert any("DATASET_BYTES_MISMATCH" in r for r in exc.value.reasons)


def test_orphan_events_block_the_run(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    with pytest.raises(ResearchRunBlockedError) as exc:
        build_research_run(
            _request(
                tmp_path,
                fills=(
                    _fill("e1", ts="2026-01-01T00:00:00Z"),
                    _fill("x1", side="sell", ts="2026-01-01T06:00:00Z", price="105"),
                    _fill("orphan", ts="2026-01-02T00:00:00Z"),
                ),
            ),
            mapping_store=_mapping_store(tmp_path),
            dataset_root=tmp_path,
        )
    assert exc.value.sequence.blocked is True
    assert exc.value.sequence.samples == ()


def test_reconstructed_events_require_an_active_registered_model(tmp_path) -> None:
    _materialize_dataset(tmp_path)
    from sigforge.contracts.execution_model_registry import ExecutionModelRef

    ref = ExecutionModelRef(
        model_id="recon-v1", version="1",
        parameter_fingerprint=H1, implementation_fingerprint=H2,
    )
    mapping = _mapping_store(tmp_path)
    # no model registered -> rejected
    with pytest.raises(ResearchRunRequestError) as exc:
        build_research_run(
            _request(tmp_path, execution_model_ref=ref),
            mapping_store=mapping,
            execution_model_store=ExecutionModelStore.from_root(tmp_path / "models"),
            dataset_root=tmp_path,
        )
    assert "EXECUTION_MODEL_INVALID" in str(exc.value)

    model_store = ExecutionModelStore.from_root(tmp_path / "models2")
    model_store.register(
        ExecutionModelRecord(
            model_id="recon-v1", version="1",
            parameter_fingerprint=H1, implementation_fingerprint=H2,
        )
    )
    with pytest.raises(ResearchRunRequestError):
        # registered but no execution_model_store supplied -> still fail closed
        build_research_run(
            _request(tmp_path, execution_model_ref=ref),
            mapping_store=mapping,
            dataset_root=tmp_path,
        )
