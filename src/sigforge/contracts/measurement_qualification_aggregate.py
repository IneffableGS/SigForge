"""Measurement-only Qualification aggregate definition (Human Decision 2026-09-26).

The Measurement Qualification plane has exactly ONE aggregate economic-edge
definition, authorized by Human Decision `HG-MQ-AGGREGATE-2026-09-26`:

    aggregate_net_economic_edge_bps
        = SUM(net_pnl) / SUM(entry_notional) * 10,000

It is built strictly on the existing ``bm-economic-edge-roundtrip-v1`` field
semantics (``net_pnl`` and ``entry_notional`` from the canonical EconomicSample),
uses the same 1e-6 bps quantization as the canonical per-sample ``net_bps``
(ROUND_HALF_EVEN), and includes EVERY valid EconomicSample — no mean, median,
trimmed mean, weighting, best-N/worst-N, positive-only filtering or sample
reselection is permitted.

Without this artifact the producer must refuse to aggregate (fail-closed).
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

from sigforge.contracts.canonical_serialization import (
    canonical_identifier,
    canonical_timestamp,
    fingerprint,
    is_hex64,
)

FINGERPRINT_TARGET = "measurement_qualification_aggregate_v1"
AGGREGATE_KIND = "measurement_qualification_aggregate"
AGGREGATE_VERSION = "measurement-qualification-aggregate-v1"

#: The one authorized aggregate definition token.
AGGREGATE_DEFINITION = "cumulative_net_pnl_over_cumulative_entry_notional_x10000"
AGGREGATE_FORMULA = "SUM(net_pnl) / SUM(entry_notional) * 10000"

PLANE = "MEASUREMENT_QUALIFICATION"
APPLIES_TO = ("MEASUREMENT_ONLY",)
ECONOMIC_EDGE_UNITS = ("bps",)

_BPS = Decimal("10000")
_BPS_QUANTUM = Decimal("0.000001")

REASON_MALFORMED = "AGGREGATE_MALFORMED"
REASON_FIELD_MISSING = "AGGREGATE_FIELD_MISSING"
REASON_FINGERPRINT_MISMATCH = "AGGREGATE_FINGERPRINT_MISMATCH"
REASON_DEFINITION_UNSUPPORTED = "AGGREGATE_DEFINITION_UNSUPPORTED"
REASON_NO_SAMPLES = "AGGREGATE_NO_SAMPLES"


class MeasurementQualificationAggregateError(RuntimeError):
    """Fail-closed aggregate error (machine-readable reason)."""


def _canonical_json(payload: Mapping[str, Any]) -> str:
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def aggregate_payload(
    *,
    decision_id: str,
    authority: str,
    effective_at_utc: str,
    measurement_contract_ref: str,
    rationale: str = "",
    decided_by: str = "",
    provenance: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The canonical aggregate-definition payload (no self-reference)."""
    return {
        "fingerprint_target": FINGERPRINT_TARGET,
        "version": AGGREGATE_VERSION,
        "kind": AGGREGATE_KIND,
        "decision_id": canonical_identifier(decision_id, field="aggregate.decision_id"),
        "plane": PLANE,
        "applies_to": APPLIES_TO[0],
        "aggregate_definition": AGGREGATE_DEFINITION,
        "aggregate_formula": AGGREGATE_FORMULA,
        "economic_edge_unit": ECONOMIC_EDGE_UNITS[0],
        "measurement_contract_ref": canonical_identifier(
            measurement_contract_ref, field="aggregate.measurement_contract_ref"
        ),
        "authority": canonical_identifier(authority, field="aggregate.authority"),
        "decided_by": str(decided_by or ""),
        "effective_at_utc": canonical_timestamp(
            effective_at_utc, field="aggregate.effective_at_utc"
        ),
        "rationale": str(rationale or ""),
        "provenance": dict(provenance or {}),
    }


def aggregate_fingerprint(payload: Mapping[str, Any]) -> str:
    """Canonical aggregate fingerprint (the stored field never hashes itself)."""
    return fingerprint(
        {
            key: value
            for key, value in payload.items()
            if key != "aggregate_fingerprint"
        }
    )


def seal_aggregate(payload: Mapping[str, Any]) -> dict[str, Any]:
    sealed = {
        key: value for key, value in payload.items() if key != "aggregate_fingerprint"
    }
    sealed["aggregate_fingerprint"] = aggregate_fingerprint(sealed)
    return sealed


def aggregate_bytes(payload: Mapping[str, Any]) -> bytes:
    """Canonical bytes of the persisted aggregate record (sealed form)."""
    return (_canonical_json(payload) + "\n").encode("utf-8")


def load_aggregate(path: str | Path) -> dict[str, Any]:
    try:
        document = json.loads(Path(path).read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - unreadable aggregate is BLOCK
        raise MeasurementQualificationAggregateError(
            f"{REASON_MALFORMED}:{path}"
        ) from exc
    if not isinstance(document, dict):
        raise MeasurementQualificationAggregateError(f"{REASON_MALFORMED}:{path}")
    return document


def aggregate_from_document(document: Any) -> dict[str, Any]:
    """Accept either an already-loaded mapping or a filesystem path."""
    if isinstance(document, Mapping):
        return dict(document)
    return load_aggregate(Path(str(document)))


def verify_aggregate(payload: Mapping[str, Any]) -> tuple[bool, tuple[str, ...]]:
    """Fail-closed structural + self-fingerprint verification."""
    if not isinstance(payload, Mapping):
        return False, (REASON_MALFORMED,)
    reasons: list[str] = []
    required = (
        "fingerprint_target",
        "version",
        "kind",
        "decision_id",
        "plane",
        "applies_to",
        "aggregate_definition",
        "aggregate_formula",
        "economic_edge_unit",
        "measurement_contract_ref",
        "authority",
        "effective_at_utc",
        "aggregate_fingerprint",
    )
    for key in required:
        if payload.get(key) in (None, "", (), [], {}):
            reasons.append(f"{REASON_FIELD_MISSING}:{key}")
    if reasons:
        return False, tuple(reasons)
    if payload.get("fingerprint_target") != FINGERPRINT_TARGET:
        reasons.append(f"{REASON_MALFORMED}:fingerprint_target")
    if payload.get("kind") != AGGREGATE_KIND:
        reasons.append(f"{REASON_MALFORMED}:kind")
    if payload.get("plane") != PLANE:
        reasons.append(f"{REASON_MALFORMED}:plane")
    if payload.get("applies_to") not in APPLIES_TO:
        reasons.append(f"{REASON_MALFORMED}:applies_to")
    if payload.get("aggregate_definition") != AGGREGATE_DEFINITION:
        reasons.append(REASON_DEFINITION_UNSUPPORTED)
    if payload.get("aggregate_formula") != AGGREGATE_FORMULA:
        reasons.append(REASON_DEFINITION_UNSUPPORTED)
    if payload.get("economic_edge_unit") not in ECONOMIC_EDGE_UNITS:
        reasons.append(f"{REASON_MALFORMED}:economic_edge_unit")
    if not is_hex64(str(payload.get("aggregate_fingerprint"))):
        reasons.append(f"{REASON_MALFORMED}:aggregate_fingerprint")
    elif str(payload["aggregate_fingerprint"]) != aggregate_fingerprint(payload):
        reasons.append(REASON_FINGERPRINT_MISMATCH)
    return (not reasons), tuple(reasons)


def assert_aggregate(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Fail-closed convenience wrapper used by the producer."""
    ok, reasons = verify_aggregate(payload)
    if not ok:
        raise MeasurementQualificationAggregateError(";".join(reasons))
    return dict(payload)


def aggregate_net_bps(
    samples: Sequence[Mapping[str, Any] | tuple[Decimal, Decimal]],
) -> Decimal:
    """Cumulative net economic edge over ALL supplied valid samples.

    ``samples`` are either ``EconomicSample``-like mappings exposing
    ``net_pnl`` / ``entry_notional`` or ``(net_pnl, entry_notional)`` tuples.
    Every supplied sample is included; nothing is filtered, weighted or replaced.
    """
    total_pnl = Decimal("0")
    total_notional = Decimal("0")
    count = 0
    for sample in samples:
        if isinstance(sample, Mapping):
            pnl = sample.get("net_pnl")
            notional = sample.get("entry_notional")
        else:
            pnl, notional = sample
        if pnl is None or notional is None:
            raise MeasurementQualificationAggregateError("AGGREGATE_SAMPLE_INCOMPLETE")
        try:
            pnl_value = Decimal(str(pnl))
            notional_value = Decimal(str(notional))
        except (InvalidOperation, TypeError, ValueError) as exc:
            raise MeasurementQualificationAggregateError(
                "AGGREGATE_SAMPLE_INVALID"
            ) from exc
        total_pnl += pnl_value
        total_notional += notional_value
        count += 1
    if count == 0:
        raise MeasurementQualificationAggregateError(REASON_NO_SAMPLES)
    if total_notional <= 0:
        raise MeasurementQualificationAggregateError("AGGREGATE_NOTIONAL_INVALID")
    return (total_pnl / total_notional * _BPS).quantize(
        _BPS_QUANTUM, rounding=ROUND_HALF_EVEN
    )


def aggregate_totals(
    samples: Sequence[Mapping[str, Any] | tuple[Decimal, Decimal]],
) -> tuple[Decimal, Decimal]:
    """``(SUM(net_pnl), SUM(entry_notional))`` over ALL supplied samples."""
    total_pnl = Decimal("0")
    total_notional = Decimal("0")
    for sample in samples:
        if isinstance(sample, Mapping):
            pnl, notional = sample.get("net_pnl"), sample.get("entry_notional")
        else:
            pnl, notional = sample
        total_pnl += Decimal(str(pnl))
        total_notional += Decimal(str(notional))
    if total_notional <= 0:
        raise MeasurementQualificationAggregateError("AGGREGATE_NOTIONAL_INVALID")
    return total_pnl, total_notional
