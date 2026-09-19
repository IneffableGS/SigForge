"""HG-01 evidence-formation boundary tests.

Proves the boundary is fail-closed, that only COMPLETE samples can back
measured economic evidence, and that forming a projection has NO side effect on
the ledger, evidence, qualification or certification planes.
"""

from __future__ import annotations

import json
import math
import sqlite3
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.evidence_binding import (
    build_canonical_economic_binding,
    produce_bound_evidence_package,
)
from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    SampleBinding,
    RealFill,
    build_sample_from_fills,
    build_samples_and_partition,
    parse_execution_fill,
)
from sigforge.application.hg01_evidence_boundary import (
    BPS_PER_UNIT_RETURN,
    REASON_NO_COMPLETE_SAMPLES,
    WINDOW_RETURNS_SOURCE_DIRECTIONAL_ROUND_TRIP,
    WINDOW_RETURNS_UNIT,
    DirectionalTradeEdgeEvidence,
    EvidenceBoundaryError,
    bps_to_window_return,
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
from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
from sigforge.layer7_evolution.ledger import EvaluationLedger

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


def _samples(*, cost: bool = True, closed: bool = True, count: int = 2):
    legs = []
    fills = []
    for index in range(1, count + 1):
        entry_id = f"e{index}"
        exit_id = f"x{index}"
        fills.append(_fill(entry_id, ts=f"2026-01-{index:02d}T00:00:00Z"))
        if closed:
            fills.append(
                _fill(exit_id, side="sell", ts=f"2026-01-{index:02d}T06:00:00Z", price="105")
            )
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


# ---------------------------------------------------------------------------
# MEASUREMENT UNITS: net_bps (basis points) <-> window_returns (fractional)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "bps, expected",
    [
        ("100", 0.01),
        ("22", 0.0022),
        ("482.5", 0.04825),
        ("0", 0.0),
        ("-482.5", -0.04825),
        ("482.55", 0.048255),
        ("0.000001", 1e-10),
    ],
)
def test_bps_to_window_return_unit_matrix(bps: str, expected: float) -> None:
    assert bps_to_window_return(bps) == pytest.approx(expected, rel=1e-12, abs=0.0)


def test_conversion_constants_match_the_evidence_contract() -> None:
    assert BPS_PER_UNIT_RETURN == Decimal("10000")
    assert WINDOW_RETURNS_UNIT == "fractional_return"


def test_emitted_window_returns_are_fractional_not_bps() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None
    record = projection.as_alpha_validation_record(
        horizon="6",
        timestamp_utc="2026-09-19T00:00:00+00:00",
        evidence_trace_id="trace-unit",
    )
    assert record["window_returns"] == [
        bps_to_window_return(value) for value in projection.net_bps_series
    ]
    assert record["window_returns_unit"] == WINDOW_RETURNS_UNIT
    for bps_text, emitted in zip(projection.net_bps_series, record["window_returns"]):
        assert emitted == pytest.approx(float(bps_text) / 10000.0, rel=1e-12)
        assert emitted != float(bps_text)


def test_downstream_x10000_recovers_the_original_bps() -> None:
    samples, proof = _samples()
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None
    record = projection.as_alpha_validation_record(
        horizon="6",
        timestamp_utc="2026-09-19T00:00:00+00:00",
        evidence_trace_id="trace-unit",
    )
    expected_mean_bps = sum(float(v) for v in projection.net_bps_series) / (
        projection.sample_n
    )
    returns_bps = [value * 10000.0 for value in record["window_returns"]]
    stats = _edge_stats(
        returns_bps,
        cost_bps=0.0,
        min_samples=len(returns_bps),
        min_edge_bps=0.0,
    )
    assert stats["mean_return_bps"] == pytest.approx(expected_mean_bps, abs=1e-3)
    assert stats["edge_bps"] == pytest.approx(expected_mean_bps, abs=1e-3)


@pytest.mark.parametrize("bps", ["1", "12.34", "482.5", "-97.5"])
def test_bps_fraction_bps_round_trip_never_double_scales(bps: str) -> None:
    fraction = bps_to_window_return(bps)
    assert fraction == pytest.approx(float(bps) / 10000.0, rel=1e-12)
    assert fraction * 10000.0 == pytest.approx(float(bps), rel=1e-12, abs=1e-9)
    # applying the conversion a second time would divide by 10^8 instead of 10^4
    twice = bps_to_window_return(str(fraction))
    assert twice != fraction
    assert twice == pytest.approx(float(bps) / 1e8, rel=1e-9)


def test_decimal_precision_is_kept_and_no_scientific_notation() -> None:
    from sigforge.contracts.canonical_serialization import canonical_decimal

    canonical = canonical_decimal("0.000001")
    assert canonical == "0.000001"
    assert "e" not in canonical.lower()
    value = bps_to_window_return("0.000001")
    assert math.isfinite(value)
    assert value == pytest.approx(1e-10, rel=1e-12)


def test_validate_alpha_evidence_uses_economic_bps_not_inflated_bps() -> None:
    """End-to-end regression: the real gate must recover the economic bps."""
    samples, proof = _samples(count=12)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None and projection.sample_n == 12
    record = projection.as_alpha_validation_record(
        horizon="6",
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        evidence_trace_id="trace-unit-e2e",
    )
    evidence = validate_alpha_evidence(
        record,
        hypothesis_id=projection.production_hypothesis_id,
        expected_horizon="6",
    )
    assert evidence is not None
    mean_bps = sum(float(v) for v in projection.net_bps_series) / projection.sample_n
    expected_edge = mean_bps - 17.0  # PRODUCTION_CONSERVATIVE_TCA_BPS
    assert evidence.edge_bps == pytest.approx(expected_edge, abs=0.01)
    # the pre-correction representation produced mean_bps * 10000 - 17
    assert abs(evidence.edge_bps) < abs(mean_bps) * 100.0


def test_section_10_binding_keeps_the_canonical_bps_series(tmp_path) -> None:
    """The unit correction is producer-side only: §10 identity is untouched."""
    samples, proof = _samples(count=12)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    projection = build_directional_trade_edge_evidence(run=run, sequence=sequence)
    assert projection is not None
    record = projection.as_alpha_validation_record(
        horizon="6",
        timestamp_utc=datetime.now(timezone.utc).isoformat(),
        evidence_trace_id="trace-unit-binding",
    )
    ledger = EvaluationLedger(tmp_path / "unit-ledger.db")
    ledger.append(
        trace_id=record["_evidence_trace_id"],
        symbol="SOLUSDT",
        kind="alpha_validation",
        payload=record,
    )
    binding = build_canonical_economic_binding(
        package=None, run=run, sequence=sequence, ledger=ledger
    )
    assert binding is None  # a package is required - never a partial binding
    evidence = validate_alpha_evidence(
        record,
        hypothesis_id=projection.production_hypothesis_id,
        expected_horizon="6",
    )
    bound = produce_bound_evidence_package(
        evidence=evidence,
        run=run,
        sequence=sequence,
        candidate_id="cand-unit",
        ledger=ledger,
        horizon=6,
        window_returns_source=WINDOW_RETURNS_SOURCE_DIRECTIONAL_ROUND_TRIP,
    )
    assert bound is not None
    assert bound.binding.net_bps_series == projection.net_bps_series
    assert all(float(value) > 1.0 for value in bound.binding.net_bps_series)
    row = ledger.by_kind("alpha_validation")[0]["payload"]
    assert row["window_returns_unit"] == WINDOW_RETURNS_UNIT
    assert row["window_returns"] != [
        float(value) for value in bound.binding.net_bps_series
    ]
