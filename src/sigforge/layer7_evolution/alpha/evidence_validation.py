from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import Any

from sigforge.layer7_evolution.alpha.evidence_envelope import AlphaEvidence
from sigforge.layer7_evolution.alpha.evidence_pipeline import _edge_stats
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_CONSERVATIVE_TCA_BPS,
    PRODUCTION_MIN_EDGE_BPS,
)

EDGE_DERIVATION = "oos_aligned_forward_returns_ci_v1.0"


def _finite_returns(record: dict[str, Any]) -> list[float] | None:
    raw = record.get("window_returns")
    if not isinstance(raw, list) or not raw:
        return None
    out: list[float] = []
    for value in raw:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        number = float(value)
        if not math.isfinite(number):
            return None
        out.append(number)
    return out


def _coerce_sample_n(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return None
    return None


def validate_alpha_evidence(
    record: dict[str, Any] | None,
    *,
    hypothesis_id: str,
    min_edge_bps: float = PRODUCTION_MIN_EDGE_BPS,
    tca_bps: float = PRODUCTION_CONSERVATIVE_TCA_BPS,
    min_samples: int = 10,
    max_age_days: int = 30,
    expected_horizon: str | None = None,
    require_fingerprint: bool = True,
) -> AlphaEvidence | None:
    """Validate one alpha_validation record into system-owned evidence.

    Fail-closed: any missing, malformed, injected, stale, wrong-horizon, or
    insufficient record returns ``None``. Certification uses the canonical
    locked-OOS net-edge CI lower bound.
    """
    if not record:
        return None
    if record.get("measurement_source") != "measured":
        return None
    if record.get("hypothesis_id") != hypothesis_id:
        return None

    returns = _finite_returns(record)
    if returns is None:
        return None

    source = record.get("window_returns_source")
    if not isinstance(source, str) or not source.strip():
        return None

    # HG-04 (Human Gate, APPROVED): the declared economic-evidence type is
    # carried through, never inferred. A missing/unknown value propagates as
    # empty so the Certification Authority fails closed.
    evidence_type = str(record.get("evidence_type") or "")

    sample_n = _coerce_sample_n(record.get("sample_n"))
    if sample_n is None or sample_n < min_samples or len(returns) < min_samples:
        return None

    if expected_horizon is not None:
        record_horizon = str(record.get("horizon") or "")
        if not record_horizon or record_horizon != str(expected_horizon):
            return None

    timestamp = record.get("timestamp")
    if not isinstance(timestamp, str) or not timestamp.strip():
        return None
    try:
        parsed = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    if (datetime.now(timezone.utc) - parsed).total_seconds() > max_age_days * 86400.0:
        return None

    if require_fingerprint:
        fingerprint = record.get("_evidence_trace_id")
        if not isinstance(fingerprint, str) or not fingerprint.strip():
            return None
        fingerprints = {"validation_trace_id": fingerprint}
    else:
        fingerprints = dict(record.get("evidence_fingerprints") or {})

    returns_bps = [value * 10000.0 for value in returns]
    stats = _edge_stats(
        returns_bps,
        cost_bps=tca_bps,
        min_samples=min_samples,
        min_edge_bps=min_edge_bps,
    )
    if stats["edge_bps"] is None or stats["mean_return_bps"] is None:
        return None
    ci = stats["confidence_interval"]
    if not isinstance(ci, dict) or "low" not in ci or "high" not in ci:
        return None

    net_edge = float(stats["edge_bps"])
    gross_edge = float(stats["mean_return_bps"])
    gross_ci = stats.get("gross_confidence_interval")
    if not isinstance(gross_ci, dict) or "low" not in gross_ci or "high" not in gross_ci:
        return None
    return AlphaEvidence(
        alpha_ref=str(record.get("alpha_ref") or ""),
        hypothesis_id=hypothesis_id,
        edge_bps=round(net_edge, 4),
        gross_edge_bps=round(gross_edge, 4),
        tca_bps=float(tca_bps),
        net_edge_bps=round(net_edge, 4),
        ci_low=float(ci["low"]),
        ci_high=float(ci["high"]),
        gross_ci_low_bps=float(gross_ci["low"]),
        gross_ci_high_bps=float(gross_ci["high"]),
        sample_count=int(stats["sample_count"]),
        certified=bool(stats["certified"]),
        evidence_gate_passed=bool(stats["certified"]),
        evidence_type=evidence_type,
        derivation=EDGE_DERIVATION,
        provenance={
            "record_kind": "alpha_validation",
            "measurement_source": "measured",
            "window_returns_count": len(returns),
            "window_returns_source": source,
            "validation_timestamp": timestamp,
            "derivation": EDGE_DERIVATION,
        },
        evidence_fingerprints=fingerprints,
        validated_at=datetime.now(timezone.utc).isoformat(),
    )
