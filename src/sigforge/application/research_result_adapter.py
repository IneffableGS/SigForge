"""Canonical ResearchResult producers (pure adapters).

Two planes produce the SAME canonical :class:`ResearchResult` contract:

* ``research_result_from_validation_run`` — the ValidationRun / IC plane (unchanged);
* ``research_result_from_economic_measurement`` — the economic-measurement plane
  (Human Decision HG-2 = Option A, 2026-09-25): ONE real exchange-fill measurement
  (``CanonicalSequence`` + ``EconomicSample``) is projected into the canonical result
  WITHOUT re-deriving identities, without aggregation and without any fabricated field.

Nothing here writes a store, mints an identity, or confers authority: callers persist
through the existing ``ResearchResultStore``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from sigforge.application.research_run_store import verify_run_binding
from sigforge.contracts.measurement_qualification_aggregate import (
    aggregate_net_bps,
    aggregate_totals,
)
from sigforge.contracts.canonical_sequence import CanonicalSequence
from sigforge.contracts.research_result import ResearchResult
from sigforge.contracts.research_run import ResearchRun
from sigforge.contracts.research_unit import ResearchUnit

if TYPE_CHECKING:  # pragma: no cover - typing only (store has no producer dependency)
    from sigforge.application.research_result_store import ResearchResultStore


class ResearchResultAdapterError(RuntimeError):
    """Fail-closed adapter error."""


#: canonical numeric economic metrics (the measurement half of
#: ``EconomicSample.economics_payload()``).  Event ids are provenance, not metrics, and
#: the ResearchResult metric mapping only accepts numeric/None values.
ECONOMIC_EDGE_METRIC_FIELDS = (
    "entry_notional",
    "gross_pnl",
    "fee",
    "slippage",
    "funding",
    "net_pnl",
    "net_bps",
)


def research_result_from_economic_measurement(
    *,
    research_run: ResearchRun,
    sequence: CanonicalSequence,
    unit: ResearchUnit,
    validation_trace_ids: tuple[str, ...] | list[str],
    validation_contract_ref: str,
    producer_identity: str,
    produced_at_utc: str = "",
) -> ResearchResult:
    """Project ONE measured economic sequence into the canonical ResearchResult.

    Lossless by construction (HG-2 = Option A):

    * identity fields come from the verified ``ResearchRun`` only;
    * ``edge_metrics`` is the canonical ``EconomicSample.economics_payload()`` of the
      single COMPLETE sample — no recomputation, no renaming, no aggregation; for a
      multi-sample measurement campaign it is the aggregate computed by the
      authorized definition ``HG-MQ-AGGREGATE-2026-09-26``
      (``SUM(net_pnl) / SUM(entry_notional) * 10000``) over every valid
      (COMPLETE) sample, together with the explicit ``sample_membership``;
    * IC-plane metrics (ic_mean / ir / sharpe / max_drawdown / calmar) are ``None``
      because the economic plane has no such facts — they are never zero-filled;
    * ``returns_ref`` / ``returns_fingerprint`` / ``window_returns_source`` /
      ``oos_artifact_refs`` / ``measurement_source_fingerprint`` stay empty: the real
      economic artifacts carry no such facts;
    * ``validation_trace_ids`` and ``validation_contract_ref`` are DECLARED by the
      caller (they are never derived from a filename, a timestamp, a run id, a sample
      id or any heuristic);
    * ``producer_identity`` / ``produced_at_utc`` are metadata and never enter the
      ResearchResult identity.

    Fail-closed (no fallback, no default, no guess): unresolved/unlocked unit, unit /
    lock / dataset binding mismatch, broken run-sequence binding, no COMPLETE sample,
    per-sample identity substitution, non-real provenance, missing declared provenance.
    Non-COMPLETE samples (EXCLUDE / FAIL / INVALID per the frozen inclusion-exclusion
    contract) are never counted as valid and never enter the aggregate.
    """
    if unit is None:
        raise ResearchResultAdapterError(
            "UNIT_MISSING: a resolved LOCKED ResearchUnit is required"
        )
    if unit.lifecycle_state != "LOCKED":
        raise ResearchResultAdapterError(
            f"RESEARCH_UNIT_NOT_LOCKED:{unit.lifecycle_state or 'UNKNOWN'}"
        )
    if research_run.research_unit_ref != unit.research_unit_ref:
        raise ResearchResultAdapterError(
            "UNIT_BINDING_MISMATCH: run unit "
            f"'{research_run.research_unit_ref}' != resolved unit "
            f"'{unit.research_unit_ref}'"
        )
    if research_run.lock_sha256 != unit.research_unit_lock_sha256:
        raise ResearchResultAdapterError(
            "LOCK_BINDING_MISMATCH: run lock does not match the resolved unit lock"
        )
    dataset_fingerprint = research_run.dataset_identity.dataset_identity_fingerprint
    if dataset_fingerprint != unit.dataset_declaration_fingerprint:
        raise ResearchResultAdapterError(
            "DATASET_BINDING_MISMATCH: run dataset identity does not match the "
            "resolved unit dataset declaration"
        )

    binding_ok, binding_reasons = verify_run_binding(research_run, sequence)
    if not binding_ok:
        raise ResearchResultAdapterError(
            "RUN_SEQUENCE_BINDING_INVALID:" + ",".join(binding_reasons)
        )

    complete = tuple(sample for sample in sequence.samples if sample.state == "COMPLETE")
    if not complete:
        raise ResearchResultAdapterError(
            "NO_COMPLETE_SAMPLE: an economic sequence without a COMPLETE measurement "
            "cannot form a measured ResearchResult"
        )
    for sample in complete:
        if sample.research_unit_ref != research_run.research_unit_ref:
            raise ResearchResultAdapterError("SAMPLE_UNIT_MISMATCH")
        if sample.lock_sha256 != research_run.lock_sha256:
            raise ResearchResultAdapterError("SAMPLE_LOCK_MISMATCH")
        if sample.dataset_identity_fingerprint != dataset_fingerprint:
            raise ResearchResultAdapterError("SAMPLE_DATASET_MISMATCH")
        if (
            sample.hypothesis_identity_fingerprint
            != research_run.hypothesis_identity.mapping_fingerprint
        ):
            raise ResearchResultAdapterError("SAMPLE_HYPOTHESIS_MAPPING_MISMATCH")
        if sample.economic_unit_version != research_run.economic_unit_version:
            raise ResearchResultAdapterError("SAMPLE_ECONOMIC_UNIT_VERSION_MISMATCH")
        if sample.provenance != "REAL_EXCHANGE_FILL":
            raise ResearchResultAdapterError(
                "SAMPLE_NOT_REAL_EXCHANGE_FILL: only real exchange-fill measurements "
                "can back a measured ResearchResult"
            )

    traces = tuple(str(item) for item in (validation_trace_ids or ()) if str(item).strip())
    if not traces:
        raise ResearchResultAdapterError(
            "VALIDATION_TRACE_REQUIRED: the caller must declare the validation traces "
            "(never derived from a filename, timestamp, run id, sample id or heuristic)"
        )
    contract_ref = str(validation_contract_ref or "").strip()
    if not contract_ref:
        raise ResearchResultAdapterError("VALIDATION_CONTRACT_REF_REQUIRED")
    producer = str(producer_identity or "").strip()
    if not producer:
        raise ResearchResultAdapterError("PRODUCER_IDENTITY_REQUIRED")
    # Measurement-plane multi-sample carrier (HG-MQ-MEASUREMENT-2026-09-26-R8
    # CONTRACT-EXTENSION).  The economic aggregate is NOT defined here: it is the
    # authorized definition HG-MQ-AGGREGATE-2026-09-26, consumed through
    # ``measurement_qualification_aggregate``.  A single COMPLETE sample keeps the
    # legacy projection byte-for-byte; more than one carries the authorized
    # cumulative aggregate plus the explicit sample membership, so two different
    # sample sets can never share one canonical identity.
    if len(complete) == 1:
        edge_metrics = {
            name: value
            for name, value in complete[0].economics_payload().items()
            if name in ECONOMIC_EDGE_METRIC_FIELDS
        }
        sample_membership: tuple[str, ...] = ()
    else:
        sample_payloads = [sample.economics_payload() for sample in complete]
        total_pnl, total_notional = aggregate_totals(sample_payloads)
        edge_metrics = {
            "aggregate_entry_notional": str(total_notional),
            "aggregate_net_pnl": str(total_pnl),
            "aggregate_net_bps": str(aggregate_net_bps(sample_payloads)),
            "valid_sample_count": str(len(complete)),
            "non_valid_sample_count": str(len(sequence.samples) - len(complete)),
        }
        sample_membership = tuple(
            sorted(sample.economic_sample_id for sample in complete)
        )

    return ResearchResult(
        research_run_id=research_run.research_run_id,
        research_unit_ref=research_run.research_unit_ref,
        hypothesis_ref=research_run.hypothesis_identity.research_hypothesis_ref,
        dataset_identity_fingerprint=dataset_fingerprint,
        validation_trace_ids=traces,
        validation_contract_ref=contract_ref,
        measurement_status="MEASURED",
        sample_count=len(complete),
        edge_metrics=edge_metrics,
        sample_membership=sample_membership,
        producer_identity=producer,
        produced_at_utc=produced_at_utc,
    )


def materialize_economic_research_result(
    *,
    research_run: ResearchRun,
    sequence: CanonicalSequence,
    unit: ResearchUnit,
    result_store: ResearchResultStore,
    validation_trace_ids: tuple[str, ...] | list[str],
    validation_contract_ref: str,
    producer_identity: str,
    produced_at_utc: str = "",
) -> ResearchResult:
    """Application-level seam: measure → canonical result → persist → verify round-trip.

    This is the invocation a real research runtime uses: it produces the canonical
    ResearchResult through :func:`research_result_from_economic_measurement`, persists it
    with the EXISTING ``ResearchResultStore`` and re-reads it to prove the stored bytes
    reproduce the same canonical payload.  Nothing new is minted here: no new identity
    algorithm, no second store, no second producer.

    Idempotency/duplicate handling come from the store itself (same payload → same path;
    same id with different payload → conflict).  Any persistence or round-trip failure is
    fail-closed: the caller never receives a result that was not stored verifiably.
    """
    result = research_result_from_economic_measurement(
        research_run=research_run,
        sequence=sequence,
        unit=unit,
        validation_trace_ids=validation_trace_ids,
        validation_contract_ref=validation_contract_ref,
        producer_identity=producer_identity,
        produced_at_utc=produced_at_utc,
    )
    try:
        result_store.save(result)
    except Exception as exc:  # noqa: BLE001 - store conflict/refusal is BLOCK
        raise ResearchResultAdapterError(f"RESULT_PERSISTENCE_FAILED:{exc}") from exc
    try:
        stored = result_store.find_by_id(result.research_result_id)
    except Exception as exc:  # noqa: BLE001 - unreadable store is BLOCK
        raise ResearchResultAdapterError("RESULT_ROUND_TRIP_UNRESOLVABLE") from exc
    if stored.canonical_payload() != result.canonical_payload():
        raise ResearchResultAdapterError("RESULT_ROUND_TRIP_MISMATCH")
    return stored


def research_result_from_validation_run(
    validation_run: Any,
    *,
    research_run: ResearchRun,
    validation_contract_ref: str,
    validation_trace_ids: tuple[str, ...] | list[str],
    injected_measurement: bool = False,
    measurement_source_fingerprint: str = "",
    returns_ref: str = "",
    returns_fingerprint: str = "",
    edge_metrics: dict[str, Any] | None = None,
    oos_artifact_refs: dict[str, str] | None = None,
    ir: float | None = None,
    sharpe: float | None = None,
    max_drawdown: float | None = None,
    calmar: float | None = None,
    producer_identity: str,
    produced_at_utc: str = "",
) -> ResearchResult:
    expected_hypothesis = research_run.hypothesis_identity.research_hypothesis_ref
    if str(getattr(validation_run, "hypothesis_id", "")) != expected_hypothesis:
        raise ResearchResultAdapterError("HYPOTHESIS_BINDING_MISMATCH")

    traces = tuple(str(value) for value in validation_trace_ids if str(value).strip())
    if injected_measurement and (
        not traces or not measurement_source_fingerprint
    ):
        raise ResearchResultAdapterError("INJECTED_SOURCE_FINGERPRINT_MISSING")
    if not traces:
        raise ResearchResultAdapterError("VALIDATION_TRACE_MISSING")

    status_map = {
        "passed": "MEASURED",
        "killed": "KILLED",
        "backlog": "BACKLOG",
        "skipped": "SKIPPED",
    }
    gate_status = str(getattr(validation_run, "gate_status", ""))
    status = status_map.get(gate_status)
    if status is None:
        raise ResearchResultAdapterError("VALIDATION_STATUS_INVALID")

    reason = str(
        getattr(validation_run, "skipped_reason", "")
        or getattr(validation_run, "reason_primary", "")
        or ""
    )
    if status in {"SKIPPED", "BACKLOG"} and not reason:
        raise ResearchResultAdapterError("MISSING_MEASUREMENT_REASON")

    return ResearchResult(
        research_run_id=research_run.research_run_id,
        research_unit_ref=research_run.research_unit_ref,
        hypothesis_ref=expected_hypothesis,
        dataset_identity_fingerprint=(
            research_run.dataset_identity.dataset_identity_fingerprint
        ),
        validation_trace_ids=traces,
        validation_contract_ref=validation_contract_ref,
        measurement_status=status,
        ic_mean=getattr(validation_run, "ic_mean", None),
        normalized_ic_mean=getattr(validation_run, "normalized_ic_mean", None),
        ir=ir,
        sharpe=sharpe,
        max_drawdown=max_drawdown,
        calmar=calmar,
        sample_count=int(getattr(validation_run, "sample_n", 0)),
        returns_ref=returns_ref,
        returns_fingerprint=returns_fingerprint,
        edge_metrics=dict(edge_metrics or {}),
        oos_artifact_refs=dict(oos_artifact_refs or {}),
        window_returns_source=str(
            getattr(validation_run, "window_returns_source", "") or ""
        ),
        injected_measurement=injected_measurement,
        measurement_source_fingerprint=measurement_source_fingerprint,
        skip_or_failure_reason=reason,
        producer_identity=producer_identity,
        produced_at_utc=produced_at_utc,
    )
