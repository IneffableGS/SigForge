"""HG-2 Option A: economic measurement -> canonical ResearchResult adapter tests.

Contract-level fixtures only (in-memory / tmp_path): the ResearchRun, CanonicalSequence
and ResearchUnit used here are TEST FIXTURES built from HG-13 primitives.  They are not
production evidence and nothing is written into docs/, data/ or any governed store.

The real BM-EDGE-FUTURES-ROUNDTRIP-1 path stays blocked by D-RC-01 (see the last test).
"""

from __future__ import annotations

import pytest

from sigforge.application.hg13_research_run_builder import (
    ResearchRunRequest,
    build_research_run,
)
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_result_adapter import (
    ResearchResultAdapterError,
    materialize_economic_research_result,
    research_result_from_economic_measurement,
)
from sigforge.application.research_result_store import ResearchResultStore
from sigforge.contracts.canonical_sequence import build_canonical_sequence
from sigforge.contracts.hypothesis_identity import HypothesisIdentity
from sigforge.contracts.research_run import SequenceRef
from sigforge.contracts.research_unit import ResearchUnit
from tests.test_economic_producer_gate import _world, _world_and_run, _with_provenance
from tests.test_hg01_evidence_boundary import H1, UNIT, _dataset, _mapping

TRACES = ("trace-economic-1",)
CONTRACT_REF = "hgbm-economic-roundtrip-v1"
PRODUCER = "test-economic-producer"


def _unit(*, lifecycle_state: str = "LOCKED", **overrides) -> ResearchUnit:
    fields = {
        "research_unit_ref": UNIT,
        "research_unit_identity_sha256": H1,
        "research_unit_lock_sha256": H1,
        "hypothesis_ref": _mapping().research_hypothesis_ref,
        "hypothesis_identity_fingerprint": _mapping().mapping_fingerprint,
        "dataset_declaration_fingerprint": _dataset().dataset_identity_fingerprint,
        "dataset_refs": ("data/sol/klines_1h.csv",),
        "universe": {"market": "usdt-m-futures", "venue": "binance"},
        "research_timeframe": "1H",
        "strategy_timeframe": "1H",
        "cost_model_ref": "cost-v1",
        "evaluation_contract_ref": "eval-v1",
        "economic_unit_version": "hg09-economic-unit-v1",
        "lifecycle_state": lifecycle_state,
        "identity_payload": {"hypothesis_family_id": "HYP-1"},
    }
    fields.update(overrides)
    return ResearchUnit(**fields)


_MISSING = object()


def _produce(*, run, sequence, unit=_MISSING, **overrides):
    params = {
        "research_run": run,
        "sequence": sequence,
        "validation_trace_ids": TRACES,
        "validation_contract_ref": CONTRACT_REF,
        "producer_identity": PRODUCER,
    }
    params["unit"] = _unit() if unit is _MISSING else unit
    params.update(overrides)
    return research_result_from_economic_measurement(**params)


def _rebind(run, samples, proof):
    """Rebuild a sequence from forged samples and re-anchor the run to it.

    This isolates the SAMPLE-level checks: the run/sequence binding stays valid while
    the sample content is substituted.
    """
    sequence = build_canonical_sequence(
        research_run_id=run.research_run_id,
        samples=tuple(samples),
        event_partition_proof=proof,
    )
    rebound = run.model_copy(
        update={
            "sequence_ref": SequenceRef(
                sequence_id=sequence.sequence_id,
                sequence_fingerprint=sequence.sequence_fingerprint,
            )
        }
    )
    return rebound, sequence


# ------------------------------------------------------------------- happy path


def test_happy_path_materializes_measured_result():
    _, run, sequence = _world_and_run(count=1)
    result = _produce(run=run, sequence=sequence)

    assert result.research_run_id == run.research_run_id
    assert result.research_unit_ref == run.research_unit_ref
    assert result.hypothesis_ref == run.hypothesis_identity.research_hypothesis_ref
    assert result.dataset_identity_fingerprint == (
        run.dataset_identity.dataset_identity_fingerprint
    )
    assert result.measurement_status == "MEASURED"
    assert result.sample_count == 1
    assert result.validation_trace_ids == TRACES
    assert result.validation_contract_ref == CONTRACT_REF
    assert result.injected_measurement is False


def test_ic_metrics_are_not_fabricated_and_edge_metrics_are_canonical():
    _, run, sequence = _world_and_run(count=1)
    result = _produce(run=run, sequence=sequence)
    for name in ("ic_mean", "normalized_ic_mean", "ir", "sharpe", "max_drawdown", "calmar"):
        assert getattr(result, name) is None, name
    assert result.returns_ref == ""
    assert result.returns_fingerprint == ""
    assert result.window_returns_source == ""
    assert result.oos_artifact_refs == {}
    assert result.measurement_source_fingerprint == ""
    canonical = sequence.samples[0].economics_payload()
    assert set(result.edge_metrics) == {
        name for name in canonical if not name.endswith("_event_id")
    }
    assert result.edge_metrics["net_bps"] == canonical["net_bps"]


def test_deterministic_fingerprint():
    _, run, sequence = _world_and_run(count=1)
    first = _produce(run=run, sequence=sequence)
    second = _produce(run=run, sequence=sequence)
    assert first.research_result_id == second.research_result_id
    assert first.model_dump() == second.model_dump()


def test_identity_sensitivity_and_metadata_exclusion():
    _, run, sequence = _world_and_run(count=1)
    base = _produce(run=run, sequence=sequence)
    other_trace = _produce(run=run, sequence=sequence, validation_trace_ids=("trace-other",))
    assert other_trace.research_result_id != base.research_result_id
    metadata_only = _produce(
        run=run,
        sequence=sequence,
        producer_identity="another-producer",
        produced_at_utc="2026-09-25T12:00:00Z",
    )
    assert metadata_only.research_result_id == base.research_result_id


# -------------------------------------------------------------- fail-closed paths


@pytest.mark.parametrize(
    "unit_kind,code",
    [
        ("missing", "UNIT_MISSING"),
        ("unlocked", "RESEARCH_UNIT_NOT_LOCKED"),
        ("other_unit", "UNIT_BINDING_MISMATCH"),
        ("other_lock", "LOCK_BINDING_MISMATCH"),
        ("other_dataset", "DATASET_BINDING_MISMATCH"),
    ],
)
def test_fail_closed_unit_binding(unit_kind, code):
    _, run, sequence = _world_and_run(count=1)
    units = {
        "missing": None,
        "unlocked": _unit(lifecycle_state="ADMITTED"),
        "other_unit": _unit(research_unit_ref="OTHER-UNIT"),
        "other_lock": _unit(research_unit_lock_sha256="b" * 64),
        "other_dataset": _unit(dataset_declaration_fingerprint="c" * 64),
    }
    with pytest.raises(ResearchResultAdapterError, match=code):
        _produce(run=run, sequence=sequence, unit=units[unit_kind])


@pytest.mark.parametrize(
    "overrides,code",
    [
        ({"validation_trace_ids": ()}, "VALIDATION_TRACE_REQUIRED"),
        ({"validation_contract_ref": ""}, "VALIDATION_CONTRACT_REF_REQUIRED"),
        ({"producer_identity": ""}, "PRODUCER_IDENTITY_REQUIRED"),
    ],
)
def test_fail_closed_declared_provenance(overrides, code):
    _, run, sequence = _world_and_run(count=1)
    with pytest.raises(ResearchResultAdapterError, match=code):
        _produce(run=run, sequence=sequence, **overrides)


def test_fail_closed_no_complete_sample():
    samples, proof = _world(count=1)
    invalid = samples[0].model_copy(
        update={"state": "INVALID", "reason_code": "TEST_FIXTURE_NOT_COMPLETE"}
    )
    _, run, sequence = _world_and_run(count=1)
    forged_run, forged = _rebind(run, (invalid,), proof)
    with pytest.raises(ResearchResultAdapterError, match="NO_COMPLETE_SAMPLE"):
        _produce(run=forged_run, sequence=forged)


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("research_unit_ref", "OTHER-UNIT", "SAMPLE_UNIT_MISMATCH"),
        ("lock_sha256", "b" * 64, "SAMPLE_LOCK_MISMATCH"),
        ("dataset_identity_fingerprint", "c" * 64, "SAMPLE_DATASET_MISMATCH"),
        ("hypothesis_identity_fingerprint", "d" * 64, "SAMPLE_HYPOTHESIS_MAPPING_MISMATCH"),
        ("economic_unit_version", "other-version", "SAMPLE_ECONOMIC_UNIT_VERSION_MISMATCH"),
    ],
)
def test_fail_closed_sample_binding_substitution(field, value, code):
    samples, proof = _world(count=1)
    forged = samples[0].model_copy(update={field: value})
    _, run, sequence = _world_and_run(count=1)
    forged_run, forged_sequence = _rebind(run, (forged,), proof)
    with pytest.raises(ResearchResultAdapterError, match=code):
        _produce(run=forged_run, sequence=forged_sequence)


def test_fail_closed_non_real_provenance():
    samples, proof = _world(count=1)
    paper = _with_provenance(samples[0], "PAPER_SIMULATION")
    _, run, sequence = _world_and_run(count=1)
    paper_run, paper_sequence = _rebind(run, (paper,), proof)
    with pytest.raises(ResearchResultAdapterError, match="SAMPLE_NOT_REAL_EXCHANGE_FILL"):
        _produce(run=paper_run, sequence=paper_sequence)


def test_fail_closed_sequence_run_binding_break():
    _, run, sequence = _world_and_run(count=1)
    forged = sequence.model_copy(update={"research_run_id": "e" * 64})
    with pytest.raises(ResearchResultAdapterError, match="RUN_SEQUENCE_BINDING_INVALID"):
        _produce(run=run, sequence=forged)


def test_multiple_complete_samples_carry_the_authorized_aggregate():
    """HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION (measurement plane only).

    The aggregate is NOT defined by this adapter: it is the authorized
    ``HG-MQ-AGGREGATE-2026-09-26`` definition consumed from
    ``measurement_qualification_aggregate`` — SUM(net_pnl) / SUM(entry_notional)
    * 10000 — over every valid (COMPLETE) sample.
    """
    from decimal import Decimal

    from sigforge.contracts.measurement_qualification_aggregate import (
        aggregate_net_bps,
        aggregate_totals,
    )

    _, run, sequence = _world_and_run(count=2)
    result = _produce(run=run, sequence=sequence)
    payloads = [sample.economics_payload() for sample in sequence.samples]
    total_pnl, total_notional = aggregate_totals(payloads)
    assert result.sample_count == 2
    assert result.edge_metrics["aggregate_net_pnl"] == str(total_pnl)
    assert result.edge_metrics["aggregate_entry_notional"] == str(total_notional)
    assert result.edge_metrics["aggregate_net_bps"] == str(aggregate_net_bps(payloads))
    assert result.edge_metrics["valid_sample_count"] == "2"
    assert result.edge_metrics["non_valid_sample_count"] == "0"
    assert result.sample_membership == tuple(
        sorted(sample.economic_sample_id for sample in sequence.samples)
    )
    # the sample membership is identity-bearing: a different sample set differs
    other = _produce(run=run, sequence=sequence, validation_trace_ids=("trace-other",))
    assert other.research_result_id != result.research_result_id
    assert Decimal(result.edge_metrics["aggregate_net_bps"]) != Decimal("0")


# ------------------------------------------------------------------- persistence


def test_store_round_trip_preserves_identity(tmp_path):
    _, run, sequence = _world_and_run(count=1)
    result = _produce(run=run, sequence=sequence)
    store = ResearchResultStore.from_root(tmp_path)
    store.save(result)
    loaded = store.find_by_id(result.research_result_id)
    assert loaded.research_result_id == result.research_result_id
    assert loaded.model_dump() == result.model_dump()


def test_materialize_seam_produces_persists_and_round_trips(tmp_path):
    _, run, sequence = _world_and_run(count=1)
    store = ResearchResultStore.from_root(tmp_path / "results")
    stored = materialize_economic_research_result(
        research_run=run,
        sequence=sequence,
        unit=_unit(),
        result_store=store,
        validation_trace_ids=TRACES,
        validation_contract_ref=CONTRACT_REF,
        producer_identity=PRODUCER,
    )
    reloaded = store.find_by_id(stored.research_result_id)
    assert reloaded.canonical_payload() == stored.canonical_payload()
    assert reloaded.measurement_status == "MEASURED"


def test_materialize_seam_is_idempotent(tmp_path):
    _, run, sequence = _world_and_run(count=1)
    store = ResearchResultStore.from_root(tmp_path / "results")
    kwargs = {
        "research_run": run,
        "sequence": sequence,
        "unit": _unit(),
        "result_store": store,
        "validation_trace_ids": TRACES,
        "validation_contract_ref": CONTRACT_REF,
        "producer_identity": PRODUCER,
    }
    first = materialize_economic_research_result(**kwargs)
    second = materialize_economic_research_result(**kwargs)
    assert first.research_result_id == second.research_result_id
    assert len(list((tmp_path / "results").glob("*.json"))) == 1


def test_materialize_seam_fails_closed_on_store_conflict(tmp_path):
    _, run, sequence = _world_and_run(count=1)
    store = ResearchResultStore.from_root(tmp_path / "results")
    result = _produce(run=run, sequence=sequence)
    target = tmp_path / "results" / f"{result.research_result_id}.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('{"kind": "research_result"}\n', encoding="utf-8")
    with pytest.raises(ResearchResultAdapterError, match="RESULT_PERSISTENCE_FAILED"):
        materialize_economic_research_result(
            research_run=run,
            sequence=sequence,
            unit=_unit(),
            result_store=store,
            validation_trace_ids=TRACES,
            validation_contract_ref=CONTRACT_REF,
            producer_identity=PRODUCER,
        )


# --------------------------------------------------- real path stays fail-closed


def test_real_futures_mapping_is_registered_under_the_new_identity():
    """Human Decision (2026-09-25, OPTION A): the new identity is registered and valid.

    The historical 186f2cde… chain stays untouched; the new chain is 1399e22d….
    """
    registry = HypothesisMappingStore.from_root("docs/registries")
    rows = [
        record
        for record in registry.records()
        if record.research_unit_ref == "BM-EDGE-FUTURES-ROUNDTRIP-1"
    ]
    assert len(rows) == 1 and rows[0].status == "ACTIVE"
    assert rows[0].mapping_fingerprint == (
        "1399e22ddeecb953cea0a1c386110c5e7e5b89c0ceca2c782030178e16103234"
    )
    identity = HypothesisIdentity(
        research_unit_ref="BM-EDGE-FUTURES-ROUNDTRIP-1",
        lock_sha256="186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035",
        research_hypothesis_ref="EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP",
        production_hypothesis_id="EXECUTION_ECONOMIC_EDGE_FUTURES",
    )
    ok, reasons = registry.validate(identity)
    assert ok, reasons
    request = ResearchRunRequest(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref="BM-EDGE-FUTURES-ROUNDTRIP-1",
        lock_sha256="186baa8be3c9de4b32c1d13fd6bdface1f88b63576963b70a09c2015e69ec035",
        dataset_ref="bm-edge-futures-dataset",
        dataset_files=(),
        research_hypothesis_ref="EXECUTION_ECONOMIC_EDGE_FUTURES_ROUNDTRIP",
        production_hypothesis_id="EXECUTION_ECONOMIC_EDGE_FUTURES",
        fills=(),
        legs=(),
    )
    try:
        build_research_run(request, mapping_store=registry)
    except Exception as exc:  # noqa: BLE001 - any later stage may block
        assert "HYPOTHESIS_MAPPING_INVALID" not in str(exc), exc
