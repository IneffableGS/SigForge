"""HG-01 economic-producer legality gate tests.

Every fixture here is a SYNTHETIC CONTRACT TEST FIXTURE built from HG-13
primitives in memory. It is not production evidence, it is never written to a
ledger, and no artifact (evidence package, qualification result, certification
decision, candidate) is created.
"""

from __future__ import annotations

import ast
import importlib
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    SampleBinding,
    build_sample_from_fills,
    build_samples_and_partition,
    parse_execution_fill,
)
from sigforge.application.economic_producer_gate import (
    COST_SOURCE_UNKNOWN,
    REASON_COST_SOURCE_MODEL_REF_MISSING,
    REASON_COST_SOURCE_NOT_MEASURED,
    REASON_COST_SOURCE_UNKNOWN,
    REASON_DUPLICATE_SAMPLE,
    REASON_ECONOMICS_NON_FINITE,
    REASON_IDENTITY_SAMPLE_MISMATCH,
    REASON_INSUFFICIENT_COMPLETE_SAMPLES,
    REASON_LIFECYCLE_PARTIAL_CLOSE,
    REASON_LIFECYCLE_UNCLOSED,
    REASON_NO_COMPLETE_SAMPLE,
    REASON_NO_INPUT_FILLS,
    REASON_PROVENANCE_MIXED,
    REASON_PROVENANCE_NOT_AUTHORITATIVE,
    REASON_RESULT_NOT_DETERMINISTIC,
    REASON_RUN_SEQUENCE_BINDING,
    REASON_SAMPLE_FAILED,
    CostSourceDeclarations,
    audit_runtime_fill_store,
    evaluate_producer_legality,
)
from sigforge.contracts.canonical_sequence import (
    EventPartitionProof,
    build_canonical_sequence,
)
from tests.test_hg01_evidence_boundary import (
    H1,
    NO_COST,
    UNIT,
    _dataset,
    _mapping,
    _run_and_sequence,
)

MEASURED_ALL = CostSourceDeclarations(
    fee="MEASURED_FILL_STORE",
    funding="MEASURED_VENUE_INCOME",
    slippage="MEASURED_VENUE_EXECUTION",
)

#: The real ``execution_fills`` schema of ``data/sigforge.db`` (observed after
#: the HG12-C provenance migration, 16 columns).
RUNTIME_FILL_COLUMNS = (
    "fill_id",
    "symbol",
    "side",
    "amount",
    "price",
    "intent_type",
    "trace_id",
    "realized_pnl",
    "filled_at",
    "fee_usdt",
    "venue_trade_id",
    "venue_filled_at",
    "fee_source",
    "arrival_bbo_observation_id",
    "arrival_bbo_received_at",
    "arrival_slippage_bps",
)


# ---------------------------------------------------------------------------
# synthetic fixture builders
# ---------------------------------------------------------------------------


def _fill(
    fill_id: str,
    *,
    side: str = "buy",
    ts: str,
    price: str = "100",
    amount: str = "2",
    fee: str | None = "0.1",
):
    return parse_execution_fill(
        {
            "fill_id": fill_id,
            "symbol": "SOLUSDT",
            "side": side,
            "amount": amount,
            "price": price,
            "filled_at": ts,
            "fee_usdt": fee,
        }
    )


def _binding() -> SampleBinding:
    return SampleBinding(
        research_unit_ref=UNIT,
        lock_sha256=H1,
        dataset_identity_fingerprint=_dataset().dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=_mapping().mapping_fingerprint,
    )


def _world(
    *,
    count: int = 2,
    fee: str | None = "0.1",
    cost: bool = True,
    closed: bool = True,
    exit_amount: str = "2",
    exit_price: str = "105",
    prefix: str = "",
):
    """A synthetic fill world; ``closed=False`` leaves every entry open."""
    fills = []
    legs = []
    for index in range(1, count + 1):
        entry_id = f"{prefix}e{index}"
        exit_id = f"{prefix}x{index}"
        fills.append(
            _fill(entry_id, ts=f"2026-02-{index:02d}T00:00:00Z", price="100", fee=fee)
        )
        exit_ids: tuple[str, ...] = ()
        if closed:
            fills.append(
                _fill(
                    exit_id,
                    side="sell",
                    ts=f"2026-02-{index:02d}T06:00:00Z",
                    price=exit_price,
                    amount=exit_amount,
                    fee=fee,
                )
            )
            exit_ids = (exit_id,)
        legs.append(
            FillLegSpec(
                entry_fill_ids=(entry_id,),
                exit_fill_ids=exit_ids,
                **(NO_COST if cost else {}),
            )
        )
    return build_samples_and_partition(
        fills=tuple(fills), legs=tuple(legs), binding=_binding()
    )


def _world_and_run(**kwargs):
    samples, proof = _world(**kwargs)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    return samples, run, sequence


def _with_provenance(sample, provenance: str):
    """Rewrite a sample's provenance consistently (synthetic manipulation)."""
    entry = sample.entry_event.model_copy(update={"provenance": provenance})
    exit_event = (
        sample.exit_event.model_copy(update={"provenance": provenance})
        if sample.exit_event is not None
        else None
    )
    return sample.model_copy(
        update={
            "provenance": provenance,
            "entry_event": entry,
            "exit_event": exit_event,
        }
    )


def _forge(sequence, samples):
    """Replace a validated sequence's samples without re-running validation."""
    return sequence.model_copy(update={"samples": tuple(samples)})


# ---------------------------------------------------------------------------
# HAPPY PATH (synthetic)
# ---------------------------------------------------------------------------


def test_complete_synthetic_round_trip_is_legal() -> None:
    _samples, run, sequence = _world_and_run()
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    assert verdict.available is True
    assert verdict.blockers == ()
    assert verdict.sample_states == {"COMPLETE": 2}
    assert len(verdict.complete_sample_ids) == 2
    assert all(
        Decimal(value).is_finite() for value in verdict.net_bps_series
    )


def test_verdict_is_deterministic_and_replayable() -> None:
    _samples, run, sequence = _world_and_run()
    first = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    second = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    assert first.to_payload() == second.to_payload()
    expected = tuple(
        sorted(
            __import__(
                "sigforge.contracts.canonical_serialization", fromlist=["canonical_decimal"]
            ).canonical_decimal(sample.net_bps, field="net_bps")
            for sample in sequence.samples
        )
    )
    assert first.net_bps_series == expected
    mismatch = evaluate_producer_legality(
        run=run,
        sequence=sequence,
        cost_sources=MEASURED_ALL,
        expected_net_bps_series=("1",),
    )
    assert REASON_RESULT_NOT_DETERMINISTIC in mismatch.blockers


def test_min_complete_samples_threshold_is_enforced() -> None:
    _samples, run, sequence = _world_and_run(count=1)
    ok = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    assert ok.available is True
    stricter = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL, min_complete_samples=2
    )
    assert stricter.available is False
    assert REASON_INSUFFICIENT_COMPLETE_SAMPLES in stricter.blockers


# ---------------------------------------------------------------------------
# REJECT: lifecycle completeness
# ---------------------------------------------------------------------------


def test_open_lifecycle_is_rejected() -> None:
    _samples, run, sequence = _world_and_run(closed=False)
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_LIFECYCLE_UNCLOSED in verdict.blockers
    assert REASON_NO_COMPLETE_SAMPLE in verdict.blockers
    assert verdict.sample_states == {"EXCLUDE": 2}


def test_partial_close_is_rejected() -> None:
    _samples, run, sequence = _world_and_run(count=1, exit_amount="1")
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_LIFECYCLE_PARTIAL_CLOSE in verdict.blockers


def test_missing_fee_is_rejected() -> None:
    _samples, run, sequence = _world_and_run(fee=None)
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_SAMPLE_FAILED in verdict.blockers
    assert verdict.sample_states == {"FAIL": 2}
    assert any("MISSING_FEE" in item for item in verdict.detail)


def test_missing_funding_or_slippage_is_rejected() -> None:
    _samples, run, sequence = _world_and_run(cost=False)
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_SAMPLE_FAILED in verdict.blockers
    assert any("MISSING_FUNDING" in item for item in verdict.detail)
    assert any("MISSING_SLIPPAGE" in item for item in verdict.detail)


def test_empty_inputs_are_rejected() -> None:
    verdict = evaluate_producer_legality(
        run=None, sequence=None, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_NO_INPUT_FILLS in verdict.blockers


# ---------------------------------------------------------------------------
# REJECT: cost authority (no zero / unknown / model fallback)
# ---------------------------------------------------------------------------


def test_unknown_cost_source_is_rejected() -> None:
    _samples, run, sequence = _world_and_run()
    verdict = evaluate_producer_legality(run=run, sequence=sequence)
    assert verdict.available is False
    assert REASON_COST_SOURCE_UNKNOWN in verdict.blockers
    assert {
        item
        for item in verdict.detail
        if item.startswith(f"{REASON_COST_SOURCE_UNKNOWN}:")
    } == {
        f"{REASON_COST_SOURCE_UNKNOWN}:fee",
        f"{REASON_COST_SOURCE_UNKNOWN}:funding",
        f"{REASON_COST_SOURCE_UNKNOWN}:slippage",
    }


def test_conservative_model_cost_cannot_back_measured_evidence() -> None:
    _samples, run, sequence = _world_and_run()
    sources = CostSourceDeclarations(
        fee="MEASURED_FILL_STORE",
        funding="CONSERVATIVE_MODEL",
        slippage="CONSERVATIVE_MODEL",
        model_ref="tca-conservative-v1",
    )
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=sources
    )
    assert verdict.available is False
    assert REASON_COST_SOURCE_NOT_MEASURED in verdict.blockers
    assert REASON_COST_SOURCE_MODEL_REF_MISSING not in verdict.blockers


def test_model_cost_without_a_model_ref_is_rejected() -> None:
    _samples, run, sequence = _world_and_run()
    sources = CostSourceDeclarations(
        fee="MEASURED_FILL_STORE",
        funding="CONSERVATIVE_MODEL",
        slippage="MEASURED_VENUE_EXECUTION",
    )
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=sources
    )
    assert REASON_COST_SOURCE_NOT_MEASURED in verdict.blockers
    assert REASON_COST_SOURCE_MODEL_REF_MISSING in verdict.blockers


def test_undeclared_cost_values_are_never_treated_as_zero() -> None:
    """cost_sources defaults to UNKNOWN - a present number is not authority."""
    _samples, run, sequence = _world_and_run()
    default_sources = CostSourceDeclarations()
    assert default_sources.unknown() == ("fee", "funding", "slippage")
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=default_sources
    )
    assert verdict.available is False
    assert REASON_COST_SOURCE_UNKNOWN in verdict.blockers
    assert COST_SOURCE_UNKNOWN in default_sources.as_payload().values()


# ---------------------------------------------------------------------------
# REJECT: identity / provenance / ordering
# ---------------------------------------------------------------------------


def test_run_sequence_binding_mismatch_is_rejected() -> None:
    _samples, run, sequence = _world_and_run()
    mutated = build_canonical_sequence(
        research_run_id=run.research_run_id,
        samples=sequence.samples,
        event_partition_proof=EventPartitionProof(
            total_source_events=5, consumed_events=5, excluded_events=0
        ),
    )
    verdict = evaluate_producer_legality(
        run=run, sequence=mutated, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_RUN_SEQUENCE_BINDING in verdict.blockers


def test_sample_identity_substitution_is_rejected() -> None:
    samples, run, sequence = _world_and_run()
    foreign = samples[0].model_copy(
        update={"dataset_identity_fingerprint": "f" * 64}
    )
    forged = build_canonical_sequence(
        research_run_id=run.research_run_id,
        samples=(foreign, samples[1]),
        event_partition_proof=EventPartitionProof(
            total_source_events=4, consumed_events=4, excluded_events=0
        ),
    )
    verdict = evaluate_producer_legality(
        run=run, sequence=forged, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_IDENTITY_SAMPLE_MISMATCH in verdict.blockers


def test_non_authoritative_provenance_is_rejected() -> None:
    samples, run, sequence = _world_and_run(count=1)
    paper = _with_provenance(samples[0], "PAPER_SIMULATION")
    forged = _forge(sequence, (paper,))
    verdict = evaluate_producer_legality(
        run=run, sequence=forged, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_PROVENANCE_NOT_AUTHORITATIVE in verdict.blockers
    assert REASON_PROVENANCE_MIXED not in verdict.blockers


def test_mixed_provenance_in_one_sequence_is_rejected() -> None:
    samples, run, sequence = _world_and_run()
    paper = _with_provenance(samples[1], "PAPER_SIMULATION")
    forged = _forge(sequence, (samples[0], paper))
    verdict = evaluate_producer_legality(
        run=run, sequence=forged, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_PROVENANCE_MIXED in verdict.blockers
    assert REASON_PROVENANCE_NOT_AUTHORITATIVE in verdict.blockers


def test_duplicate_sample_identity_is_rejected() -> None:
    from sigforge.contracts.canonical_sequence import CanonicalSequence

    samples, run, _sequence = _world_and_run(count=1)
    duplicated = CanonicalSequence(
        research_run_id=run.research_run_id,
        samples=(samples[0], samples[0]),
        event_partition_proof=EventPartitionProof(
            total_source_events=2, consumed_events=2, excluded_events=0
        ),
    )
    verdict = evaluate_producer_legality(
        run=run, sequence=duplicated, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_DUPLICATE_SAMPLE in verdict.blockers


def test_non_finite_economics_are_rejected() -> None:
    samples, run, sequence = _world_and_run(count=1)
    broken = samples[0].model_copy(update={"net_bps": Decimal("Infinity")})
    forged = _forge(sequence, (broken,))
    verdict = evaluate_producer_legality(
        run=run, sequence=forged, cost_sources=MEASURED_ALL
    )
    assert verdict.available is False
    assert REASON_ECONOMICS_NON_FINITE in verdict.blockers


def test_declared_grouping_rule_leaves_each_unclosed_entry_as_its_own_leg() -> None:
    """The declared chronological rule is 1 buy : 1 sell - add_position does not
    merge into one lifecycle."""
    from sigforge.application.economic_lifecycle import group_fills_chronologically

    fills = (
        _fill("e1", ts="2026-03-01T00:00:00Z", price="100", amount="1", fee="0.10"),
        _fill("e2", ts="2026-03-01T01:00:00Z", price="102", amount="1", fee="0.20"),
        _fill(
            "x1",
            side="sell",
            ts="2026-03-01T06:00:00Z",
            price="105",
            amount="2",
            fee="0.30",
        ),
    )
    legs = group_fills_chronologically(fills)
    assert len(legs) == 2
    assert legs[0].entry_fill_ids == ("e1",)
    assert legs[0].exit_fill_ids == ("x1",)
    assert legs[1].entry_fill_ids == ("e2",)
    assert legs[1].exit_fill_ids == ()


def test_empty_leg_declaration_yields_an_excluded_sample_never_a_dropped_fill() -> None:
    fills, proof = build_samples_and_partition(
        fills=(
            _fill("e1", ts="2026-03-02T00:00:00Z", price="100", amount="1", fee="0.10"),
            _fill("e2", ts="2026-03-02T01:00:00Z", price="102", amount="1", fee="0.20"),
            _fill(
                "x1",
                side="sell",
                ts="2026-03-02T06:00:00Z",
                price="105",
                amount="2",
                fee="0.30",
            ),
        ),
        legs=(
            FillLegSpec(
                entry_fill_ids=("e1", "e2"), exit_fill_ids=("x1",), **NO_COST
            ),
        ),
        binding=_binding(),
    )
    assert [sample.state for sample in fills] == ["COMPLETE"]
    assert proof.consumed_events + proof.excluded_events == proof.total_source_events


def test_multi_fill_legs_aggregate_by_vwap_and_sum_fees() -> None:
    fills = (
        _fill("e1", ts="2026-03-01T00:00:00Z", price="100", amount="1", fee="0.10"),
        _fill("e2", ts="2026-03-01T01:00:00Z", price="102", amount="1", fee="0.20"),
        _fill(
            "x1",
            side="sell",
            ts="2026-03-01T06:00:00Z",
            price="105",
            amount="2",
            fee="0.30",
        ),
    )
    sample = build_sample_from_fills(
        entry_fills=fills[:2], exit_fills=fills[2:], binding=_binding(), **NO_COST
    )
    assert sample.state == "COMPLETE"
    assert sample.entry_event.qty == Decimal("2")
    assert sample.entry_event.price_vwap == Decimal("101")
    assert sample.fee == Decimal("0.60")
    assert sample.net_bps is not None and Decimal(sample.net_bps).is_finite()
    assert sample.entry_event.components == ("e1", "e2")


# ---------------------------------------------------------------------------
# RUNTIME INPUT AUDIT
# ---------------------------------------------------------------------------


def test_runtime_audit_reports_the_observed_blockers() -> None:
    """The two real fills: both entries, no fee, no exit - exactly as stored."""
    fills = (
        parse_execution_fill(
            {
                "fill_id": "23271204159:1",
                "symbol": "BTC/USDT",
                "side": "buy",
                "amount": "0.0011",
                "price": "66183.1",
                "filled_at": "2026-07-22T03:14:20.000429+00:00",
                "fee_usdt": None,
            }
        ),
        parse_execution_fill(
            {
                "fill_id": "23291391107:1",
                "symbol": "BTC/USDT",
                "side": "buy",
                "amount": "0.0011",
                "price": "65929.4",
                "filled_at": "2026-07-22T05:48:00.136565+00:00",
                "fee_usdt": None,
            }
        ),
    )
    audit = audit_runtime_fill_store(fills, fill_store_columns=RUNTIME_FILL_COLUMNS)
    assert audit.fill_count == 2
    assert audit.entry_fill_count == 2
    assert audit.exit_fill_count == 0
    assert audit.fills_missing_fee == 2
    assert audit.closed_leg_possible is False
    # the columns exist, but no row carries a value: a column is never a value
    assert audit.cost_columns_present == ("fee_usdt", "arrival_slippage_bps")
    assert audit.cost_columns_absent == ()
    assert audit.cost_components_without_column == ("funding",)
    assert audit.cost_value_counts == {"fee": 0, "funding": 0, "slippage": 0}
    assert audit.observed_cost_sources.fee == COST_SOURCE_UNKNOWN
    assert audit.observed_cost_sources.funding == COST_SOURCE_UNKNOWN
    assert audit.observed_cost_sources.slippage == COST_SOURCE_UNKNOWN
    assert REASON_LIFECYCLE_UNCLOSED in audit.blockers
    assert REASON_SAMPLE_FAILED in audit.blockers
    assert REASON_COST_SOURCE_UNKNOWN in audit.blockers


def test_runtime_audit_with_no_fills_is_fail_closed() -> None:
    audit = audit_runtime_fill_store((), fill_store_columns=RUNTIME_FILL_COLUMNS)
    assert audit.fill_count == 0
    assert audit.closed_leg_possible is False
    assert REASON_NO_INPUT_FILLS in audit.blockers


def test_runtime_audit_never_claims_an_absent_capability() -> None:
    """With only price columns present, every cost component is UNKNOWN."""
    audit = audit_runtime_fill_store(
        (_fill("e1", ts="2026-04-01T00:00:00Z"),),
        fill_store_columns=("fill_id", "symbol", "side", "amount", "price", "filled_at"),
    )
    assert audit.cost_columns_present == ()
    assert audit.cost_columns_absent == ("fee_usdt", "arrival_slippage_bps")
    assert audit.cost_components_without_column == ("funding",)
    assert audit.observed_cost_sources.fee == COST_SOURCE_UNKNOWN
    assert audit.observed_cost_sources.funding == COST_SOURCE_UNKNOWN
    assert audit.observed_cost_sources.slippage == COST_SOURCE_UNKNOWN


def test_runtime_audit_claims_a_measured_source_only_with_real_values() -> None:
    """A fee / arrival-slippage value present in a row is what claims a source."""
    row = {
        "fill_id": "e1",
        "symbol": "BTC/USDT",
        "side": "buy",
        "amount": "1",
        "price": "100",
        "filled_at": "2026-09-20T00:00:00Z",
        "fee_usdt": "0.05",
        "arrival_slippage_bps": "1.25",
    }
    audit = audit_runtime_fill_store(
        (parse_execution_fill(row),), fill_store_columns=RUNTIME_FILL_COLUMNS
    )
    assert audit.cost_value_counts == {"fee": 1, "funding": 0, "slippage": 1}
    assert audit.observed_cost_sources.fee == "MEASURED_FILL_STORE"
    assert audit.observed_cost_sources.slippage == "MEASURED_VENUE_EXECUTION"
    # realized funding can never come from the fill store, whatever exists there
    assert audit.observed_cost_sources.funding == COST_SOURCE_UNKNOWN
    assert audit.cost_components_without_column == ("funding",)


# ---------------------------------------------------------------------------
# BOUNDARY / NO SIDE EFFECT
# ---------------------------------------------------------------------------


def test_gate_module_imports_no_store_authority_or_execution_module() -> None:
    module = importlib.import_module("sigforge.application.economic_producer_gate")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    top_level: set[str] = set()
    for node in tree.body:
        if isinstance(node, ast.Import):
            top_level.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            top_level.add(node.module)
    forbidden = (
        "ledger",
        "evidence_package",
        "evidence_validation",
        "research_certification",
        "qualification",
        "measured_edge",
        "layer5_execution",
        "economic_lifecycle",
        "repository",
    )
    assert sorted(n for n in top_level if any(f in n for f in forbidden)) == []


def test_evaluating_legality_has_no_side_effect(tmp_path, monkeypatch) -> None:
    _samples, run, sequence = _world_and_run()
    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    verdict = evaluate_producer_legality(
        run=run, sequence=sequence, cost_sources=MEASURED_ALL
    )
    assert verdict.available is True
    assert list(workdir.rglob("*")) == []
    assert not (workdir / "data").exists()
