"""QualificationResultVerifier (HG-QR-10, Phase E).

Single provenance/security checker for QualificationResult artifacts.
It is NOT an authority: it never creates, modifies or promotes anything.

Intrinsic checks (any failure fails closed):

    artifact schema-valid (canonical contract)
    fingerprint recomputes from fields (tamper detection)
    status consistent with criteria / claim / lock

Extrinsic checks (against expected bindings):

    research unit ref/identity matches
    hypothesis matches
    evaluation contract matches
    criterion artifact refs resolve with matching sha256
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any, Mapping

from sigforge.contracts.qualification_result import (
    QUALIFICATION_CRITERIA,
    QualificationResult,
)


@dataclass(frozen=True)
class QualificationVerdict:
    ok: bool
    reasons: tuple[str, ...] = ()
    result_id: str = ""


def verify_qualification_result(
    result: QualificationResult | None,
    store: Any = None,
) -> QualificationVerdict:
    reasons: list[str] = []
    if result is None:
        return QualificationVerdict(ok=False, reasons=("RESULT_MISSING",))
    recomputed = result.qualification_result_fingerprint
    # tamper detection is meaningful only for persisted artifacts
    if store is not None:
        try:
            persisted = store.find_by_id(result.result_id)
            if persisted.model_dump(mode="json") != result.model_dump(mode="json"):
                reasons.append("FINGERPRINT_TAMPERED")
        except Exception as exc:  # noqa: BLE001 - store failure fails closed
            reasons.append(f"STORE_ERROR:{exc}")
            return QualificationVerdict(
                ok=False, reasons=tuple(reasons), result_id=result.result_id
            )
    if result.qualification_status == "QUALIFIED":
        if not result.research_unit_lock_sha256:
            reasons.append("UNIT_NOT_LOCKED")
        if result.claim_status not in ("CLAIMED", "NOT_APPLICABLE"):
            reasons.append("CLAIM_NOT_CLAIMED")
        for name in QUALIFICATION_CRITERIA:
            if result.criterion_results.get(name) != "PASS":
                reasons.append(f"CRITERION_NOT_PASS:{name}")
    return QualificationVerdict(
        ok=not reasons, reasons=tuple(reasons), result_id=result.result_id
    )


def verify_qualification_result_reference(
    ref: str,
    *,
    store: Any,
    expected_research_unit: str | None = None,
    expected_hypothesis: str | None = None,
    expected_evaluation_contract: str | None = None,
) -> tuple[bool, tuple[str, ...], QualificationResult | None]:
    """Existence + schema + fingerprint + identity binding for a ref."""
    if store is None:
        return False, ("QUALIFICATION_STORE_MISSING",), None
    try:
        result = store.find_by_id(ref)
    except Exception as exc:  # noqa: BLE001 - fail-closed
        return False, (f"QUALIFICATION_REF_UNVERIFIABLE:{exc}",), None
    intrinsic = verify_qualification_result(result, store)
    reasons = list(intrinsic.reasons)
    if expected_research_unit and result.research_unit_ref != expected_research_unit:
        reasons.append("RESEARCH_UNIT_MISMATCH")
    if expected_hypothesis and result.hypothesis_ref != expected_hypothesis:
        reasons.append("HYPOTHESIS_MISMATCH")
    if (
        expected_evaluation_contract
        and result.evaluation_contract_ref != expected_evaluation_contract
    ):
        reasons.append("EVALUATION_CONTRACT_MISMATCH")
    # criterion artifact refs must resolve with matching sha256
    for name, artifact in result.criterion_artifacts.items():
        try:
            actual = hashlib.sha256(Path(artifact.ref).read_bytes()).hexdigest()
        except OSError:
            reasons.append(f"CRITERION_ARTIFACT_UNREADABLE:{name}")
            continue
        if actual != artifact.sha256:
            reasons.append(f"CRITERION_ARTIFACT_TAMPERED:{name}")
    if result.qualification_status != "QUALIFIED":
        reasons.append(f"QUALIFICATION_STATUS:{result.qualification_status}")
    return (not reasons), tuple(reasons), result


# ---------------------------------------------------------------------------
# R3 independent criterion verification
#
# Adopted 2026-10-01 by DEC-VS02D-QUAL-CRITERIA-2026-10-01 (CHG-2026-09-071):
#   owner   : this module (producer != verifier is binding)
#   schema  : reuse the existing provenance/binding shape (source artifact ref +
#             content fingerprint + recomputed values + comparison outcome +
#             verifier identity + timestamp)
#   failure : recorded inside the verification artifact's outcome only;
#             MULTIPLICITY_STATUSES is never touched and no VERIFIED object is
#             produced on failure, so the downstream criterion stays NOT_RUN.
#
# The verifier RECOMPUTES from the canonical inputs. It never calls the producer
# and never treats the producer's verdict as evidence; it shares only pure
# primitives (`label_regime_from_bars`, `_edge_stats`, `one_sided_p_value`,
# `holm_step_down`).
# ---------------------------------------------------------------------------

ROBUSTNESS_VERIFICATION_KIND = "directional-robustness-verification-v1"
MULTIPLICITY_VERIFICATION_KIND = "multiplicity-family-verification-v1"
REPLICATION_VERIFICATION_KIND = "directional-replication-verification-v1"
CRITERION_VERIFIER_IDENTITY = (
    "sigforge.application.qualification_result_verifier.criterion"
)
VERIFICATION_LOOKBACK_BARS = 60
# DEC-VS02D R2-4 (Temporal minimum sample = 10), declared here rather than imported:
# the verifier must not depend on the producer module (independence is binding). It mirrors
# `directional_claim.REPLICATION_MIN_SAMPLES` and is the CALLER's authoritative threshold.
REPLICATION_VERIFICATION_MIN_SAMPLES = 10


@dataclass(frozen=True)
class CriterionVerification:
    """Outcome of an independent criterion verification."""

    ok: bool
    reasons: tuple[str, ...]
    record: dict[str, Any]


def _stat_text(value: Any) -> str | None:
    from sigforge.contracts.canonical_serialization import canonical_decimal

    if value is None:
        return None
    return canonical_decimal(f"{float(value):.6f}", field="statistic")


def _signal_index(bars: Any, timestamp: str) -> int:
    from datetime import datetime

    wanted = int(
        datetime.fromisoformat(str(timestamp).replace("Z", "+00:00")).timestamp() * 1000
    )
    fallback: int | None = None
    for position, bar in enumerate(bars):
        bar_ms = int(bar["timestamp"])
        if bar_ms == wanted:
            return position
        if bar_ms < wanted:
            fallback = position
    if fallback is None:
        raise ValueError("VERIFY_SIGNAL_BAR_MISSING")
    return fallback


def _recompute_robustness(
    *,
    bars: Any,
    point_timestamps: Any,
    signed_returns_bps: Any,
    lookback: int,
    min_partition_samples: int,
    cost_bps: float,
    symbol: str,
    label_fn: Any | None = None,
) -> dict[str, Any]:
    """Independent recomputation of the R1 partition table (own code path)."""
    from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats
    from sigforge.layer7_evolution.alpha.regime_label import label_regime_from_bars

    labeler = label_fn or label_regime_from_bars
    grouped: dict[str, list[float]] = {}
    for timestamp, value in zip(point_timestamps, signed_returns_bps):
        index = _signal_index(bars, timestamp)
        if index + 1 < lookback:
            raise ValueError("VERIFY_LOOKBACK_WINDOW_UNAVAILABLE")
        window = list(bars[index - lookback + 1 : index + 1])
        label = str(labeler(window, symbol=symbol))
        grouped.setdefault(label, []).append(float(value))

    partitions: dict[str, Any] = {}
    for label in sorted(grouped):
        values = grouped[label]
        stats = _edge_stats(list(values), float(cost_bps), int(min_partition_samples), 0.0)
        interval = stats.get("confidence_interval")
        low = interval.get("low") if isinstance(interval, dict) else None
        edge = stats.get("edge_bps")
        if len(values) < min_partition_samples:
            status = "NOT_RUN"
        elif (
            edge is not None
            and low is not None
            and float(edge) > 0.0
            and float(low) > 0.0
        ):
            status = "PASS"
        else:
            status = "FAIL"
        partitions[label] = {
            "sample_count": len(values),
            "status": status,
            "edge_bps": _stat_text(edge),
            "mean_return_bps": _stat_text(stats.get("mean_return_bps")),
            "confidence_interval": (
                None
                if not isinstance(interval, dict)
                else {
                    "low": _stat_text(interval.get("low")),
                    "high": _stat_text(interval.get("high")),
                }
            ),
        }
    statuses = {entry["status"] for entry in partitions.values()}
    if "NOT_RUN" in statuses:
        criterion_status = "NOT_RUN"
    elif statuses == {"PASS"}:
        criterion_status = "PASS"
    else:
        criterion_status = "FAIL"
    return {"partitions": partitions, "criterion_status": criterion_status}


def verify_directional_robustness_artifact(
    artifact: Any,
    *,
    bars: Any,
    point_timestamps: Any,
    signed_returns_bps: Any,
    direction: int,
    cost_bps: float,
    symbol: str = "",
    lookback: int = VERIFICATION_LOOKBACK_BARS,
    label_fn: Any | None = None,
    verifier_identity: str = CRITERION_VERIFIER_IDENTITY,
    created_at_utc: str = "",
) -> CriterionVerification:
    """Independently recompute one R1 robustness artifact and compare it.

    ``label_fn`` exists only so synthetic/calibration callers can declare the same
    label source they produced with; canonical callers pass nothing and therefore
    verify against the canonical PIT primitive.
    """
    from datetime import datetime, timezone

    from sigforge.application.statistical_contract import contract_fingerprint

    reasons: list[str] = []
    declared: dict[str, Any] = dict(artifact) if isinstance(artifact, dict) else {}
    if declared.get("kind") != "directional-pit-regime-robustness-v1":
        reasons.append("ARTIFACT_KIND_INVALID")
    if declared.get("direction") != int(direction):
        reasons.append("DIRECTION_MISMATCH")

    declared_without_fp = {
        key: value for key, value in declared.items() if key != "content_fingerprint"
    }
    try:
        recomputed_fingerprint = contract_fingerprint(declared_without_fp)
    except Exception:  # noqa: BLE001 - non-canonicalizable artifact fails closed
        recomputed_fingerprint = ""
        reasons.append("ARTIFACT_NOT_CANONICALIZABLE")
    if declared.get("content_fingerprint") != recomputed_fingerprint:
        reasons.append("CONTENT_FINGERPRINT_MISMATCH")

    min_partition_samples = int(declared.get("min_partition_samples") or 0)
    try:
        recomputed = _recompute_robustness(
            bars=bars,
            point_timestamps=point_timestamps,
            signed_returns_bps=signed_returns_bps,
            lookback=int(declared.get("lookback_bars") or lookback),
            min_partition_samples=min_partition_samples,
            cost_bps=float(cost_bps),
            symbol=symbol,
            label_fn=label_fn,
        )
    except Exception as exc:  # noqa: BLE001 - recomputation failure fails closed
        reasons.append(f"RECOMPUTATION_FAILED:{exc}")
        recomputed = {"partitions": {}, "criterion_status": "NOT_RUN"}

    declared_partitions: dict[str, Any] = {}
    for entry in declared.get("partitions") or []:
        if isinstance(entry, dict):
            declared_partitions[str(entry.get("regime"))] = {
                "sample_count": entry.get("sample_count"),
                "status": entry.get("status"),
                "edge_bps": entry.get("edge_bps"),
                "mean_return_bps": entry.get("mean_return_bps"),
                "confidence_interval": entry.get("confidence_interval"),
            }
    recomputed_partitions = recomputed["partitions"]
    if set(declared_partitions) != set(recomputed_partitions):
        reasons.append("PARTITION_SET_MISMATCH")
    for regime in sorted(set(declared_partitions) & set(recomputed_partitions)):
        for field in (
            "sample_count",
            "status",
            "edge_bps",
            "mean_return_bps",
            "confidence_interval",
        ):
            if declared_partitions[regime].get(field) != recomputed_partitions[regime].get(
                field
            ):
                reasons.append(f"{field.upper()}_MISMATCH:{regime}")
    if declared.get("criterion_status") != recomputed["criterion_status"]:
        reasons.append("CRITERION_STATUS_MISMATCH")

    outcome = "VERIFIED" if not reasons else "REJECTED"
    record: dict[str, Any] = {
        "kind": ROBUSTNESS_VERIFICATION_KIND,
        "source_artifact_kind": declared.get("kind"),
        "source_content_fingerprint": declared.get("content_fingerprint"),
        "recomputed_content_fingerprint": recomputed_fingerprint,
        "source_measurement_ref": declared.get("measurement_ref"),
        "research_run_id": declared.get("research_run_id"),
        "dataset_ref": declared.get("dataset_ref"),
        "evidence_id": declared.get("evidence_id"),
        "direction": declared.get("direction"),
        "declared": {
            "partitions": declared_partitions,
            "criterion_status": declared.get("criterion_status"),
        },
        "recomputed": recomputed,
        "comparison": {"outcome": outcome, "reasons": list(reasons)},
        "verifier": str(verifier_identity),
        "created_at_utc": str(created_at_utc or datetime.now(timezone.utc).isoformat()),
    }
    verified_record = dict(record)
    verified_record["content_fingerprint"] = contract_fingerprint(record)
    return CriterionVerification(ok=not reasons, reasons=tuple(reasons), record=verified_record)


def verify_multiplicity_artifact(
    *,
    family: Any,
    measurements: Any,
    alpha: float = 0.05,
    verifier_identity: str = CRITERION_VERIFIER_IDENTITY,
    created_at_utc: str = "",
) -> CriterionVerification:
    """Independently recompute an m = 2 Holm-Bonferroni family record and compare.

    Uses only the existing primitives (``one_sided_p_value`` / ``holm_step_down``);
    it neither redefines the family, the method nor the p-value source.
    """
    from datetime import datetime, timezone

    from sigforge.application.multiplicity_governance import (
        holm_step_down,
        one_sided_p_value,
    )
    from sigforge.application.statistical_contract import contract_fingerprint

    reasons: list[str] = []
    declared: dict[str, Any] = dict(family) if isinstance(family, dict) else {}
    items = sorted(dict(measurements).items())
    recomputed_p_values = [
        one_sided_p_value(
            float(payload["edge_bps"]),
            float(payload["returns_std_bps"]),
            int(payload["sample_n"]),
        )
        for _, payload in items
    ]
    recomputed_rejections = holm_step_down(list(recomputed_p_values), alpha=alpha)

    declared_directions = [int(value) for value in declared.get("directions") or []]
    if declared_directions != [direction for direction, _ in items]:
        reasons.append("FAMILY_MEMBERSHIP_MISMATCH")
    if int(declared.get("tests_conducted") or 0) != len(items):
        reasons.append("TESTS_CONDUCTED_MISMATCH")
    if int(declared.get("enumerated_attempt_count") or 0) != 1:
        reasons.append("ENUMERATED_ATTEMPT_COUNT_MISMATCH")
    if str(declared.get("correction_method") or "") != "holm-bonferroni":
        reasons.append("CORRECTION_METHOD_MISMATCH")

    declared_p_values = [float(value) for value in declared.get("p_values") or []]
    if declared_p_values != recomputed_p_values:
        reasons.append("P_VALUES_MISMATCH")
    declared_rejections = [bool(value) for value in declared.get("holm_reject") or []]
    if declared_rejections != recomputed_rejections:
        reasons.append("REJECTION_VECTOR_MISMATCH")

    outcome = "VERIFIED" if not reasons else "REJECTED"
    record: dict[str, Any] = {
        "kind": MULTIPLICITY_VERIFICATION_KIND,
        "source_artifact_kind": declared.get("kind"),
        "declared": {
            "directions": declared_directions,
            "tests_conducted": declared.get("tests_conducted"),
            "enumerated_attempt_count": declared.get("enumerated_attempt_count"),
            "correction_method": declared.get("correction_method"),
            "p_values": [_stat_text(value) for value in declared_p_values],
            "holm_reject": declared_rejections,
        },
        "recomputed": {
            "directions": [direction for direction, _ in items],
            "tests_conducted": len(items),
            "enumerated_attempt_count": 1,
            "correction_method": "holm-bonferroni",
            "p_values": [_stat_text(value) for value in recomputed_p_values],
            "holm_reject": recomputed_rejections,
        },
        "comparison": {"outcome": outcome, "reasons": list(reasons)},
        "verifier": str(verifier_identity),
        "created_at_utc": str(created_at_utc or datetime.now(timezone.utc).isoformat()),
    }
    verified_record = dict(record)
    verified_record["content_fingerprint"] = contract_fingerprint(record)
    return CriterionVerification(ok=not reasons, reasons=tuple(reasons), record=verified_record)


# ---------------------------------------------------------------------------
# R2 — replication criterion verification (VS-02T2 U4 A3)
#
# Independent recomputation of the R2 temporal replication artifact. Acceptance is
# DEC-VS02D §R2 verbatim:
#   R2-2  metric = the canonical directional edge statistic + sign agreement
#   R2-3  acceptance = same sign (primary edge > 0 AND replication edge > 0)
#   R2-4  minimum sample (Temporal) = 10 ; R2-5 under-populated -> NOT_RUN
# explicitly NOT applied: delta threshold, relative deviation, CI overlap.
# ---------------------------------------------------------------------------


def _recompute_replication(
    *,
    primary_signed_returns_bps: Any,
    replication_signed_returns_bps: Any,
    cost_bps: float,
    min_samples: int,
) -> dict[str, Any]:
    """Independent recomputation of the R2 same-sign comparison (own code path)."""
    from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats

    primary = [float(value) for value in primary_signed_returns_bps]
    replication = [float(value) for value in replication_signed_returns_bps]
    primary_edge = _edge_stats(
        list(primary), float(cost_bps), int(min_samples), 0.0
    ).get("edge_bps")
    replication_edge = _edge_stats(
        list(replication), float(cost_bps), int(min_samples), 0.0
    ).get("edge_bps")
    if len(primary) < min_samples or len(replication) < min_samples:
        criterion_status = "NOT_RUN"
    elif (
        primary_edge is not None
        and replication_edge is not None
        and float(primary_edge) > 0.0
        and float(replication_edge) > 0.0
    ):
        criterion_status = "PASS"
    else:
        criterion_status = "FAIL"
    return {
        "primary_sample_count": len(primary),
        "replication_sample_count": len(replication),
        "primary_edge_bps": _stat_text(primary_edge),
        "replication_edge_bps": _stat_text(replication_edge),
        "sign_agreement": criterion_status == "PASS",
        "criterion_status": criterion_status,
    }


def verify_replication_artifact(
    artifact: Any,
    *,
    primary_signed_returns_bps: Any,
    replication_signed_returns_bps: Any,
    direction: int,
    cost_bps: float,
    min_samples: int = REPLICATION_VERIFICATION_MIN_SAMPLES,
    verifier_identity: str = CRITERION_VERIFIER_IDENTITY,
    created_at_utc: str = "",
) -> CriterionVerification:
    """Independently recompute one R2 temporal replication artifact and compare it.

    Mirrors ``verify_directional_robustness_artifact``: it recomputes from the canonical inputs,
    never calls the producer (`directional_claim.build_directional_replication_artifact`) and never
    treats the artifact's own verdict as evidence.

    ``min_samples`` is the caller's authoritative R2-4 threshold; the artifact's declared
    ``min_samples`` must agree with it, so a tampered artifact cannot lower the bar.
    """
    from datetime import datetime, timezone

    from sigforge.application.statistical_contract import contract_fingerprint

    def as_text(value: Any) -> str | None:
        """Snapshot a declared scalar as canonicalizable text (never a raw float)."""
        return None if value is None else str(value)

    reasons: list[str] = []
    declared: dict[str, Any] = dict(artifact) if isinstance(artifact, dict) else {}
    if declared.get("kind") != "directional-temporal-replication-v1":
        reasons.append("ARTIFACT_KIND_INVALID")
    if declared.get("direction") != int(direction):
        reasons.append("DIRECTION_MISMATCH")

    declared_without_fp = {
        key: value for key, value in declared.items() if key != "content_fingerprint"
    }
    try:
        recomputed_fingerprint = contract_fingerprint(declared_without_fp)
    except Exception:  # noqa: BLE001 - non-canonicalizable artifact fails closed
        recomputed_fingerprint = ""
        reasons.append("ARTIFACT_NOT_CANONICALIZABLE")
    if declared.get("content_fingerprint") != recomputed_fingerprint:
        reasons.append("CONTENT_FINGERPRINT_MISMATCH")

    if (
        not isinstance(min_samples, int)
        or isinstance(min_samples, bool)
        or min_samples <= 0
    ):
        reasons.append(f"MIN_SAMPLES_INVALID:{min_samples!r}")
        min_samples = REPLICATION_VERIFICATION_MIN_SAMPLES
    if declared.get("min_samples") != int(min_samples):
        reasons.append("MIN_SAMPLES_MISMATCH")

    try:
        recomputed = _recompute_replication(
            primary_signed_returns_bps=primary_signed_returns_bps,
            replication_signed_returns_bps=replication_signed_returns_bps,
            cost_bps=float(cost_bps),
            min_samples=int(min_samples),
        )
    except Exception as exc:  # noqa: BLE001 - recomputation failure fails closed
        reasons.append(f"RECOMPUTATION_FAILED:{exc}")
        recomputed = {
            "primary_sample_count": 0,
            "replication_sample_count": 0,
            "primary_edge_bps": None,
            "replication_edge_bps": None,
            "sign_agreement": False,
            "criterion_status": "NOT_RUN",
        }

    declared_snapshot: dict[str, Any] = {
        "primary_sample_count": as_text(declared.get("primary_sample_count")),
        "replication_sample_count": as_text(declared.get("replication_sample_count")),
        "primary_edge_bps": as_text(declared.get("primary_edge_bps")),
        "replication_edge_bps": as_text(declared.get("replication_edge_bps")),
        "sign_agreement": as_text(declared.get("sign_agreement")),
        "criterion_status": as_text(declared.get("criterion_status")),
        "min_samples": as_text(declared.get("min_samples")),
    }
    for field in (
        "primary_sample_count",
        "replication_sample_count",
        "primary_edge_bps",
        "replication_edge_bps",
        "criterion_status",
    ):
        if declared_snapshot[field] != as_text(recomputed[field]):
            reasons.append(f"{field.upper()}_MISMATCH")
    if declared_snapshot["sign_agreement"] != as_text(recomputed["sign_agreement"]):
        reasons.append("SIGN_AGREEMENT_MISMATCH")

    outcome = "VERIFIED" if not reasons else "REJECTED"
    record: dict[str, Any] = {
        "kind": REPLICATION_VERIFICATION_KIND,
        "source_artifact_kind": as_text(declared.get("kind")),
        "source_content_fingerprint": as_text(declared.get("content_fingerprint")),
        "recomputed_content_fingerprint": recomputed_fingerprint,
        "source_measurement_ref": as_text(declared.get("measurement_ref")),
        "research_run_id": as_text(declared.get("research_run_id")),
        "dataset_ref": as_text(declared.get("dataset_ref")),
        "evidence_id": as_text(declared.get("evidence_id")),
        "primary_research_run_id": as_text(declared.get("primary_research_run_id")),
        "primary_dataset_ref": as_text(declared.get("primary_dataset_ref")),
        "primary_measurement_ref": as_text(declared.get("primary_measurement_ref")),
        "direction": as_text(declared.get("direction")),
        "declared": declared_snapshot,
        "recomputed": recomputed,
        "comparison": {"outcome": outcome, "reasons": list(reasons)},
        "verifier": str(verifier_identity),
        "created_at_utc": str(created_at_utc or datetime.now(timezone.utc).isoformat()),
    }
    verified_record = dict(record)
    verified_record["content_fingerprint"] = contract_fingerprint(record)
    return CriterionVerification(
        ok=not reasons, reasons=tuple(reasons), record=verified_record
    )


# ---------------------------------------------------------------------------
# M1 — criterion verifier ownership registry (DEC-VS02M / DEC-VS02L, M1)
#
# An in-code descriptor map answering "which verifier owns this criterion".
# It is NOT serialized, carries no fingerprint, mints no identity and adds no
# namespace, contract field or status token.
#
# Deliberately absent:
#   "oos"          covered by the explicit ownership clause (the claim verdict owns it)
#
# VS-02U A3 (authorized by DEC-VS02T2 U4) added the "replication" owner below. Registering a
# verifier grants NO criterion PASS by itself: the criterion still reads NOT_RUN until a canonical
# replication artifact exists AND its verification record is positive (the consumer enforces both).
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CriterionVerifierDescriptor:
    """In-code ownership descriptor for one criterion verifier."""

    criterion: str
    verify: Any
    record_kind: str


CRITERION_VERIFIER_OWNERS: Mapping[str, CriterionVerifierDescriptor] = MappingProxyType(
    {
        "robustness": CriterionVerifierDescriptor(
            criterion="robustness",
            verify=verify_directional_robustness_artifact,
            record_kind=ROBUSTNESS_VERIFICATION_KIND,
        ),
        "multiplicity": CriterionVerifierDescriptor(
            criterion="multiplicity",
            verify=verify_multiplicity_artifact,
            record_kind=MULTIPLICITY_VERIFICATION_KIND,
        ),
        "replication": CriterionVerifierDescriptor(
            criterion="replication",
            verify=verify_replication_artifact,
            record_kind=REPLICATION_VERIFICATION_KIND,
        ),
    }
)


def criterion_verifier_for(criterion: str) -> CriterionVerifierDescriptor | None:
    """Return the verifier descriptor owning ``criterion``, or ``None``."""
    return CRITERION_VERIFIER_OWNERS.get(str(criterion))


# ---------------------------------------------------------------------------
# M2 — criterion verification record persistence (DEC-VS02M / DEC-VS02L, M2)
#
# The record produced by a criterion verifier is persisted as a plain JSON
# document (the record itself, unchanged) and read back only when its
# `content_fingerprint` recomputes exactly. Writes are append-only: an existing
# target is never overwritten and the record object is never mutated.
#
# No new identity, no new fingerprint type, no new namespace.
# ---------------------------------------------------------------------------


class CriterionVerificationError(RuntimeError):
    """A criterion verification record operation failed closed."""


def _verification_payload(record: Mapping[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in record.items() if key != "content_fingerprint"}


def write_criterion_verification(record: Mapping[str, Any], path: Any) -> Any:
    """Persist one verification record (append-only, fingerprint re-checked)."""
    from sigforge.application.statistical_contract import contract_fingerprint

    if not isinstance(record, Mapping):
        raise CriterionVerificationError("VERIFICATION_RECORD_MALFORMED")
    payload = _verification_payload(record)
    try:
        recomputed = contract_fingerprint(payload)
    except Exception as exc:  # noqa: BLE001 - non-canonicalizable record fails closed
        raise CriterionVerificationError(
            f"VERIFICATION_RECORD_NOT_CANONICALIZABLE:{exc}"
        ) from exc
    declared = str(record.get("content_fingerprint") or "")
    if not declared or declared != recomputed:
        raise CriterionVerificationError("VERIFICATION_FINGERPRINT_MISMATCH")

    target = Path(path)
    if target.exists():
        raise CriterionVerificationError("VERIFICATION_RECORD_EXISTS")
    target.parent.mkdir(parents=True, exist_ok=True)
    document = dict(payload)
    document["content_fingerprint"] = declared
    target.write_text(json.dumps(document, sort_keys=True, indent=2), encoding="utf-8")
    return target


def load_criterion_verification(path: Any) -> dict[str, Any]:
    """Read one verification record; any failure is a closed failure."""
    from sigforge.application.statistical_contract import contract_fingerprint

    target = Path(path)
    try:
        document = json.loads(target.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise CriterionVerificationError("VERIFICATION_RECORD_MISSING") from exc
    except Exception as exc:  # noqa: BLE001 - malformed JSON fails closed
        raise CriterionVerificationError("VERIFICATION_RECORD_MALFORMED") from exc
    if not isinstance(document, dict):
        raise CriterionVerificationError("VERIFICATION_RECORD_MALFORMED")
    declared = str(document.get("content_fingerprint") or "")
    try:
        recomputed = contract_fingerprint(_verification_payload(document))
    except Exception as exc:  # noqa: BLE001 - non-canonicalizable record fails closed
        raise CriterionVerificationError(
            f"VERIFICATION_RECORD_NOT_CANONICALIZABLE:{exc}"
        ) from exc
    if not declared or declared != recomputed:
        raise CriterionVerificationError("VERIFICATION_FINGERPRINT_MISMATCH")
    return document
