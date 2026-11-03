"""Directional-claim closure: canonical persistence of the real A2 Directional Claim results.

Closes exactly one seam: the A2 slice produced REAL ``QualificationResult``
artifacts as run-root files, which the canonical stores could not see. This
module persists those **existing** results into the canonical
``QualificationResultStore``, reads them back, verifies them, and hands the
stored result to the **existing** ``canonical_certification_path`` orchestration
so the mainline stops honestly at ``NOT_QUALIFIED``.

No new identity, no new Human Gate, no threshold change, no semantics change:
``R1``/``R2`` stay DEFERRED and are neither implemented nor placeholder-ed, and
no Candidate / EvidencePackage / CertificationDecision is fabricated.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.application.canonical_certification_path import (
    candidate_to_package,
    package_to_certification,
    qualify_to_candidate,
)
from sigforge.application.qualification_result_store import QualificationResultStore
from sigforge.application.qualification_result_verifier import (
    verify_qualification_result,
    verify_qualification_result_reference,
)
from sigforge.contracts.qualification_result import QualificationResult

A2_DIRECTIONS = ("long", "short")
CLOSURE_DIR = "closure"


class DirectionalClaimClosureError(RuntimeError):
    """The closure seam failed closed."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, payload: dict[str, Any]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, sort_keys=True, indent=2), encoding="utf-8")
    return path


def load_directional_qualification_result(direction_dir: Path | str) -> QualificationResult:
    """Read the EXISTING A2 result artifact (accepts raw or store envelope)."""
    path = Path(direction_dir) / "qualification.json"
    if not path.is_file():
        raise DirectionalClaimClosureError(f"A2_QUALIFICATION_ARTIFACT_MISSING:{path}")
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise DirectionalClaimClosureError(f"A2_QUALIFICATION_ARTIFACT_UNREADABLE:{path}") from exc
    if isinstance(doc, dict) and doc.get("kind") == "qualification_result":
        doc = doc.get("result")
    try:
        return QualificationResult.model_validate(doc)
    except Exception as exc:  # noqa: BLE001 - malformed artifact fails closed
        raise DirectionalClaimClosureError(f"A2_QUALIFICATION_ARTIFACT_INVALID:{path}") from exc


def persist_qualification_results(
    *, run_root: Path | str, directions: tuple[str, ...] = A2_DIRECTIONS
) -> dict[str, Any]:
    """Write the existing A2 results into the canonical store and read them back."""
    root = Path(run_root)
    store_root = root / CLOSURE_DIR / "qualification"
    store = QualificationResultStore.from_root(store_root)
    refs: dict[str, dict[str, Any]] = {}
    for direction in directions:
        result = load_directional_qualification_result(root / "directional_claim" / direction)
        target = store_root / direction / "qualification_result.json"
        store.write(result, target)
        # read-back by identity only (no latest/fuzzy/time lookup)
        persisted = store.find_by_id(result.result_id)
        if persisted.model_dump(mode="json") != result.model_dump(mode="json"):
            raise DirectionalClaimClosureError(f"QUALIFICATION_ROUND_TRIP_MISMATCH:{direction}")
        verdict = verify_qualification_result(persisted, store)
        if not verdict.ok:
            raise DirectionalClaimClosureError(
                f"QUALIFICATION_VERIFY_FAILED:{direction}:{','.join(verdict.reasons)}"
            )
        refs[direction] = {
            "result_id": persisted.result_id,
            "artifact": str(target),
            "qualification_status": persisted.qualification_status,
            "claim_status": persisted.claim_status,
            "hypothesis_ref": persisted.hypothesis_ref,
            "research_unit_ref": persisted.research_unit_ref,
            "evaluation_contract_ref": persisted.evaluation_contract_ref,
            "claim_verdict_fingerprint": persisted.claim_verdict_fingerprint,
            "criterion_results": dict(persisted.criterion_results),
            "verified": verdict.ok,
        }
    return {"store": store, "store_root": store_root, "refs": refs, "directions": list(directions)}


def certify_stored_result(
    *,
    store: QualificationResultStore,
    result_id: str,
    run_root: Path | str,
    expected_research_unit: str | None = None,
    expected_hypothesis: str | None = None,
) -> dict[str, Any]:
    """Hand one STORED result to the existing canonical path; record the stop."""
    run_root = Path(run_root)
    reference = verify_qualification_result_reference(
        result_id,
        store=store,
        expected_research_unit=expected_research_unit,
        expected_hypothesis=expected_hypothesis,
    )
    ok, reasons, result = reference
    if result is None:
        raise DirectionalClaimClosureError("QUALIFICATION_REF_UNRESOLVABLE:" + ",".join(reasons))

    candidate, candidate_stage = qualify_to_candidate(
        qualification=result,
        evidence_identity=None,      # unused on the non-QUALIFIED branch
        strategy_definition=None,    # unused on the non-QUALIFIED branch
        candidate_registry=None,     # unused on the non-QUALIFIED branch
        lifecycle_store=None,        # unused on the non-QUALIFIED branch
        qualification_store=store,
        run_root=run_root,
    )
    package, package_stage = candidate_to_package(
        candidate=candidate,
        evidence=None,
        run=None,
        qualification=result,
        run_root=run_root,
    )
    decision, certification_stage = package_to_certification(
        package=package, run_root=run_root
    )
    return {
        "reference_ok": ok,
        "reference_reasons": list(reasons),
        "qualification_status": result.qualification_status,
        "candidate_stage": {"stage": candidate_stage.stage, "status": candidate_stage.status,
                            "detail": candidate_stage.detail},
        "package_stage": {"stage": package_stage.stage, "status": package_stage.status,
                          "detail": package_stage.detail},
        "certification_stage": {"stage": certification_stage.stage,
                                "status": certification_stage.status,
                                "detail": certification_stage.detail},
        "candidate": candidate,
        "package": package,
        "decision": decision,
    }


def run_directional_claim_closure(
    *, run_root: Path | str, directions: tuple[str, ...] = A2_DIRECTIONS
) -> dict[str, Any]:
    """Persist the real A2 results, then run the existing canonical path."""
    root = Path(run_root)
    persisted = persist_qualification_results(run_root=root, directions=directions)
    store = persisted["store"]
    stages: dict[str, Any] = {}
    for direction in persisted["directions"]:
        ref = persisted["refs"][direction]
        stages[direction] = certify_stored_result(
            store=store,
            result_id=ref["result_id"],
            run_root=root / CLOSURE_DIR / direction,
            expected_research_unit=ref["research_unit_ref"],
            expected_hypothesis=ref["hypothesis_ref"],
        )
        # the canonical path must not have fabricated anything downstream
        for name in ("candidate.json", "evidence_package.json", "certification_decision.json"):
            if (root / CLOSURE_DIR / direction / name).exists():
                raise DirectionalClaimClosureError(f"A2_CLOSURE_FABRICATED_ARTIFACT:{direction}:{name}")

    _write_json(root / CLOSURE_DIR / "qualification_store_refs.json", persisted["refs"])
    stage_result = {
        "kind": "a2-closure-stage-result-v1",
        "store_root": str(persisted["store_root"]),
        "results": {
            direction: {
                "result_id": persisted["refs"][direction]["result_id"],
                "qualification_status": persisted["refs"][direction]["qualification_status"],
                "claim_status": persisted["refs"][direction]["claim_status"],
                "round_trip_verified": persisted["refs"][direction]["verified"],
                "reference_reasons": stages[direction]["reference_reasons"],
                "candidate": stages[direction]["candidate_stage"]["status"],
                "evidence_package": stages[direction]["package_stage"]["status"],
                "certification": stages[direction]["certification_stage"]["status"],
            }
            for direction in persisted["directions"]
        },
        "produced_at_utc": _utc_now(),
    }
    _write_json(root / CLOSURE_DIR / "stage_result.json", stage_result)
    return {"persisted": persisted, "stages": stages, "stage_result": stage_result}
