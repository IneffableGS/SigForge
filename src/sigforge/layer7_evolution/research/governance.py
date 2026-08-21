"""Research governance: multiplicity accounting, evidence identity, dataset pins.

Multiplicity enters the verdict as an ADDITIONAL accounting reason; the 22 bps
Certification contract itself is untouched. Evidence ids are deterministic and
dataset fingerprints pin a research result to a fixed manifest.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class MultiplicityStatus:
    tests_conducted: int
    primary_hypothesis_id: str | None = None

    def reasons_for(
        self,
        *,
        hypothesis_id: str,
        net_ci_low_bps: float | None,
        min_ci_bps: float,
    ) -> list[str]:
        reasons: list[str] = []
        if net_ci_low_bps is None:
            reasons.append("CI_UNAVAILABLE")
        elif net_ci_low_bps < min_ci_bps:
            reasons.append(f"CI_BELOW_THRESHOLD:{net_ci_low_bps:.2f}")
        if self.tests_conducted > 1 and hypothesis_id != self.primary_hypothesis_id:
            reasons.append("MULTIPLICITY_CORRECTION_REQUIRED")
        return reasons


def evidence_identity(
    *,
    hypothesis_id: str,
    dataset: str,
    horizon: int,
    direction: str,
    parameters: dict[str, Any] | None = None,
    dataset_fingerprint: str | None = None,
) -> str:
    payload = {
        "hypothesis_id": hypothesis_id,
        "dataset": dataset,
        "horizon": horizon,
        "direction": direction,
        "dataset_fingerprint": dataset_fingerprint,
        "parameters": parameters or {},
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()[:24]


def dataset_fingerprint(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()


def governance_meta(
    *,
    hypothesis_id: str,
    dataset: str,
    dataset_manifest: dict[str, Any],
    horizon: int,
    direction: str,
    model_version: str,
    feature_version: str,
    cost_model_version: str,
    tests_conducted: int,
    primary_hypothesis_id: str | None = None,
    cost_bps: float | None = None,
    venue_verified: bool = False,
    snapshot_manifest_id: str | None = None,
    probe_manifest_id: str | None = None,
    l1_snapshot_id: str | None = None,
) -> dict[str, Any]:
    """Governance block attached to every research evidence record."""
    fp = dataset_fingerprint(dataset_manifest)
    evidence_id = evidence_identity(
        hypothesis_id=hypothesis_id,
        dataset=dataset,
        horizon=horizon,
        direction=direction,
        dataset_fingerprint=fp,
        parameters={
            "model_version": model_version,
            "feature_version": feature_version,
            "cost_model_version": cost_model_version,
            "cost_bps": cost_bps,
        },
    )
    multiplicity = MultiplicityStatus(
        tests_conducted=int(tests_conducted),
        primary_hypothesis_id=primary_hypothesis_id,
    )
    ci_low = None  # CI gate lives in the verdict; multiplicity is additive.
    multiplicity_reasons = multiplicity.reasons_for(
        hypothesis_id=hypothesis_id,
        net_ci_low_bps=ci_low,
        min_ci_bps=0.0,
    )
    return {
        "evidence_id": evidence_id,
        "evidence_version": "v1",
        "snapshot_manifest_id": snapshot_manifest_id,
        "probe_manifest_id": probe_manifest_id,
        "l1_snapshot_id": l1_snapshot_id,
        "dataset": dataset,
        "dataset_fingerprint": fp,
        "multiplicity": {
            "tests_conducted": int(tests_conducted),
            "primary_hypothesis_id": primary_hypothesis_id,
            "correction_required": "MULTIPLICITY_CORRECTION_REQUIRED" in multiplicity_reasons,
        },
        "cost_complete": bool(venue_verified and cost_bps is not None),
        "venue_verified": bool(venue_verified),
        "leakage_status": "none",
    }


def venue_cost_verified_from_provider(
    provider: Any,
    *,
    symbol: str,
    probe_ts_ms: list[int],
) -> bool:
    """venue_cost_verified=True ONLY when a real provider returns non-None
    spread for every probe timestamp. None (UNKNOWN) fails closed."""
    if provider is None or not probe_ts_ms:
        return False
    for ts in probe_ts_ms:
        value = provider.spread_bps(symbol=symbol, ts_ms=ts)
        if value is None:
            return False
    return True
