"""Measurement-only qualification producer (Human Decision 2026-09-26, OPTION A).

Input is the canonical research evidence chain — never a raw ResearchResult:

    ResearchEvidence (existing provenance verification)
      -> ResearchResult (exact binding)
      -> ResearchRun / CanonicalSequence (exact binding)
      -> resolved ResearchUnit + explicit dataset-identity binding (P2 = alpha)
      -> admission claim_boundary (measurement-only applicability)
      -> MeasurementQualificationResult

Non-goals (enforced, not documented-only):

* the Claim Plane is never touched: no ClaimVerdict is created, read or faked, and
  ``claim_status`` does not exist in this contract at all;
* ``NOT_RUN`` / ``NOT_APPLICABLE`` / ``BLOCKED`` can never become ``PASS``;
* no threshold is invented: without an explicitly authorized threshold the
  threshold-dependent criteria stay ``NOT_RUN`` and the overall status is
  ``BLOCKED`` (fail-closed), never ``QUALIFIED``.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

from sigforge.application.research_evidence_qualification import (
    ResearchEvidenceQualificationError,
    verify_research_evidence_for_qualification,
)
from sigforge.application.research_dataset_identity_binding import binding_from_document
from sigforge.application.research_result_adapter import ECONOMIC_EDGE_METRIC_FIELDS
from sigforge.application.research_unit_resolver import resolve_research_unit
from sigforge.contracts.measurement_qualification_result import (
    CLAIM_PLANE_CRITERIA,
    MEASUREMENT_CRITERIA,
    MEASUREMENT_ONLY_APPLICABILITY_AUTHORITY,
    REASON_THRESHOLD_NOT_AUTHORIZED,
    MeasurementQualificationResult,
)
from sigforge.contracts.measurement_qualification_aggregate import (
    MeasurementQualificationAggregateError,
    aggregate_from_document,
    aggregate_net_bps,
    aggregate_totals,
    assert_aggregate,
)
from sigforge.contracts.measurement_qualification_threshold import (
    MeasurementQualificationThresholdError,
    assert_threshold,
    minimum_net_economic_edge_decimal,
    threshold_from_document,
)

MEASUREMENT_ONLY_CLAIM_BOUNDARY_PREFIX = "measurement-only"

MEASUREMENT_SOURCE = "measured"
MEASUREMENT_SOURCE_PREFIX = "REAL_EXCHANGE_FILL"


class MeasurementQualificationError(RuntimeError):
    """Fail-closed measurement qualification error (machine-readable reason)."""


def _admission(path: str | Path) -> dict[str, Any]:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - unreadable admission is BLOCK
        raise MeasurementQualificationError("ADMISSION_ARTIFACT_MALFORMED") from exc
    if not isinstance(document, dict):
        raise MeasurementQualificationError("ADMISSION_ARTIFACT_MALFORMED")
    return document


def _criteria(
    *,
    provenance_ok: bool,
    completeness_ok: bool,
    sample_count: int,
    aggregate_bps: Decimal,
    threshold: Mapping[str, Any] | None,
) -> tuple[dict[str, str], dict[str, str], tuple[str, ...], str]:
    """Applicability map, results map, blocking reasons and threshold authority.

    Without an authorized threshold the threshold-dependent criteria stay NOT_RUN
    and the evaluation is BLOCKED; with one they are computed strictly from the
    authorized values and the measured facts (never adjusted to reach a status).
    """
    applicability = {name: "NOT_APPLICABLE" for name in CLAIM_PLANE_CRITERIA}
    results: dict[str, str] = {name: "NOT_APPLICABLE" for name in CLAIM_PLANE_CRITERIA}
    # the two integrity criteria are always evaluated (no threshold needed)
    applicability["provenance_binding"] = "APPLICABLE"
    applicability["measurement_completeness"] = "APPLICABLE"
    results["provenance_binding"] = "PASS" if provenance_ok else "FAIL"
    results["measurement_completeness"] = "PASS" if completeness_ok else "FAIL"
    applicability["sample_sufficiency"] = "APPLICABLE"
    applicability["economic_edge_threshold"] = "APPLICABLE"
    if threshold is None:
        results["sample_sufficiency"] = "NOT_RUN"
        results["economic_edge_threshold"] = "NOT_RUN"
        return (
            applicability,
            results,
            (REASON_THRESHOLD_NOT_AUTHORIZED,),
            "",
        )
    results["sample_sufficiency"] = (
        "PASS" if sample_count >= int(threshold["minimum_sample_count"]) else "FAIL"
    )
    results["economic_edge_threshold"] = (
        "PASS"
        if aggregate_bps >= minimum_net_economic_edge_decimal(threshold)
        else "FAIL"
    )
    return applicability, results, (), str(threshold["authority"])


def produce_measurement_qualification(
    *,
    research_evidence_id: str,
    evidence_store: Any,
    result_store: Any,
    run_store: Any,
    lock_path: str | Path,
    admission_path: str | Path,
    dataset_identity_binding: str | Path | Mapping[str, Any],
    producer_identity: str,
    threshold: str | Path | Mapping[str, Any] | None = None,
    aggregate: str | Path | Mapping[str, Any] | None = None,
    produced_at_utc: str = "",
    applicability_authority: str = MEASUREMENT_ONLY_APPLICABILITY_AUTHORITY,
) -> MeasurementQualificationResult:
    """Assemble one measurement-only qualification artifact (fail-closed)."""
    # -- 1. ResearchEvidence: the only sanctioned entry point ----------------
    try:
        evidence = verify_research_evidence_for_qualification(
            research_evidence_id, evidence_store=evidence_store
        )
    except ResearchEvidenceQualificationError as exc:
        raise MeasurementQualificationError(f"RESEARCH_EVIDENCE_INVALID:{exc}") from exc

    # -- 1b. applicability comes from the unit's immutable claim boundary -----
    admission = _admission(admission_path)
    claim_boundary = str(admission.get("claim_boundary") or "")
    if not claim_boundary.startswith(MEASUREMENT_ONLY_CLAIM_BOUNDARY_PREFIX):
        raise MeasurementQualificationError("CLAIM_BEARING_UNIT_NOT_MEASUREMENT_ONLY")

    # -- 2. ResearchResult: exact binding ------------------------------------
    try:
        result = result_store.find_by_id(evidence.research_result_id)
    except Exception as exc:  # noqa: BLE001 - unresolved result is BLOCK
        raise MeasurementQualificationError("RESEARCH_RESULT_UNRESOLVED") from exc
    if result.research_result_id != evidence.research_result_fingerprint:
        raise MeasurementQualificationError("RESEARCH_RESULT_ID_MISMATCH")
    if result.research_run_id != evidence.research_run_id:
        raise MeasurementQualificationError("RESEARCH_RUN_ID_MISMATCH")
    if result.research_unit_ref != evidence.research_unit_ref:
        raise MeasurementQualificationError("RESEARCH_UNIT_MISMATCH")
    if result.hypothesis_ref != evidence.hypothesis_ref:
        raise MeasurementQualificationError("HYPOTHESIS_MISMATCH")
    if result.dataset_identity_fingerprint != evidence.dataset_identity_fingerprint:
        raise MeasurementQualificationError("DATASET_IDENTITY_MISMATCH")
    if result.validation_contract_ref != evidence.validation_contract_ref:
        raise MeasurementQualificationError("VALIDATION_CONTRACT_MISMATCH")

    # -- 3. ResearchRun / CanonicalSequence: exact binding --------------------
    try:
        run = run_store.find_run(result.research_run_id)
        sequence = run_store.load_sequence(run.sequence_ref.sequence_id)
    except Exception as exc:  # noqa: BLE001 - unresolved run/sequence is BLOCK
        raise MeasurementQualificationError("RESEARCH_RUN_UNRESOLVED") from exc
    if run.research_unit_ref != result.research_unit_ref:
        raise MeasurementQualificationError("RUN_UNIT_MISMATCH")
    if run.hypothesis_identity.research_hypothesis_ref != result.hypothesis_ref:
        raise MeasurementQualificationError("RUN_HYPOTHESIS_MISMATCH")
    if run.dataset_identity.dataset_identity_fingerprint != (
        evidence.dataset_identity_fingerprint
    ):
        raise MeasurementQualificationError("RUN_DATASET_IDENTITY_MISMATCH")
    if sequence.research_run_id != run.research_run_id:
        raise MeasurementQualificationError("SEQUENCE_RUN_MISMATCH")

    # -- 4. resolved unit + explicit dataset-identity binding (P2 = alpha) ----
    try:
        unit = resolve_research_unit(
            lock_path,
            admission_path=admission_path,
            dataset_identity_binding=dataset_identity_binding,
        )
    except Exception as exc:  # noqa: BLE001 - unresolved unit is BLOCK
        raise MeasurementQualificationError(f"RESEARCH_UNIT_UNRESOLVED:{exc}") from exc
    if unit.research_unit_ref != result.research_unit_ref:
        raise MeasurementQualificationError("UNIT_REF_MISMATCH")
    if unit.research_unit_lock_sha256 != run.lock_sha256:
        raise MeasurementQualificationError("UNIT_LOCK_MISMATCH")
    if unit.dataset_declaration_fingerprint != evidence.dataset_identity_fingerprint:
        raise MeasurementQualificationError("UNIT_DATASET_BINDING_MISMATCH")
    binding_fingerprint = str(
        binding_from_document(dataset_identity_binding).get("binding_fingerprint") or ""
    )
    if not binding_fingerprint:
        raise MeasurementQualificationError("DATASET_IDENTITY_BINDING_MISSING")

    evidence_role = str(unit.identity_payload.get("evidence_type") or "")
    if not evidence_role:
        raise MeasurementQualificationError("EVIDENCE_ROLE_MISSING")

    # -- 5. admission must describe the same unit -----------------------------
    if admission.get("research_unit_id") != unit.research_unit_ref:
        raise MeasurementQualificationError("ADMISSION_UNIT_MISMATCH")

    # -- 6. measurement completeness (frozen measurement contract semantics) --
    samples = tuple(sequence.samples)
    if not samples:
        raise MeasurementQualificationError("MEASUREMENT_HAS_NO_SAMPLE")
    complete = tuple(sample for sample in samples if sample.state == "COMPLETE")
    # Valid samples are COMPLETE samples; EXCLUDE / FAIL / INVALID samples are,
    # per the frozen inclusion-exclusion contract (HG-BM-06A), excluded from valid
    # n and from the aggregate. They are never converted into valid samples, never
    # silently dropped from the sequence record, and never counted as PASS.
    completeness_ok = bool(complete) and all(
        sample.provenance.startswith(MEASUREMENT_SOURCE_PREFIX)
        and sample.fee is not None
        and sample.slippage is not None
        and sample.funding is not None
        for sample in complete
    )
    # -- 6b. authorized aggregate definition (multi-sample economic edge) ------
    authorized_aggregate: dict[str, Any] | None = None
    if aggregate is not None:
        try:
            authorized_aggregate = assert_aggregate(aggregate_from_document(aggregate))
        except MeasurementQualificationAggregateError as exc:
            raise MeasurementQualificationError(f"AGGREGATE_INVALID:{exc}") from exc
        if authorized_aggregate["applies_to"] != "MEASUREMENT_ONLY":
            raise MeasurementQualificationError("AGGREGATE_PLANE_MISMATCH")
        if authorized_aggregate["measurement_contract_ref"] != result.validation_contract_ref:
            raise MeasurementQualificationError("AGGREGATE_MEASUREMENT_CONTRACT_MISMATCH")
    if len(complete) != 1 and authorized_aggregate is None:
        # ponytail: no aggregation rule exists without the authorized aggregate
        # definition artifact; never fall back to a mean/median/weighted value.
        raise MeasurementQualificationError("ECONOMIC_SUMMARY_AGGREGATION_UNDEFINED")

    sample_metrics = [sample.economics_payload() for sample in complete]
    if len(complete) == 1:
        # single-sample compatibility: the aggregate IS the sample's own net_bps
        aggregate_bps = aggregate_net_bps(sample_metrics)
        if aggregate_bps != Decimal(str(complete[0].net_bps)):
            raise MeasurementQualificationError("AGGREGATE_SINGLE_SAMPLE_MISMATCH")
        economic_summary = {
            name: str(value)
            for name, value in sample_metrics[0].items()
            if name in ECONOMIC_EDGE_METRIC_FIELDS
        }
    else:
        total_pnl, total_notional = aggregate_totals(sample_metrics)
        aggregate_bps = aggregate_net_bps(sample_metrics)
        economic_summary = {
            "aggregate_entry_notional": str(total_notional),
            "aggregate_net_pnl": str(total_pnl),
            "aggregate_net_bps": str(aggregate_bps),
        }

    # -- 7. authorized threshold (fail-closed, plane- and contract-bound) ------
    authorized: dict[str, Any] | None = None
    if threshold is not None:
        try:
            authorized = assert_threshold(threshold_from_document(threshold))
        except MeasurementQualificationThresholdError as exc:
            raise MeasurementQualificationError(f"THRESHOLD_INVALID:{exc}") from exc
        if authorized["applies_to"] != "MEASUREMENT_ONLY":
            raise MeasurementQualificationError("THRESHOLD_PLANE_MISMATCH")
        if authorized["measurement_contract_ref"] != result.validation_contract_ref:
            raise MeasurementQualificationError("THRESHOLD_MEASUREMENT_CONTRACT_MISMATCH")

    applicability, results, block_reasons, threshold_authority = _criteria(
        provenance_ok=True,
        completeness_ok=completeness_ok,
        sample_count=len(complete),
        aggregate_bps=Decimal(str(aggregate_bps)),
        threshold=authorized,
    )
    if "FAIL" in results.values():
        status = "NOT_QUALIFIED"
    elif authorized is not None:
        status = "QUALIFIED"
    else:
        status = "BLOCKED"

    return MeasurementQualificationResult(
        research_unit_ref=result.research_unit_ref,
        research_unit_identity_sha256=unit.research_unit_identity_sha256,
        research_unit_lock_sha256=run.lock_sha256,
        hypothesis_ref=result.hypothesis_ref,
        hypothesis_mapping_fingerprint=run.hypothesis_identity.mapping_fingerprint,
        research_run_id=run.research_run_id,
        research_result_id=result.research_result_id,
        research_evidence_id=evidence.research_evidence_id,
        dataset_identity_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
        research_dataset_identity_binding_fingerprint=binding_fingerprint,
        measurement_contract_ref=result.validation_contract_ref,
        measurement_source=MEASUREMENT_SOURCE,
        evidence_role=evidence_role,
        applicability="MEASUREMENT_ONLY",
        applicability_authority=applicability_authority,
        criterion_applicability=applicability,
        criterion_results=results,
        qualification_status=status,
        block_reasons=block_reasons,
        threshold_authority=threshold_authority,
        threshold_fingerprint=(
            str(authorized.get("threshold_fingerprint") or "") if authorized else ""
        ),
        aggregate_definition=(
            str(authorized_aggregate.get("aggregate_definition") or "")
            if authorized_aggregate
            else ""
        ),
        aggregate_fingerprint=(
            str(authorized_aggregate.get("aggregate_fingerprint") or "")
            if authorized_aggregate
            else ""
        ),
        measurement_observation_identity=run.sequence_ref.sequence_id,
        sample_count=len(complete),
        economic_measurement_summary=economic_summary,
        authorized_sample_target=_authorized_sample_target(admission),
        producer_identity=producer_identity,
        produced_at_utc=produced_at_utc,
    )


def _authorized_sample_target(admission: Mapping[str, Any]) -> int:
    """The unit's authorized measurement campaign target (a FACT, never a threshold)."""
    budget = admission.get("budget")
    if not isinstance(budget, Mapping):
        return 0
    try:
        return int(budget.get("valid_sample_target") or 0)
    except (TypeError, ValueError):
        return 0


def persist_measurement_qualification(
    result: MeasurementQualificationResult, *, store: Any, target: str | Path
) -> Path:
    """Persist through the append-only store (no second persistence semantics)."""
    return store.write(result, target)
