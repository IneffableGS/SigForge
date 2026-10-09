"""M-E canonical orchestration: Qualification -> Candidate -> Package -> Certification.

Thin delegation over existing producers only (form_candidate,
build_evidence_package_from_alpha_evidence, evaluate_evidence_package).
Every non-QUALIFIED / missing input yields an honest status record —
never a fabricated Candidate, Package or CertificationDecision.
No threshold, semantic, identity or namespace changes. Research plane only.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class CertificationPathError(RuntimeError):
    """Certification-path orchestration failed fail-closed."""


@dataclass(frozen=True)
class StageRecord:
    stage: str
    status: str
    detail: str = ""
    artifact_path: str = ""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return path


def qualify_to_candidate(*, qualification: Any, evidence_identity: Any,
                         strategy_definition: Any, candidate_registry: Any,
                         lifecycle_store: Any,
                         qualification_store: Any = None,
                         run_root: Path | str) -> tuple[Any | None, StageRecord]:
    """Form a Candidate from a QUALIFIED result; otherwise an honest record."""
    from sigforge.application.candidate_formation import form_candidate

    run_root = Path(run_root)
    if qualification is None:
        raise CertificationPathError("CERTIFICATION_PATH_QUALIFICATION_MISSING")
    if getattr(qualification, "qualification_status", None) != "QUALIFIED":
        record = StageRecord(
            stage="candidate", status="NO_CANDIDATE",
            detail=f"qualification={getattr(qualification, 'qualification_status', None)}",
        )
        _write_json(run_root / "candidate_status.json",
                    {"stage": record.stage, "status": record.status,
                     "detail": record.detail, "produced_at_utc": _utc_now()})
        return None, record
    try:
        candidate = form_candidate(
            qualification,
            evidence_identity=evidence_identity,
            strategy_definition=strategy_definition,
            qualification_store=qualification_store,
        )
    except Exception as exc:  # noqa: BLE001 - formation refusal is fail-closed
        raise CertificationPathError(f"CANDIDATE_FORMATION_FAILED:{exc}") from exc
    try:
        candidate_registry.register(candidate)
        lifecycle_store.append(candidate.candidate_id, "FORMED",
                               reason="canonical-certification-path")
    except Exception as exc:  # noqa: BLE001 - registry refusal is fail-closed
        raise CertificationPathError(f"CANDIDATE_REGISTRY_FAILED:{exc}") from exc
    path = _write_json(run_root / "candidate.json",
                       json.loads(candidate.model_dump_json()))
    return candidate, StageRecord(stage="candidate", status="CREATED",
                                  artifact_path=str(path))


def candidate_to_package(*, candidate: Any | None, evidence: Any,
                         run: Any, qualification: Any,
                         claim_verdict_ref: str = "",
                         evaluation_contract_ref: str = "",
                         run_root: Path | str) -> tuple[Any | None, StageRecord]:
    """Assemble the EvidencePackage from a real Candidate; otherwise record."""
    from sigforge.application.evidence_package_producer import (
        build_evidence_package_from_alpha_evidence,
    )

    run_root = Path(run_root)
    if candidate is None:
        record = StageRecord(stage="evidence_package", status="NOT_BUILT",
                             detail="no candidate")
        _write_json(run_root / "evidence_package_status.json",
                    {"stage": record.stage, "status": record.status,
                     "detail": record.detail, "produced_at_utc": _utc_now()})
        return None, record
    package = build_evidence_package_from_alpha_evidence(
        evidence=evidence,
        research_run_id=run.research_run_id,
        candidate_id=candidate.candidate_id,
        hypothesis_id=candidate.hypothesis_ref,
        dataset_fingerprint=run.dataset_identity.dataset_identity_fingerprint,
        horizon=int(getattr(evidence, "horizon", 0) or 0),
        research_unit_id=run.research_unit_ref,
        qualification_result_ref=getattr(qualification, "result_id", ""),
        evaluation_contract_ref=evaluation_contract_ref,
        claim_verdict_ref=claim_verdict_ref,
    )
    if package is None:
        record = StageRecord(stage="evidence_package", status="NOT_BUILT",
                             detail="producer refused input")
        _write_json(run_root / "evidence_package_status.json",
                    {"stage": record.stage, "status": record.status,
                     "detail": record.detail, "produced_at_utc": _utc_now()})
        return None, record
    path = _write_json(run_root / "evidence_package.json",
                       json.loads(package.model_dump_json()))
    return package, StageRecord(stage="evidence_package", status="CREATED",
                                artifact_path=str(path))


def package_to_certification(*, package: Any | None,
                             run_root: Path | str) -> tuple[Any | None, StageRecord]:
    """Run the canonical certification entry on a real package; else record."""
    from sigforge.application.research_certification import evaluate_canonical_evidence_package

    run_root = Path(run_root)
    if package is None:
        record = StageRecord(stage="certification", status="NOT_RUN",
                             detail="no package")
        _write_json(run_root / "certification_status.json",
                    {"stage": record.stage, "status": record.status,
                     "detail": record.detail, "produced_at_utc": _utc_now()})
        return None, record
    try:
        decision = evaluate_canonical_evidence_package(package, candidate_eligibility=False)
    except Exception as exc:  # noqa: BLE001 - entry refusal is fail-closed
        raise CertificationPathError(f"CERTIFICATION_ENTRY_FAILED:{exc}") from exc
    path = _write_json(run_root / "certification_decision.json",
                       json.loads(decision.model_dump_json()))
    return decision, StageRecord(stage="certification",
                                 status=str(getattr(decision, "decision", "")),
                                 artifact_path=str(path))

def compose_candidate_eligibility(*, research_qualified: object = None, economic_qualified: object = None, execution_feasible: object = None):
    """M15 canonical composition: RQ + EQ + EF -> CandidateEligible projection.

    Thin delegation to evaluate_candidate_eligibility. Missing inputs stay
    UNKNOWN inside the projection (fail-closed downstream), never PASS.
    """
    from sigforge.application.candidate_eligibility import evaluate_candidate_eligibility

    return evaluate_candidate_eligibility(
        research_qualified=research_qualified,
        economic_qualified=economic_qualified,
        execution_feasible=execution_feasible,
    )


def package_to_certification_gated(*, package: object | None, run_root, research_qualified: object = None, economic_qualified: object = None, execution_feasible: object = None):
    """M15 canonical certification entry: CandidateEligible is REQUIRED.

    Builds the CandidateEligible projection from supplied truths and passes it
    explicitly to evaluate_evidence_package. Never passes None on this path,
    so legacy evaluation cannot be reached through the canonical root.
    """
    from sigforge.application.research_certification import evaluate_evidence_package

    run_root = Path(run_root)
    if package is None:
        record = StageRecord(stage="certification", status="NOT_RUN", detail="no package")
        _write_json(run_root / "certification_status.json", {"stage": record.stage, "status": record.status, "detail": record.detail, "produced_at_utc": _utc_now()})
        return None, record
    eligibility = compose_candidate_eligibility(research_qualified=research_qualified, economic_qualified=economic_qualified, execution_feasible=execution_feasible)
    try:
        decision = evaluate_evidence_package(package, economic_qualified=economic_qualified, candidate_eligibility=eligibility)
    except Exception as exc:
        raise CertificationPathError(f"CERTIFICATION_ENTRY_FAILED:{exc}") from exc
    path = _write_json(run_root / "certification_decision.json", json.loads(decision.model_dump_json()))
    return decision, StageRecord(stage="certification", status=str(getattr(decision, "decision", "")), artifact_path=str(path))
