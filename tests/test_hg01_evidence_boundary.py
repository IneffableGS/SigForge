"""HG-01 evidence-formation boundary tests.

Proves the boundary is fail-closed, that only COMPLETE samples can back
measured economic evidence, and that forming a projection has NO side effect on
the ledger, evidence, qualification or certification planes.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    SampleBinding,
    RealFill,
    build_sample_from_fills,
    build_samples_and_partition,
    parse_execution_fill,
)
from sigforge.application.hg01_evidence_boundary import (
    REASON_NO_COMPLETE_SAMPLES,
    WINDOW_RETURNS_SOURCE_DIRECTIONAL_ROUND_TRIP,
    DirectionalTradeEdgeEvidence,
    EvidenceBoundaryError,
    build_directional_trade_edge_evidence,
    summarize_evidence_gap,
)
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_run_store import ResearchRunStore
from sigforge.contracts.canonical_sequence import (
    EventPartitionProof,
    build_canonical_sequence,
)
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.economic_sample import EconomicSample
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
)
from sigforge.contracts.research_run import (
    ResearchRun,
    SequenceRef,
    compute_research_run_id,
)

H1 = "a" * 64
H2 = "b" * 64
H3 = "c" * 64
UNIT = "RG-HG01-BOUNDARY"
HYP = "SEQ-DIR-3"
PROD = "H01"
NO_COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))


def _fill(fill_id: str, *, side: str = "buy", ts: str, price: str = "100", fee: str | None = "0.1") -> RealFill:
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
            research_hypothesis_ref=HYP,
            production_hypothesis_id=PROD,
            effective_version="v1",
        )
    )


def _samples(*, cost: bool = True, closed: bool = True):
    legs = []
    fills = []
    for index in (1, 2):
        entry_id = f"e{index}"
        exit_id = f"x{index}"
        fills.append(_fill(entry_id, ts=f"2026-01-0{index}T00:00:00Z"))
        if closed:
            fills.append(_fill(exit_id, side="sell", ts=f"2026-01-0{index}T06:00:00Z", price="105"))
        legs.append(
            FillLegSpec(
                entry_fill_ids=(entry_id,),
                exit_fill_ids=(exit_id,) if closed else (),
                **(NO_COST if cost else {}),
            )
        )
    binding = SampleBinding(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity_fingerprint=_dataset().dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_mapping().mapping_fingerprint,
    )
    return build_samples_and_partition(
        fills=tuple(fills), legs=tuple(legs), binding=binding
    )


def _run_and_sequence(*, samples, proof, blocked: bool = False):
    run_id = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity_fingerprint=_dataset().dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_mapping().mapping_fingerprint,
        economic_unit_version="hg09-economic-unit-v1",
    )
    sequence = build_canonical_sequence(
        research_run_id=run_id, samples=samples, event_partition_proof=proof
    )
    run = ResearchRun(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity=_dataset(),
        hypothesis_identity=_mapping(),
        economic_unit_version="hg09-economic-unit-v1",
        sequence_ref=SequenceRef(
            sequence_id=sequence.sequence_id,
            sequence_fingerprint=sequence.sequence_fingerprint,
        ),
    )
    return run, sequence


# ---------------------------------------------------------------------------
# NO-SIDE-EFFECT + AUTHORITY BOUNDARY
# ---------------------------------------------------------------------------


def test_boundary_module_imports_no_ledger_or_evidence_module() -> None:
    """Structural proof: the boundary cannot write evidence by construction."""
    import ast
    import importlib

    module = importlib.import_module("sigforge.application.hg01_evidence_boundary")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden_fragments = (
        "ledger",
        "evidence_package",
        "evidence_validation",
        "research_certification",
        "measured_edge",
        "certified_candidate",
        "production_strategy_registry",
        "qualification_result",
        "layer5_execution",
    )
    offenders = sorted(
        name
        for name in imported
        if any(fragment in name for fragment in forbidden_fragments)
    )
    assert offenders == []


def test_projection_creates_no_ledger_row_and_no_evidence_artifact(tmp_path, monkeypatch) -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    monkeypatch.chdir(tmp_path)

    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None  # economics are complete in this fixture

    # no evidence-package / qualification artifact appeared anywhere
    assert list(tmp_path.rglob("evidence_package*.json")) == []
    assert list(tmp_path.rglob("qualification_result.json")) == []
    # and no ledger DB was created / mutated
    assert not (tmp_path / "data" / "sigforge_evaluation.db").exists()


# ---------------------------------------------------------------------------
# COMPLETE-only + fail-closed
# ---------------------------------------------------------------------------


def test_projection_uses_only_complete_samples_and_keeps_decimal_precision() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None
    assert projection.sample_n == 2
    assert len(projection.sample_ids) == 2
    assert all(isinstance(value, str) for value in projection.net_bps_series)
    assert projection.evidence_type == "DIRECTIONAL_TRADE_EDGE"
    # full decimal precision is preserved on the projection (no float rounding)
    from sigforge.contracts.canonical_serialization import canonical_decimal

    complete = sorted(
        (s for s in sequence.samples if s.state == "COMPLETE"),
        key=lambda sample: sample.economic_sample_id,
    )
    assert projection.net_bps_series == tuple(
        canonical_decimal(sample.net_bps, field="net_bps") for sample in complete
    )
    assert projection.sample_ids == tuple(
        sample.economic_sample_id for sample in complete
    )


def test_projection_fails_closed_without_complete_samples() -> None:
    # fee missing -> every sample FAIL -> no projection at all
    fills = (
        _fill("e1", ts="2026-01-01T00:00:00Z", fee=None),
        _fill("x1", side="sell", ts="2026-01-01T06:00:00Z", price="105"),
    )
    binding = SampleBinding(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity_fingerprint=_dataset().dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_mapping().mapping_fingerprint,
    )
    samples, proof = build_samples_and_partition(
        fills=fills,
        legs=(FillLegSpec(entry_fill_ids=("e1",), exit_fill_ids=("x1",), **NO_COST),),
        binding=binding,
    )
    assert [s.state for s in samples] == ["FAIL"]
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    assert build_directional_trade_edge_evidence(run=run, sequence=sequence) is None


def test_missing_funding_or_slippage_never_defaults_to_zero() -> None:
    samples, proof = _samples(cost=False)
    assert all(sample.state == "FAIL" for sample in samples)
    assert all(sample.funding is None and sample.slippage is None for sample in samples)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    assert build_directional_trade_edge_evidence(run=run, sequence=sequence) is None


def test_unclosed_lifecycle_is_excluded_and_blocks_evidence() -> None:
    samples, proof = _samples(closed=False)
    assert all(sample.state == "EXCLUDE" for sample in samples)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    assert build_directional_trade_edge_evidence(run=run, sequence=sequence) is None


def test_min_complete_samples_threshold_is_enforced() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    assert build_directional_trade_edge_evidence(
        run=run, sequence=sequence, min_complete_samples=2
    ) is not None
    assert build_directional_trade_edge_evidence(
        run=run, sequence=sequence, min_complete_samples=3
    ) is None


def test_blocked_sequence_cannot_back_evidence() -> None:
    sample = _samples()[0][0]
    blocked = build_canonical_sequence(
        research_run_id=H1,
        samples=[sample, sample],
        event_partition_proof=EventPartitionProof(
            total_source_events=4, consumed_events=4, excluded_events=0
        ),
    )
    assert blocked.blocked is True
    run, _ = _run_and_sequence(samples=(sample,), proof=EventPartitionProof(
        total_source_events=2, consumed_events=2, excluded_events=0
    ))
    assert build_directional_trade_edge_evidence(
        run=run, sequence=blocked
    ) is None


def test_run_sequence_binding_mismatch_returns_none() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    other = run.model_copy(
        update={
            "sequence_ref": SequenceRef(sequence_id=H3, sequence_fingerprint=H3)
        }
    )
    assert build_directional_trade_edge_evidence(run=other, sequence=sequence) is None


def test_mapping_store_revalidation_is_enforced(tmp_path) -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    empty_store = HypothesisMappingStore.from_root(tmp_path / "registries")
    assert build_directional_trade_edge_evidence(
        run=run, sequence=sequence, mapping_store=empty_store
    ) is None

    store = HypothesisMappingStore.from_root(tmp_path / "registries2")
    store.register(
        HypothesisMappingRecord(
            research_unit_ref=UNIT,
            lock_sha256=H1,
            research_hypothesis_ref=HYP,
            production_hypothesis_id=PROD,
            effective_version="v1",
        )
    )
    assert build_directional_trade_edge_evidence(
        run=run, sequence=sequence, mapping_store=store
    ) is not None


def test_gap_summary_reports_every_state_it_did_not_convert() -> None:
    samples, _proof = _samples(cost=False)
    reasons = summarize_evidence_gap(samples)
    assert REASON_NO_COMPLETE_SAMPLES in reasons
    assert any(reason.startswith("FAIL:") for reason in reasons)
    assert summarize_evidence_gap(()) == (REASON_NO_COMPLETE_SAMPLES,)


# ---------------------------------------------------------------------------
# RECORD CONVERSION (explicit; never a write)
# ---------------------------------------------------------------------------


def test_record_conversion_shape_matches_the_existing_evidence_gate() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None
    record = projection.as_alpha_validation_record(
        horizon="6",
        timestamp_utc="2026-09-19T00:00:00+00:00",
        evidence_trace_id="trace-hg01-1",
    )
    assert record["measurement_source"] == "measured"
    assert record["evidence_type"] == "DIRECTIONAL_TRADE_EDGE"
    assert record["window_returns_source"] == WINDOW_RETURNS_SOURCE_DIRECTIONAL_ROUND_TRIP
    assert record["sample_n"] == projection.sample_n
    assert all(isinstance(value, float) for value in record["window_returns"])
    assert record["horizon"] == "6"
    assert record["_evidence_trace_id"] == "trace-hg01-1"
    assert record["sequence_fingerprint"] == sequence.sequence_fingerprint
    assert record["dataset_identity_fingerprint"] == run.dataset_identity.dataset_identity_fingerprint


def test_record_conversion_reports_the_ledger_trace_id_supplied_by_the_caller() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None
    record = projection.as_alpha_validation_record(
        horizon="6",
        timestamp_utc="2026-09-19T00:00:00+00:00",
        evidence_trace_id="trace-supplied",
    )
    # the boundary never invents a trace id: it echoes the caller's ledger trace
    assert record["_evidence_trace_id"] == "trace-supplied"


@pytest.mark.parametrize(
    "kwargs",
    [
        {"horizon": "", "timestamp_utc": "2026-09-19T00:00:00+00:00", "evidence_trace_id": "t"},
        {"horizon": "6", "timestamp_utc": "", "evidence_trace_id": "t"},
        {"horizon": "6", "timestamp_utc": "2026-09-19T00:00:00+00:00", "evidence_trace_id": ""},
    ],
)
def test_record_conversion_requires_caller_supplied_provenance(kwargs: dict) -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None
    with pytest.raises(EvidenceBoundaryError):
        projection.as_alpha_validation_record(**kwargs)


def test_projection_is_deterministic_and_replayable() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    first = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    second = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert first is not None and second is not None
    assert first.replay_fingerprint == second.replay_fingerprint
    assert first.net_bps_series == second.net_bps_series


def test_evidence_type_is_declared_not_inferred_from_ic_or_bar_statistics() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None
    assert projection.evidence_type == "DIRECTIONAL_TRADE_EDGE"
    # the series comes from per-sample round-trip net bps, not from an IC series
    assert len(projection.net_bps_series) == projection.sample_n
    assert all("." in value or value.isdigit() for value in projection.net_bps_series)


def test_archived_run_can_be_reloaded_and_reprojected(tmp_path) -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    store = ResearchRunStore.from_root(tmp_path / "runs")
    store.save_run(run, sequence)
    reloaded_run = store.find_run(run.research_run_id)
    reloaded_sequence = store.load_sequence(sequence.sequence_id)
    projection = build_directional_trade_edge_evidence(
        run=reloaded_run, sequence=reloaded_sequence
    )
    assert projection is not None
    assert projection.research_run_id == run.research_run_id
    assert projection.sequence_fingerprint == sequence.sequence_fingerprint
