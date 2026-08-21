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
) -> str:
    payload = {
        "hypothesis_id": hypothesis_id,
        "dataset": dataset,
        "horizon": horizon,
        "direction": direction,
        "parameters": parameters or {},
    }
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True).encode("utf-8")
    ).hexdigest()[:24]


def dataset_fingerprint(manifest: dict[str, Any]) -> str:
    return hashlib.sha256(
        json.dumps(manifest, sort_keys=True).encode("utf-8")
    ).hexdigest()
