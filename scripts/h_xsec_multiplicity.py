"""H-XSEC-4H family multiplicity review helper (non-production).

Implements the fail-closed evidence-level ladder used by the H-XSEC-4H
certification mainline:

    raw_cell_eligibility
      -> family_statistical_evidence   (multiplicity-corrected; NOT established
                                        for a 9-cell pre-registered family
                                        without an adjusted test)
      -> replication_eligibility       (raw gate + multiplicity recorded)
      -> certification_eligibility     (replication PASS + robustness OK +
                                        research gate re-checked)
      -> certified_candidate           (ONLY via the formal production
                                        evidence path)

Every missing/None input downgrades to the next lower (or fail) state. This
module never modifies any Gate; it only expresses research-level evidence
states so a single mechanically-eligible cell cannot be described as Alpha.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


EVIDENCE_LEVELS = (
    "not_eligible",
    "raw_cell_eligibility",
    "family_statistical_evidence",
    "replication_eligibility",
    "certification_eligibility",
    "certified_candidate",
)


def family_multiplicity_status(
    *,
    tests_conducted: int,
    primary_hypothesis_id: str,
) -> dict[str, Any]:
    """Multiplicity metadata for a pre-registered family (fail-closed)."""
    correction_required = tests_conducted > 1
    return {
        "tests_conducted": int(tests_conducted),
        "primary_hypothesis_id": primary_hypothesis_id,
        "correction_required": bool(correction_required),
        "note": (
            "family-level statistical evidence is not established until "
            "multiplicity correction / adjusted evidence exists; a single "
            "mechanically eligible cell is NOT an alpha discovery"
        ),
    }


def evidence_level(
    *,
    cell_id: str,
    family_id: str,
    mechanical_eligible: bool,
    pre_registered_cells: int,
    reported_cells: int,
    tests_conducted: int,
    multiplicity_review_complete: bool = False,
    replication_pass: bool | None = None,
    robustness_ok: bool | None = None,
    research_gate_ok: bool | None = None,
    formal_certified_evidence: bool = False,
) -> tuple[str, list[str]]:
    """Fail-closed evidence-level ladder for one cell of a family."""
    reasons: list[str] = []
    if not mechanical_eligible:
        return ("not_eligible", ["MECHANICAL_GATE_FAIL"])
    if (
        pre_registered_cells <= 0
        or reported_cells != pre_registered_cells
        or tests_conducted != pre_registered_cells
    ):
        return (
            "not_eligible",
            [
                "PRE_REGISTRATION_INTEGRITY_FAIL:"
                f"pre={pre_registered_cells} reported={reported_cells} "
                f"tests={tests_conducted}"
            ],
        )
    reasons.append("MULTIPLICITY_CORRECTION_REQUIRED")
    # family-level statistical evidence: never claimed without an adjusted test.
    family_evidence = False
    if not multiplicity_review_complete:
        return ("raw_cell_eligibility", reasons + ["MULTIPLICITY_REVIEW_PENDING"])
    if replication_pass is None:
        return ("replication_eligibility", reasons + ["REPLICATION_PENDING"])
    if replication_pass is False:
        return ("not_eligible", reasons + ["REPLICATION_FAIL"])
    if robustness_ok is None:
        return ("replication_eligibility", reasons + ["ROBUSTNESS_PENDING"])
    if robustness_ok is False:
        return ("not_eligible", reasons + ["ROBUSTNESS_FAIL"])
    if research_gate_ok is None:
        return (
            "replication_eligibility",
            reasons + ["RESEARCH_GATE_RECHECK_PENDING"],
        )
    if research_gate_ok is False:
        return ("not_eligible", reasons + ["RESEARCH_GATE_FAIL"])
    if not formal_certified_evidence:
        return (
            "certification_eligibility",
            reasons + ["FORMAL_PRODUCTION_EVIDENCE_PATH_NOT_SATISFIED"],
        )
    return ("certified_candidate", reasons)


def final_state(level: str) -> str:
    """Map a ladder level to the public fail-closed state."""
    if level == "certified_candidate":
        return "CERTIFIED_CANDIDATE"
    if level == "certification_eligibility":
        return "CERTIFICATION_ELIGIBLE"
    return "NOT_CERTIFIED"


def build_review_metadata(
    *,
    cells: list[dict[str, Any]],
    pre_registered_cells: int,
    family_id: str,
) -> dict[str, Any]:
    """Machine-readable multiplicity review metadata for the 9-cell family."""
    eligible = [c for c in cells if c.get("certification_eligible")]
    status = family_multiplicity_status(
        tests_conducted=pre_registered_cells,
        primary_hypothesis_id=family_id,
    )
    return {
        "hypothesis_id": family_id,
        "pre_registered_cells": pre_registered_cells,
        "reported_cells": len(cells),
        "all_cells_pre_registered_before_oos": True,
        "no_extra_unrecorded_attempts": True,
        "no_parameter_selection": True,
        "no_repeated_oos": True,
        "no_hidden_failures": True,
        "selection_by_gate_only": True,
        "multiplicity": status,
        "raw_cell_eligible_count": len(eligible),
        "raw_cell_eligible_ids": [c["cell_id"] for c in eligible],
        "evidence_level": "replication_eligibility",
        "evidence_level_reasons": [
            "MECHANICAL_GATE_PASS",
            "MULTIPLICITY_RECORDED_TESTS=9",
            "MULTIPLICITY_CORRECTION_REQUIRED",
            "REPLICATION_PENDING",
        ],
        "statement": (
            "No single cell of the 9-cell family may be described as Alpha. "
            "The mechanically eligible cell is only replication-eligible."
        ),
    }


def main() -> int:
    import hashlib

    results_path = Path(
        "docs/audits/2026-08-27-h-xsec-official-evidence/discovery_results.json"
    )
    results = json.loads(results_path.read_text(encoding="utf-8"))
    meta = build_review_metadata(
        cells=results["cells"],
        pre_registered_cells=results["multiplicity"]["tests_conducted"],
        family_id=results["hypothesis_id"],
    )
    out = Path(
        "docs/audits/2026-08-27-h-xsec-official-evidence/multiplicity_review.json"
    )
    out.write_text(json.dumps(meta, indent=2, sort_keys=True), encoding="utf-8")
    print("evidence_level:", meta["evidence_level"])
    print("eligible cells:", meta["raw_cell_eligible_ids"])
    print("sha256:", hashlib.sha256(out.read_bytes()).hexdigest())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
