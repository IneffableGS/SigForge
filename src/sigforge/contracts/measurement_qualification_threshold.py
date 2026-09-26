"""Measurement-only Qualification threshold contract (Human Decision 2026-09-26).

The threshold belongs to the **Measurement Qualification plane** only.  It is a
canonical, self-fingerprinted, append-only governance artifact; it is never
derived from the certification plane (`config/governance.yaml` 22 bps / n>=50),
from the claim plane (200 per cycle x 3) or from the unit's admission budget
(`valid_sample_target` / `measurement_attempt_cap`).

The artifact is only usable when its authority, effective time, plane binding and
measurement-contract binding are all present and verifiable; the producer rejects
anything else (fail-closed, no implicit default, no invented threshold).
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    fingerprint,
    is_hex64,
)

FINGERPRINT_TARGET = "measurement_qualification_threshold_v1"
THRESHOLD_KIND = "measurement_qualification_threshold"
THRESHOLD_VERSION = "measurement-qualification-threshold-v1"

ECONOMIC_EDGE_UNITS = ("bps",)
APPLIES_TO = ("MEASUREMENT_ONLY",)

REASON_MALFORMED = "THRESHOLD_MALFORMED"
REASON_FIELD_MISSING = "THRESHOLD_FIELD_MISSING"
REASON_FINGERPRINT_MISMATCH = "THRESHOLD_FINGERPRINT_MISMATCH"


class MeasurementQualificationThresholdError(RuntimeError):
    """Fail-closed threshold error (machine-readable reason)."""


def _canonical_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def threshold_payload(
    *,
    authority: str,
    effective_at_utc: str,
    minimum_sample_count: int,
    minimum_net_economic_edge: str,
    economic_edge_unit: str,
    applies_to: str,
    measurement_contract_ref: str,
    decided_by: str = "",
    provenance: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The canonical threshold payload (no self-reference)."""
    return {
        "fingerprint_target": FINGERPRINT_TARGET,
        "version": THRESHOLD_VERSION,
        "kind": THRESHOLD_KIND,
        "authority": canonical_identifier(authority, field="threshold.authority"),
        "decided_by": str(decided_by or ""),
        "effective_at_utc": canonical_timestamp(
            effective_at_utc, field="threshold.effective_at_utc"
        ),
        "minimum_sample_count": int(minimum_sample_count),
        "minimum_net_economic_edge": str(Decimal(str(minimum_net_economic_edge))),
        "economic_edge_unit": canonical_identifier(
            economic_edge_unit, field="threshold.economic_edge_unit"
        ),
        "applies_to": canonical_identifier(applies_to, field="threshold.applies_to"),
        "measurement_contract_ref": canonical_identifier(
            measurement_contract_ref, field="threshold.measurement_contract_ref"
        ),
        "provenance": dict(provenance or {}),
    }


def threshold_fingerprint(payload: Mapping[str, Any]) -> str:
    """Canonical threshold fingerprint (the stored field never hashes itself)."""
    return fingerprint(
        {key: value for key, value in payload.items() if key != "threshold_fingerprint"}
    )


def seal_threshold(payload: Mapping[str, Any]) -> dict[str, Any]:
    sealed = {key: value for key, value in payload.items() if key != "threshold_fingerprint"}
    sealed["threshold_fingerprint"] = threshold_fingerprint(sealed)
    return sealed


def threshold_bytes(payload: Mapping[str, Any]) -> bytes:
    """Canonical bytes of the persisted threshold record (sealed form)."""
    return (_canonical_json(payload) + "\n").encode("utf-8")


def load_threshold(path: str | Path) -> dict[str, Any]:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - unreadable threshold is BLOCK
        raise MeasurementQualificationThresholdError(
            f"{REASON_MALFORMED}:{path}"
        ) from exc
    if not isinstance(document, dict):
        raise MeasurementQualificationThresholdError(f"{REASON_MALFORMED}:{path}")
    return document


def threshold_from_document(document: Any) -> dict[str, Any]:
    """Accept either an already-loaded mapping or a filesystem path."""
    if isinstance(document, Mapping):
        return dict(document)
    return load_threshold(Path(str(document)))


def verify_threshold(payload: Mapping[str, Any]) -> tuple[bool, tuple[str, ...]]:
    """Fail-closed structural + self-fingerprint verification."""
    if not isinstance(payload, Mapping):
        return False, (REASON_MALFORMED,)
    reasons: list[str] = []
    required = (
        "fingerprint_target",
        "version",
        "kind",
        "authority",
        "effective_at_utc",
        "minimum_sample_count",
        "minimum_net_economic_edge",
        "economic_edge_unit",
        "applies_to",
        "measurement_contract_ref",
        "threshold_fingerprint",
    )
    for key in required:
        if payload.get(key) in (None, "", (), [], {}):
            reasons.append(f"{REASON_FIELD_MISSING}:{key}")
    if reasons:
        return False, tuple(reasons)
    if payload.get("fingerprint_target") != FINGERPRINT_TARGET:
        reasons.append(f"{REASON_MALFORMED}:fingerprint_target")
    if payload.get("kind") != THRESHOLD_KIND:
        reasons.append(f"{REASON_MALFORMED}:kind")
    if not is_hex64(str(payload.get("threshold_fingerprint"))):
        reasons.append(f"{REASON_MALFORMED}:threshold_fingerprint")
    elif str(payload["threshold_fingerprint"]) != threshold_fingerprint(payload):
        reasons.append(REASON_FINGERPRINT_MISMATCH)
    if payload.get("economic_edge_unit") not in ECONOMIC_EDGE_UNITS:
        reasons.append(f"{REASON_MALFORMED}:economic_edge_unit")
    if payload.get("applies_to") not in APPLIES_TO:
        reasons.append(f"{REASON_MALFORMED}:applies_to")
    if not isinstance(payload.get("minimum_sample_count"), int) or (
        int(payload["minimum_sample_count"]) < 0
    ):
        reasons.append(f"{REASON_MALFORMED}:minimum_sample_count")
    try:
        edge = Decimal(str(payload.get("minimum_net_economic_edge")))
        if not edge.is_finite():
            raise InvalidOperation
    except (InvalidOperation, TypeError, ValueError):
        reasons.append(f"{REASON_MALFORMED}:minimum_net_economic_edge")
    return (not reasons), tuple(reasons)


def assert_threshold(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Fail-closed convenience wrapper used by the producer."""
    ok, reasons = verify_threshold(payload)
    if not ok:
        raise MeasurementQualificationThresholdError(";".join(reasons))
    return dict(payload)


def minimum_net_economic_edge_decimal(payload: Mapping[str, Any]) -> Decimal:
    return Decimal(str(payload["minimum_net_economic_edge"]))
