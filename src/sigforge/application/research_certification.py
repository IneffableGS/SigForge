"""Generic certification entry - unique final certification authority.

Produces an immutable CertificationDecision from a sealed research evidence
package. Statistical thresholds are NOT lowered: CI-low >= 22 bps,
n >= 50, expected net edge > 0, plus explicit OOS/Robustness/Replication/
Multiplicity/Evidence/Provenance criteria. Missing/invalid criteria,
fingerprints, or provenance never produce CERTIFIED.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from sigforge.contracts.certification_decision import CertificationDecision
from sigforge.layer7_evolution.alpha.production_contract import (
    PRODUCTION_MIN_EDGE_BPS,
)

DEFAULT_RULES_VERSION = "cert-v1"
DEFAULT_MIN_SAMPLES = 50


def _sha256_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _canonical(package: dict) -> str:
    return json.dumps(package, sort_keys=True, separators=(",", ":"))


def _criterion(package: dict, name: str) -> str:
    value = (package.get("criteria") or {}).get(name)
    return value if value in {"PASS", "FAIL", "NOT_RUN", "INVALID"} else "INVALID"


def evaluate_certification(
    package: dict,
    *,
    min_net_ci_low_bps: float = PRODUCTION_MIN_EDGE_BPS,
    min_samples: int = DEFAULT_MIN_SAMPLES,
    rules_version: str = DEFAULT_RULES_VERSION,
) -> CertificationDecision:
    """Evaluate a sealed evidence package into an immutable decision."""
    fingerprint = package.get("evidence_fingerprint")
    if not fingerprint or len(fingerprint) != 64:
        return _invalid(package, "evidence_fingerprint missing or malformed")
    candidate_id = str(package.get("candidate_id") or "")
    research_run_id = str(package.get("research_run_id") or "")
    hypothesis_id = str(package.get("hypothesis_id") or "")
    if not (candidate_id and research_run_id and hypothesis_id):
        return _invalid(package, "candidate/research_run/hypothesis identity incomplete")

    criteria_results: dict[str, str] = {
        name: _criterion(package, name)
        for name in (
            "oos",
            "robustness",
            "replication",
            "multiplicity",
            "evidence_integrity",
            "provenance_integrity",
        )
    }
    numbers = package.get("numbers") or {}
    net_ci_low = numbers.get("net_ci_low_bps")
    sample_count = numbers.get("sample_count")
    net_edge = numbers.get("net_edge_bps")
    ci_ok = isinstance(net_ci_low, (int, float)) and net_ci_low >= min_net_ci_low_bps
    n_ok = isinstance(sample_count, int) and sample_count >= min_samples
    net_ok = isinstance(net_edge, (int, float)) and net_edge > 0
    criteria_results["ci_low_ge_22bps"] = "PASS" if ci_ok else "FAIL"
    criteria_results["n_ge_50"] = "PASS" if n_ok else "FAIL"
    criteria_results["net_gt_0"] = "PASS" if net_ok else "FAIL"

    reasons: list[str] = []
    for name, value in criteria_results.items():
        if value != "PASS":
            reasons.append(f"{name}={value}")
    decision = "CERTIFIED" if not reasons else "NOT_CERTIFIED"
    payload = {
        "candidate_id": candidate_id,
        "research_run_id": research_run_id,
        "hypothesis_id": hypothesis_id,
        "rules_version": rules_version,
        "package_canonical": _canonical(package),
    }
    decision_id = _sha256_text(_canonical(payload))
    decision_fingerprint = _sha256_text(
        f"{decision_id}|{decision}|{_canonical(criteria_results)}"
    )
    return CertificationDecision(
        candidate_id=candidate_id,
        research_run_id=research_run_id,
        hypothesis_id=hypothesis_id,
        decision=decision,
        decision_reason="; ".join(reasons) if reasons else "all criteria PASS",
        criteria_results=criteria_results,
        evidence_fingerprint=fingerprint,
        certification_rules_version=rules_version,
        decision_id=decision_id,
        decision_fingerprint=decision_fingerprint,
        decision_timestamp_utc=CertificationDecision.now_utc(),
    )


def _invalid(package: dict, reason: str) -> CertificationDecision:
    fingerprint = package.get("evidence_fingerprint")
    if not isinstance(fingerprint, str) or len(fingerprint) != 64:
        fingerprint = "0" * 64
    decision = CertificationDecision(
        candidate_id=str(package.get("candidate_id") or "unknown"),
        research_run_id=str(package.get("research_run_id") or "unknown"),
        hypothesis_id=str(package.get("hypothesis_id") or "unknown"),
        decision="INVALID",
        decision_reason=reason,
        criteria_results={},
        evidence_fingerprint=fingerprint,
        certification_rules_version=str(package.get("rules_version") or DEFAULT_RULES_VERSION),
        decision_id=_sha256_text("invalid:" + _canonical(package)),
        decision_fingerprint=_sha256_text("invalid-fingerprint"),
        decision_timestamp_utc=CertificationDecision.now_utc(),
    )
    return decision


def write_decision(decision: CertificationDecision, target: str | Path) -> Path:
    path = Path(target)
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        raise FileExistsError(f"refusing to overwrite decision artifact: {path}")
    path.write_text(decision.model_dump_json(indent=2), encoding="utf-8")
    return path


def load_decision(path: str | Path) -> CertificationDecision:
    return CertificationDecision.model_validate_json(Path(path).read_text(encoding="utf-8"))
