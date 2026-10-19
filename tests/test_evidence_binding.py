"""DEC-CERTAUTH section 10 - canonical EvidencePackage binding tests.

Every fixture in this file is a **synthetic contract test fixture**: in-memory
HG-13 objects plus a per-test ``tmp_path`` ``EvaluationLedger``. It is NOT
production evidence, it is never visible to a production loader, and no
production artifact (evidence package, qualification result, certification
decision) is written.
"""

from __future__ import annotations

import ast
import importlib
import re
from decimal import Decimal
from pathlib import Path
from datetime import datetime, timedelta, timezone

import pytest

from sigforge.application.economic_lifecycle import (
    FillLegSpec,
    RealFill,
    SampleBinding,
    build_samples_and_partition,
    parse_execution_fill,
)
from sigforge.application.evidence_binding import (
    BINDING_FINGERPRINT_TARGET,
    CERTIFICATION_DECISION_EVIDENCE_FINGERPRINT_BINDS,
    REASON_BINDING_FINGERPRINT,
    REASON_INHOMOGENEOUS_AGGREGATION,
    REASON_LEDGER_MISSING,
    REASON_NO_COMPLETE_SAMPLE,
    REASON_PACKAGE_DATASET_IDENTITY,
    REASON_PACKAGE_HYPOTHESIS_IDENTITY,
    REASON_PACKAGE_RUN_IDENTITY,
    REASON_PACKAGE_SAMPLE_COUNT,
    REASON_RUN_SEQUENCE_BINDING,
    REASON_TRACE_DUPLICATE,
    REASON_TRACE_IDENTITY_MISMATCH,
    REASON_TRACE_UNRESOLVED,
    build_canonical_economic_binding,
    produce_bound_evidence_package,
    verify_canonical_economic_binding,
)
from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_run_store import verify_run_binding
from sigforge.contracts.canonical_sequence import (
    EventPartitionProof,
    build_canonical_sequence,
)
from sigforge.contracts.dataset_identity import DatasetFileEntry, DatasetIdentity
from sigforge.contracts.evidence_package import (
    FINGERPRINT_TARGET as PACKAGE_FINGERPRINT_TARGET,
)
from sigforge.contracts.evidence_package import EvidencePackage
from sigforge.contracts.hypothesis_identity import (
    HypothesisIdentity,
    HypothesisMappingRecord,
)
from sigforge.contracts.research_run import (
    ResearchRun,
    SequenceRef,
    compute_research_run_id,
)
from sigforge.layer7_evolution.alpha.evidence_validation import validate_alpha_evidence
from sigforge.layer7_evolution.ledger import EvaluationLedger

LOCK = "a" * 64
DATASET_FILE_SHA = "b" * 64
OTHER_DATASET_FILE_SHA = "d" * 64
OTHER_LOCK = "e" * 64
UNIT = "RG-S10-BINDING"
HYP = "SEQ-DIR-3"
PROD = "H01"
OTHER_PROD = "H02"
UNIT_VERSION = "hg09-economic-unit-v1"
HORIZON = 6
EVIDENCE_TYPE = "DIRECTIONAL_TRADE_EDGE"
NO_COST = dict(slippage=Decimal("0.10"), funding=Decimal("0.05"))

_CANONICAL_IDENTITY_KEYS = (
    "research_run_id",
    "run_fingerprint",
    "sequence_fingerprint",
    "dataset_identity_fingerprint",
    "hypothesis_identity_fingerprint",
    "economic_unit_version",
)


# ---------------------------------------------------------------------------
# synthetic fixtures
# ---------------------------------------------------------------------------


def _fill(
    fill_id: str,
    *,
    side: str = "buy",
    ts: str,
    price: str = "100",
    fee: str | None = "0.1",
) -> RealFill:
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


def _dataset(*, file_sha: str = DATASET_FILE_SHA, lock: str = LOCK) -> DatasetIdentity:
    return DatasetIdentity(
        dataset_ref="binance-usdm-1h",
        lock_sha256=lock,
        files=(DatasetFileEntry(path="data/sol/klines_1h.csv", sha256=file_sha, bytes=10),),
    )


def _mapping(*, unit: str = UNIT, production: str = PROD, lock: str = LOCK) -> HypothesisIdentity:
    return HypothesisIdentity.from_record(
        HypothesisMappingRecord(
            research_unit_ref=unit,
            lock_sha256=lock,
            research_hypothesis_ref=HYP,
            production_hypothesis_id=production,
            effective_version="v1",
        )
    )


def _samples(
    *,
    count: int = 2,
    exit_prices: list[str] | None = None,
    cost: bool = True,
    dataset: DatasetIdentity | None = None,
    mapping: HypothesisIdentity | None = None,
    lock: str = LOCK,
    unit: str = UNIT,
    leg_prefix: str = "",
):
    dataset = dataset or _dataset(lock=lock)
    mapping = mapping or _mapping(unit=unit, lock=lock)
    prices = exit_prices or ["105", "106", "104", "105.5", "106.5", "104.5"] * 4
    fills: list[RealFill] = []
    legs: list[FillLegSpec] = []
    for index in range(count):
        entry_id = f"{leg_prefix}e{index}"
        exit_id = f"{leg_prefix}x{index}"
        fills.append(_fill(
            entry_id,
            ts=(datetime(2026, 1, 1, tzinfo=timezone.utc)
                + timedelta(days=index)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        ))
        fills.append(
            _fill(
                exit_id,
                side="sell",
                ts=(datetime(2026, 1, 1, tzinfo=timezone.utc)
                    + timedelta(days=index, hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ"),
                price=prices[index % len(prices)],
            )
        )
        legs.append(
            FillLegSpec(
                entry_fill_ids=(entry_id,),
                exit_fill_ids=(exit_id,),
                **(NO_COST if cost else {}),
            )
        )
    binding = SampleBinding(
        research_unit_ref=unit,
        lock_sha256=lock,
        dataset_identity_fingerprint=dataset.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=mapping.mapping_fingerprint,
        economic_unit_version=UNIT_VERSION,
    )
    return build_samples_and_partition(
        fills=tuple(fills), legs=tuple(legs), binding=binding
    )


def _run_and_sequence(
    *,
    samples,
    proof,
    dataset: DatasetIdentity | None = None,
    mapping: HypothesisIdentity | None = None,
    lock: str = LOCK,
    unit: str = UNIT,
    run_kind: str = "RESEARCH_DECLARATION",
):
    dataset = dataset or _dataset(lock=lock)
    mapping = mapping or _mapping(unit=unit, lock=lock)
    run_id = compute_research_run_id(
        run_kind=run_kind,
        research_unit_ref=unit,
        lock_sha256=lock,
        dataset_identity_fingerprint=dataset.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=mapping.mapping_fingerprint,
        economic_unit_version=UNIT_VERSION,
    )
    sequence = build_canonical_sequence(
        research_run_id=run_id, samples=samples, event_partition_proof=proof
    )
    run = ResearchRun(
        run_kind=run_kind,
        research_unit_ref=unit,
        lock_sha256=lock,
        dataset_identity=dataset,
        hypothesis_identity=mapping,
        economic_unit_version=UNIT_VERSION,
        sequence_ref=SequenceRef(
            sequence_id=sequence.sequence_id,
            sequence_fingerprint=sequence.sequence_fingerprint,
        ),
    )
    return run, sequence


def _complete_series(sequence) -> list[Decimal]:
    return [
        sample.net_bps
        for sample in sorted(sequence.samples, key=lambda item: item.economic_sample_id)
        if sample.state == "COMPLETE"
    ]


def _row(
    run,
    sequence,
    *,
    trace_id: str,
    sample_n: int | None = None,
    horizon: int = HORIZON,
    evidence_type: str = EVIDENCE_TYPE,
    window_returns: list[float] | None = None,
    **overrides,
) -> dict:
    """A synthetic canonical ``alpha_validation`` payload (never production)."""
    complete = [s for s in sequence.samples if s.state == "COMPLETE"]
    payload = {
        "hypothesis_id": run.hypothesis_identity.production_hypothesis_id,
        "measurement_source": "measured",
        "window_returns": window_returns
        if window_returns is not None
        else [float(value) for value in _complete_series(sequence)],
        "window_returns_source": "directional_trade_round_trip_v1",
        "sample_n": len(complete) if sample_n is None else sample_n,
        "horizon": str(horizon),
        "timestamp": "2026-09-19T00:00:00+00:00",
        "evidence_type": evidence_type,
        "_evidence_trace_id": trace_id,
        "research_run_id": run.research_run_id,
        "run_fingerprint": run.run_fingerprint,
        "sequence_id": sequence.sequence_id,
        "sequence_fingerprint": sequence.sequence_fingerprint,
        "dataset_identity_fingerprint": run.dataset_identity.dataset_identity_fingerprint,
        "hypothesis_identity_fingerprint": run.hypothesis_identity.mapping_fingerprint,
        "economic_unit_version": run.economic_unit_version,
    }
    payload.update(overrides)
    return payload


def _ledger(tmp_path, payloads: tuple[dict, ...], *, name: str = "ledger.db") -> EvaluationLedger:
    ledger = EvaluationLedger(tmp_path / name)
    for payload in payloads:
        ledger.append(
            trace_id=str(payload["_evidence_trace_id"]),
            symbol="SOL/USDT",
            kind="alpha_validation",
            payload=payload,
        )
    return ledger


def _package(
    run,
    sequence,
    *,
    trace_ids: tuple[str, ...],
    horizon: int = HORIZON,
    **overrides,
) -> EvidencePackage:
    base = dict(
        research_run_id=run.research_run_id,
        hypothesis_id=run.hypothesis_identity.production_hypothesis_id,
        candidate_id="cand-s10",
        research_unit_id=run.research_unit_ref,
        preregistration_lock_sha256=run.lock_sha256,
        measurement_source="measured",
        window_returns_source="directional_trade_round_trip_v1",
        alpha_validation_trace_ids=trace_ids,
        dataset_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
        evidence_gate_passed=True,
        sample_count=len([s for s in sequence.samples if s.state == "COMPLETE"]),
        net_edge_bps=465.0,
        net_ci_low_bps=460.0,
        horizon=horizon,
        producer_identity="s10-test-producer",
        produced_at_utc="2026-09-19T00:00:00Z",
    )
    base.update(overrides)
    return EvidencePackage(**base)


def _fixture(tmp_path, *, count: int = 2, trace_id: str = "trace-s10-1"):
    """One consistent synthetic world: samples, run, sequence, ledger, package."""
    samples, proof = _samples(count=count)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    payload = _row(run, sequence, trace_id=trace_id)
    ledger = _ledger(tmp_path, (payload,))
    package = _package(run, sequence, trace_ids=(trace_id,))
    return run, sequence, ledger, package


def _failure_reasons(*, package, run, sequence, ledger, binding=None) -> tuple[str, ...]:
    """Verify (expecting failure) and return the reasons."""
    verdict = verify_canonical_economic_binding(
        binding=binding,
        package=package,
        run=run,
        sequence=sequence,
        ledger=ledger,
    )
    assert verdict.ok is False
    return verdict.reasons


# ---------------------------------------------------------------------------
# IDENTITY
# ---------------------------------------------------------------------------


def test_same_evidence_yields_the_same_binding_fingerprint(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    first = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    second = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert first is not None and second is not None
    assert first.binding_fingerprint == second.binding_fingerprint
    assert first.binding_fingerprint != package.evidence_fingerprint
    assert first.sample_n == 2
    verdict = verify_canonical_economic_binding(
        binding=first, package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert verdict.ok is True
    assert verdict.binding_fingerprint == first.binding_fingerprint


def test_sample_substitution_changes_the_binding_identity(tmp_path) -> None:
    run_a, sequence_a, ledger_a, package_a = _fixture(tmp_path)
    binding_a = build_canonical_economic_binding(
        package=package_a, run=run_a, sequence=sequence_a, ledger=ledger_a
    )

    # a different COMPLETE sample set (different lifecycle components)
    samples_b, proof_b = _samples(count=2, leg_prefix="b-")
    run_b, sequence_b = _run_and_sequence(samples=samples_b, proof=proof_b)
    ledger_b = _ledger(tmp_path, (_row(run_b, sequence_b, trace_id="trace-s10-b"),), name="b.db")
    package_b = _package(run_b, sequence_b, trace_ids=("trace-s10-b",))
    binding_b = build_canonical_economic_binding(
        package=package_b, run=run_b, sequence=sequence_b, ledger=ledger_b
    )

    assert binding_a is not None and binding_b is not None
    assert binding_b.economic_sample_ids != binding_a.economic_sample_ids
    assert binding_b.binding_fingerprint != binding_a.binding_fingerprint
    # the old binding cannot be replayed against the substituted substrate
    verdict = verify_canonical_economic_binding(
        binding=binding_a, package=package_b, run=run_b, sequence=sequence_b, ledger=ledger_b
    )
    assert verdict.ok is False
    assert REASON_BINDING_FINGERPRINT in verdict.reasons


def test_measurement_substitution_with_same_sample_identity_is_bound(tmp_path) -> None:
    """Same lifecycle / same sample ids, different measured economics."""
    samples, proof = _samples(count=2)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    package = _package(run, sequence, trace_ids=("t-a",))
    base = build_canonical_economic_binding(
        package=package,
        run=run,
        sequence=sequence,
        ledger=_ledger(
            tmp_path, (_row(run, sequence, trace_id="t-a"),), name="same-a.db"
        ),
    )
    samples_b, proof_b = _samples(count=2, exit_prices=["105", "108"])
    _run_b, sequence_b = _run_and_sequence(samples=samples_b, proof=proof_b)
    assert [s.economic_sample_id for s in sequence_b.samples] == [
        s.economic_sample_id for s in sequence.samples
    ]
    assert sequence_b.sequence_id == sequence.sequence_id
    swapped = build_canonical_economic_binding(
        package=package,
        run=run,
        sequence=sequence_b,
        ledger=_ledger(
            tmp_path,
            (_row(run, sequence_b, trace_id="t-a", window_returns=[482.5, 582.5]),),
            name="same-b.db",
        ),
    )
    assert base is not None and swapped is not None
    assert base.net_bps_series != swapped.net_bps_series
    assert base.binding_fingerprint != swapped.binding_fingerprint


def test_run_substitution_fails(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    other_samples, other_proof = _samples(count=2, unit="RG-S10-OTHER")
    other_run, other_sequence = _run_and_sequence(
        samples=other_samples, proof=other_proof, unit="RG-S10-OTHER"
    )
    other = _package(other_run, other_sequence, trace_ids=("trace-s10-1",))
    assert other.research_run_id != run.research_run_id
    reasons = _failure_reasons(
        package=other, run=run, sequence=sequence, ledger=ledger
    )
    assert REASON_PACKAGE_RUN_IDENTITY in reasons


def test_dataset_substitution_fails(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    other_dataset = _dataset(file_sha=OTHER_DATASET_FILE_SHA)
    other = _package(run, sequence, trace_ids=("trace-s10-1",))
    other = EvidencePackage(
        **{
            **other.model_dump(),
            "dataset_fingerprint": other_dataset.dataset_identity_fingerprint,
        }
    )
    assert REASON_PACKAGE_DATASET_IDENTITY in _failure_reasons(
        package=other, run=run, sequence=sequence, ledger=ledger
    )


def test_hypothesis_substitution_fails(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    other = EvidencePackage(**{**package.model_dump(), "hypothesis_id": OTHER_PROD})
    assert other.evidence_fingerprint != package.evidence_fingerprint
    assert REASON_PACKAGE_HYPOTHESIS_IDENTITY in _failure_reasons(
        package=other, run=run, sequence=sequence, ledger=ledger
    )


def test_execution_model_substitution_is_bound(tmp_path) -> None:
    from sigforge.contracts.execution_model_registry import ExecutionModelRef

    samples, proof = _samples(count=2)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    ledger = _ledger(tmp_path, (_row(run, sequence, trace_id="t0"),), name="m0.db")
    package = _package(run, sequence, trace_ids=("t0",))
    base = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert base is not None and base.execution_model_ref_fingerprint == ""

    model = ExecutionModelRef(
        model_id="vwap-v1",
        version="1",
        parameter_fingerprint="1" * 64,
        implementation_fingerprint="2" * 64,
    )
    with_model = run.model_copy(update={"execution_model_ref": model})
    model_sequence = build_canonical_sequence(
        research_run_id=with_model.research_run_id,
        samples=samples,
        event_partition_proof=proof,
    )
    with_model = with_model.model_copy(
        update={
            "sequence_ref": SequenceRef(
                sequence_id=model_sequence.sequence_id,
                sequence_fingerprint=model_sequence.sequence_fingerprint,
            )
        }
    )
    # the run identity itself is content-addressed over the execution model
    assert with_model.research_run_id != run.research_run_id
    assert REASON_PACKAGE_RUN_IDENTITY in _failure_reasons(
        package=package, run=with_model, sequence=model_sequence, ledger=ledger
    )

    model_ledger = _ledger(
        tmp_path,
        (_row(with_model, model_sequence, trace_id="t1"),),
        name="with-model.db",
    )
    bound = build_canonical_economic_binding(
        package=_package(with_model, model_sequence, trace_ids=("t1",)),
        run=with_model,
        sequence=model_sequence,
        ledger=model_ledger,
    )
    assert bound is not None
    assert bound.execution_model_ref_fingerprint == model.ref_fingerprint
    assert bound.binding_fingerprint != base.binding_fingerprint


def test_evidence_type_substitution_is_detected(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    binding = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert binding is not None and binding.evidence_type == EVIDENCE_TYPE

    swapped = _ledger(
        tmp_path, (_row(run, sequence, trace_id="trace-s10-1"),), name="swapped.db"
    )
    rows = swapped.by_kind("alpha_validation")
    assert rows[0]["payload"]["evidence_type"] == EVIDENCE_TYPE

    other = build_canonical_economic_binding(
        package=package,
        run=run,
        sequence=sequence,
        ledger=_ledger(
            tmp_path,
            (
                _row(
                    run,
                    sequence,
                    trace_id="trace-s10-1",
                    evidence_type="CROSS_SECTIONAL_PORTFOLIO",
                ),
            ),
            name="other-type.db",
        ),
    )
    assert other is not None
    assert other.evidence_type == "CROSS_SECTIONAL_PORTFOLIO"
    assert other.binding_fingerprint != binding.binding_fingerprint
    verdict = verify_canonical_economic_binding(
        binding=binding,
        package=package,
        run=run,
        sequence=sequence,
        ledger=_ledger(
            tmp_path,
            (
                _row(
                    run,
                    sequence,
                    trace_id="trace-s10-1",
                    evidence_type="CROSS_SECTIONAL_PORTFOLIO",
                ),
            ),
            name="other-type2.db",
        ),
    )
    assert verdict.ok is False
    assert REASON_BINDING_FINGERPRINT in verdict.reasons


def test_sequence_mutation_without_updated_binding_fails(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    # the same samples, but a different event-partition proof -> new sequence id
    mutated = build_canonical_sequence(
        research_run_id=run.research_run_id,
        samples=sequence.samples,
        event_partition_proof=EventPartitionProof(
            total_source_events=5, consumed_events=5, excluded_events=0
        ),
    )
    assert mutated.sequence_id != sequence.sequence_id
    ok, reasons = verify_run_binding(run, mutated)
    assert ok is False
    assert reasons
    assert REASON_RUN_SEQUENCE_BINDING in _failure_reasons(
        package=package, run=run, sequence=mutated, ledger=ledger
    )


def test_array_order_does_not_change_the_binding_identity(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    second_payload = _row(run, sequence, trace_id="trace-s10-2")
    ledger = _ledger(
        tmp_path, (_row(run, sequence, trace_id="trace-s10-1"), second_payload), name="two.db"
    )
    forward = _package(run, sequence, trace_ids=("trace-s10-1", "trace-s10-2"))
    reverse = _package(run, sequence, trace_ids=("trace-s10-2", "trace-s10-1"))
    assert forward.evidence_fingerprint == reverse.evidence_fingerprint
    a = build_canonical_economic_binding(
        package=forward, run=run, sequence=sequence, ledger=ledger
    )
    b = build_canonical_economic_binding(
        package=reverse, run=run, sequence=sequence, ledger=ledger
    )
    assert a is not None and b is not None
    assert a.binding_fingerprint == b.binding_fingerprint
    assert a.validation_trace_ids == ("trace-s10-1", "trace-s10-2")


# ---------------------------------------------------------------------------
# AGGREGATION / HOMOGENEITY
# ---------------------------------------------------------------------------


def test_compatible_traces_aggregate(tmp_path) -> None:
    run, sequence, _ledger_one, _package_one = _fixture(tmp_path)
    ledger = _ledger(
        tmp_path,
        (
            _row(run, sequence, trace_id="trace-a"),
            _row(run, sequence, trace_id="trace-b"),
        ),
        name="compatible.db",
    )
    package = _package(run, sequence, trace_ids=("trace-a", "trace-b"))
    binding = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert binding is not None
    assert binding.validation_trace_ids == ("trace-a", "trace-b")


def test_incompatible_traces_fail_aggregation(tmp_path) -> None:
    run, sequence, _l, _p = _fixture(tmp_path)
    foreign = _row(run, sequence, trace_id="trace-foreign")
    foreign["research_run_id"] = "f" * 64
    ledger = _ledger(
        tmp_path, (_row(run, sequence, trace_id="trace-a"), foreign), name="mixed.db"
    )
    package = _package(run, sequence, trace_ids=("trace-a", "trace-foreign"))
    assert (
        build_canonical_economic_binding(
            package=package, run=run, sequence=sequence, ledger=ledger
        )
        is None
    )


def test_cross_run_aggregation_fails(tmp_path) -> None:
    run, sequence, _l, _p = _fixture(tmp_path)
    other_samples, other_proof = _samples(count=2, unit="RG-S10-OTHER")
    other_run, other_sequence = _run_and_sequence(
        samples=other_samples, proof=other_proof, unit="RG-S10-OTHER"
    )
    ledger = _ledger(
        tmp_path,
        (
            _row(run, sequence, trace_id="trace-a"),
            _row(other_run, other_sequence, trace_id="trace-b"),
        ),
        name="cross.db",
    )
    package = _package(run, sequence, trace_ids=("trace-a", "trace-b"))
    assert any(
        reason.startswith(REASON_TRACE_IDENTITY_MISMATCH)
        for reason in _failure_reasons(
            package=package, run=run, sequence=sequence, ledger=ledger
        )
    )


def test_inhomogeneous_trace_claims_fail_even_when_each_row_is_complete(tmp_path) -> None:
    """Two rows that each look complete but disagree = homogeneity failure."""
    run, sequence, _l, _p = _fixture(tmp_path)
    first = _row(run, sequence, trace_id="trace-h1")
    second = _row(run, sequence, trace_id="trace-h2")
    second["hypothesis_identity_fingerprint"] = "7" * 64
    second["economic_unit_version"] = "other-unit-version"
    ledger = _ledger(tmp_path, (first, second), name="homogeneity.db")
    package = _package(run, sequence, trace_ids=("trace-h1", "trace-h2"))
    reasons = _failure_reasons(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert REASON_INHOMOGENEOUS_AGGREGATION in reasons


def test_duplicate_trace_ids_fail(tmp_path) -> None:
    run, sequence, _l, _p = _fixture(tmp_path)
    payload = _row(run, sequence, trace_id="trace-dup")
    ledger = _ledger(tmp_path, (payload, payload), name="dup.db")
    package = _package(run, sequence, trace_ids=("trace-dup",))
    assert (
        build_canonical_economic_binding(
            package=package, run=run, sequence=sequence, ledger=ledger
        )
        is None
    )
    repeated = _package(run, sequence, trace_ids=("trace-dup", "trace-dup"))
    verdict = verify_canonical_economic_binding(
        binding=None, package=repeated, run=run, sequence=sequence, ledger=ledger
    )
    assert verdict.ok is False
    assert REASON_TRACE_DUPLICATE in verdict.reasons


def test_missing_trace_fails(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    package = _package(run, sequence, trace_ids=("trace-not-in-ledger",))
    verdict = verify_canonical_economic_binding(
        binding=None, package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert verdict.ok is False
    assert any(
        reason.startswith(REASON_TRACE_UNRESOLVED) for reason in verdict.reasons
    )


def test_trace_that_does_not_match_the_declared_sequence_fails(tmp_path) -> None:
    run, sequence, _l, _p = _fixture(tmp_path)
    payload = _row(run, sequence, trace_id="trace-elsewhere")
    payload["sequence_fingerprint"] = "9" * 64
    payload["sequence_id"] = "9" * 64
    ledger = _ledger(tmp_path, (payload,), name="elsewhere.db")
    package = _package(run, sequence, trace_ids=("trace-elsewhere",))
    verdict = verify_canonical_economic_binding(
        binding=None, package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert verdict.ok is False
    assert any(
        reason.startswith(REASON_TRACE_IDENTITY_MISMATCH) for reason in verdict.reasons
    )


def test_trace_missing_canonical_identity_fails(tmp_path) -> None:
    run, sequence, _l, _p = _fixture(tmp_path)
    payload = _row(run, sequence, trace_id="trace-legacy")
    for key in _CANONICAL_IDENTITY_KEYS:
        payload.pop(key)
    ledger = _ledger(tmp_path, (payload,), name="legacy.db")
    package = _package(run, sequence, trace_ids=("trace-legacy",))
    assert (
        build_canonical_economic_binding(
            package=package, run=run, sequence=sequence, ledger=ledger
        )
        is None
    )


def test_injected_trace_cannot_back_a_binding(tmp_path) -> None:
    run, sequence, _l, _p = _fixture(tmp_path)
    payload = _row(run, sequence, trace_id="trace-injected")
    payload["measurement_source"] = "injected"
    ledger = _ledger(tmp_path, (payload,), name="injected.db")
    package = _package(run, sequence, trace_ids=("trace-injected",))
    assert (
        build_canonical_economic_binding(
            package=package, run=run, sequence=sequence, ledger=ledger
        )
        is None
    )


def test_declared_n_must_equal_the_canonical_complete_sample_count(tmp_path) -> None:
    run, sequence, ledger, _p = _fixture(tmp_path)
    package = _package(run, sequence, trace_ids=("trace-s10-1",), sample_count=60)
    verdict = verify_canonical_economic_binding(
        binding=None, package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert verdict.ok is False
    assert REASON_PACKAGE_SAMPLE_COUNT in verdict.reasons


def test_no_complete_samples_cannot_back_a_binding(tmp_path) -> None:
    samples, proof = _samples(count=2, cost=False)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    ledger = _ledger(tmp_path, (_row(run, sequence, trace_id="t"),), name="failed.db")
    package = _package(run, sequence, trace_ids=("t",), sample_count=1)
    verdict = verify_canonical_economic_binding(
        binding=None, package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert verdict.ok is False
    assert REASON_NO_COMPLETE_SAMPLE in verdict.reasons


# ---------------------------------------------------------------------------
# CANONICALIZATION
# ---------------------------------------------------------------------------


def test_binding_payload_has_no_floats_and_is_deterministic(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    binding = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert binding is not None
    payload = binding.identity_payload()
    assert payload["fingerprint_target"] == BINDING_FINGERPRINT_TARGET
    assert _has_no_float(payload)
    assert all(re.fullmatch(r"-?\d+(\.\d+)?", value) for value in binding.net_bps_series)
    reordered = {key: payload[key] for key in reversed(list(payload))}
    from sigforge.contracts.canonical_serialization import fingerprint

    assert fingerprint(reordered) == binding.binding_fingerprint


def test_metadata_only_change_keeps_the_binding_fingerprint(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    other = EvidencePackage(**{**package.model_dump(), "produced_at_utc": "2030-01-01T00:00:00Z"})
    assert other.evidence_fingerprint == package.evidence_fingerprint
    first = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    second = build_canonical_economic_binding(
        package=other, run=run, sequence=sequence, ledger=ledger
    )
    assert first is not None and second is not None
    assert first.binding_fingerprint == second.binding_fingerprint


def test_unicode_nfc_identifier_is_stable(tmp_path) -> None:
    nfc = "H\u00d3"  # Ó precomposed
    nfd = "HO\u0301"  # O + combining acute
    mapping_nfc = _mapping(production=nfc)
    mapping_nfd = _mapping(production=nfd)
    assert mapping_nfc.production_hypothesis_id == mapping_nfd.production_hypothesis_id
    assert mapping_nfc.mapping_fingerprint == mapping_nfd.mapping_fingerprint
    samples_a, proof_a = _samples(count=2, mapping=mapping_nfc)
    samples_b, proof_b = _samples(count=2, mapping=mapping_nfd)
    run_a, sequence_a = _run_and_sequence(
        samples=samples_a, proof=proof_a, mapping=mapping_nfc
    )
    run_b, sequence_b = _run_and_sequence(
        samples=samples_b, proof=proof_b, mapping=mapping_nfd
    )
    assert run_a.research_run_id == run_b.research_run_id
    assert sequence_a.sequence_id == sequence_b.sequence_id
    assert [s.economic_sample_id for s in samples_a] == [
        s.economic_sample_id for s in samples_b
    ]


def test_null_execution_model_is_representable(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    binding = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert binding is not None
    assert binding.execution_model_ref_fingerprint == ""


def test_package_with_no_trace_ids_is_rejected_by_the_contract() -> None:
    samples, proof = _samples(count=2)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    with pytest.raises(ValueError):
        _package(run, sequence, trace_ids=())


# ---------------------------------------------------------------------------
# PRODUCER-SIDE ENTRY
# ---------------------------------------------------------------------------


def test_producer_side_entry_binds_package_to_run(tmp_path) -> None:
    from datetime import datetime, timezone

    samples, proof = _samples(count=12)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    returns = [float(value / Decimal(10000)) for value in _complete_series(sequence)]
    payload = _row(run, sequence, trace_id="trace-produce", window_returns=returns)
    payload["timestamp"] = datetime.now(timezone.utc).isoformat()
    ledger = _ledger(tmp_path, (payload,), name="produce.db")
    evidence = validate_alpha_evidence(
        payload,
        hypothesis_id=run.hypothesis_identity.production_hypothesis_id,
        expected_horizon=str(HORIZON),
    )
    assert evidence is not None and evidence.evidence_gate_passed is True

    bound = produce_bound_evidence_package(
        evidence=evidence,
        run=run,
        sequence=sequence,
        candidate_id="cand-produced",
        ledger=ledger,
        horizon=HORIZON,
        window_returns_source="directional_trade_round_trip_v1",
    )
    assert bound is not None
    assert bound.package.research_run_id == run.research_run_id
    assert bound.package.dataset_fingerprint == (
        run.dataset_identity.dataset_identity_fingerprint
    )
    assert bound.package.alpha_validation_trace_ids == ("trace-produce",)
    assert bound.binding.sample_n == 12
    verdict = verify_canonical_economic_binding(
        binding=bound.binding,
        package=bound.package,
        run=run,
        sequence=sequence,
        ledger=ledger,
    )
    assert verdict.ok is True


def test_producer_side_entry_fails_closed_without_run(tmp_path) -> None:
    from datetime import datetime, timezone

    samples, proof = _samples(count=12)
    run, sequence = _run_and_sequence(samples=samples, proof=proof)
    payload = _row(run, sequence, trace_id="trace-x")
    payload["timestamp"] = datetime.now(timezone.utc).isoformat()
    payload["window_returns"] = [
        float(value / Decimal(10000)) for value in _complete_series(sequence)
    ]
    evidence = validate_alpha_evidence(
        payload,
        hypothesis_id=run.hypothesis_identity.production_hypothesis_id,
        expected_horizon=str(HORIZON),
    )
    assert evidence is not None
    ledger = _ledger(tmp_path, (payload,), name="norun.db")
    assert (
        produce_bound_evidence_package(
            evidence=evidence,
            run=None,
            sequence=sequence,
            candidate_id="c",
            ledger=ledger,
        )
        is None
    )
    # a run without the bound trace in the ledger also fails closed
    assert (
        produce_bound_evidence_package(
            evidence=evidence,
            run=run,
            sequence=sequence,
            candidate_id="c",
            ledger=_ledger(tmp_path, (), name="empty.db"),
        )
        is None
    )


# ---------------------------------------------------------------------------
# BOUNDARY / NO SIDE EFFECT
# ---------------------------------------------------------------------------


def test_binding_module_imports_no_authority_or_execution_module() -> None:
    module = importlib.import_module("sigforge.application.evidence_binding")
    tree = ast.parse(Path(module.__file__).read_text(encoding="utf-8"))
    imported: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            imported.add(node.module)
    forbidden = (
        "research_certification",
        "certification_decision",
        "qualification_result",
        "measured_edge",
        "certified_candidate",
        "strategy_candidate",
        "production_strategy_registry",
        "layer5_execution",
    )
    assert sorted(name for name in imported if any(f in name for f in forbidden)) == []


def test_building_and_verifying_has_no_side_effect(tmp_path, monkeypatch) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    before = len(ledger.by_kind("alpha_validation"))
    binding = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert binding is not None
    assert (
        verify_canonical_economic_binding(
            binding=binding, package=package, run=run, sequence=sequence, ledger=ledger
        ).ok
        is True
    )
    assert len(ledger.by_kind("alpha_validation")) == before

    workdir = tmp_path / "work"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert list(workdir.rglob("evidence_package*.json")) == []
    assert list(workdir.rglob("qualification_result*.json")) == []
    assert list(workdir.rglob("certification_decision.json")) == []
    assert not (workdir / "data").exists()


def test_missing_ledger_fails_closed_without_creating_one(tmp_path, monkeypatch) -> None:
    run, sequence, _l, package = _fixture(tmp_path)
    workdir = tmp_path / "empty"
    workdir.mkdir()
    monkeypatch.chdir(workdir)
    verdict = verify_canonical_economic_binding(
        binding=None, package=package, run=run, sequence=sequence, ledger=None
    )
    assert verdict.ok is False
    assert REASON_LEDGER_MISSING in verdict.reasons
    assert list(workdir.rglob("*.db")) == []


def test_hypothesis_mapping_store_is_revalidated(tmp_path) -> None:
    run, sequence, ledger, package = _fixture(tmp_path)
    empty = HypothesisMappingStore.from_root(tmp_path / "registries-empty")
    assert (
        build_canonical_economic_binding(
            package=package, run=run, sequence=sequence, ledger=ledger, mapping_store=empty
        )
        is None
    )
    store = HypothesisMappingStore.from_root(tmp_path / "registries")
    store.register(
        HypothesisMappingRecord(
            research_unit_ref=UNIT,
            lock_sha256=LOCK,
            research_hypothesis_ref=HYP,
            production_hypothesis_id=PROD,
            effective_version="v1",
        )
    )
    assert (
        build_canonical_economic_binding(
            package=package, run=run, sequence=sequence, ledger=ledger, mapping_store=store
        )
        is not None
    )


def test_fingerprint_targets_are_distinct_namespaces(tmp_path) -> None:
    """Section 10 definition: the three historical usages are not conflated."""
    run, sequence, ledger, package = _fixture(tmp_path)
    binding = build_canonical_economic_binding(
        package=package, run=run, sequence=sequence, ledger=ledger
    )
    assert binding is not None
    assert CERTIFICATION_DECISION_EVIDENCE_FINGERPRINT_BINDS == PACKAGE_FINGERPRINT_TARGET
    assert binding.evidence_fingerprint == package.evidence_fingerprint
    assert binding.binding_fingerprint not in {
        package.evidence_fingerprint,
        binding.dataset_identity_fingerprint,
        binding.sequence_fingerprint,
        binding.research_run_id,
        binding.run_fingerprint,
    }
    assert binding.validation_trace_ids != (binding.binding_fingerprint,)


def _has_no_float(node) -> bool:
    if isinstance(node, float):
        return False
    if isinstance(node, dict):
        return all(_has_no_float(value) for value in node.values())
    if isinstance(node, (list, tuple)):
        return all(_has_no_float(value) for value in node)
    return True
