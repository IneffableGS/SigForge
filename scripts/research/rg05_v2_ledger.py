"""RG-05 v2 Attempt Ledger - one canonical ResearchAttempt per preregistered cell.

Uses the canonical governance mechanism (`application.attempt_enumeration` +
`application.attempt_ledger`) rather than an ad-hoc format. The 18 preregistered
cells are enumerated as the single declared family ``B`` (Sequential Direction),
3 assets, 3 horizons; the sequential threshold (3 / 5) is part of the
parameterization, so the enforcement of "the cell was preregistered" stays
intact while ``asset``/``family``/``label_horizon`` remain the enumeration axes.

Two identity substitutions are required because the RG-05 lineage has no formal
admission record (the H-BBO-CD unit does). They are declared here explicitly and
must never be read as an admission that does not exist:

* ``spec_sha256``      = preregistration v2 fingerprint (the canonical frozen
                         spec identity for this round)
* ``admission_sha256`` = preregistration v2 fingerprint (stand-in, documented);
                         no ``admission.json`` exists for RG-05

Status mapping is a mechanical function of the frozen qualification contract:
``EXECUTED`` when ``n >= 50`` (a usable qualification sample exists) and
``BLOCKED`` when ``n < 50`` (the contract's ``n >= 50`` criterion can never be
met). Statuses are lifecycle-only and are excluded from attempt identity.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.application.attempt_enumeration import (  # noqa: E402
    DeclaredSearchSpace,
    build_attempt,
    enumerate_attempts,
)
from sigforge.application.attempt_ledger import AttemptLedger  # noqa: E402

RG05 = ROOT / "docs" / "research" / "rg-05"
PREREG_PATH = RG05 / "preregistration_v2.json"
LOCK_PATH = RG05 / "research_unit_lock.json"
RESULTS_PATH = ROOT / "data" / "rg05_v2_research" / "research_results.json"
LEDGER_PATH = ROOT / "data" / "rg05_v2_research" / "attempt_ledger.json"


def main() -> int:
    prereg = json.loads(PREREG_PATH.read_text(encoding="utf-8"))
    lock = json.loads(LOCK_PATH.read_text(encoding="utf-8"))
    results = json.loads(RESULTS_PATH.read_text(encoding="utf-8"))
    fingerprint = prereg["preregistration_fingerprint"]

    if results["preregistration_fingerprint"] != fingerprint:
        print("BLOCKED: results artifact is not bound to this preregistration")
        return 2
    if lock["preregistration_fingerprint"] != fingerprint:
        print("BLOCKED: LOCK is not bound to this preregistration")
        return 2

    cells = tuple(
        {
            "family": "B",
            "asset": cell["asset"],
            "label_horizon": cell["label_horizon_hours"],
            "feature_set": {"sequential_direction_run_length": "rg05-prereg-v2"},
            "parameterization": {
                "sequential_threshold": str(cell["sequential_threshold"]),
            },
            "transformation": "identity",
            "conditioning_or_regime": "none",
        }
        for cell in prereg["cells"]
    )
    space = DeclaredSearchSpace(
        research_unit_ref=lock["research_unit_id"],
        evaluation_contract_ref="rg05-v2-sequential-direction-eval-v1",
        spec_sha256=fingerprint,
        admission_sha256=fingerprint,
        dataset_fingerprint=lock["dataset_fingerprint"],
        families=("B",),
        assets=("SOL", "BTC", "ETH"),
        label_horizons=(6, 12, 24),
        cells=cells,
    )
    enumeration = enumerate_attempts(space)
    print(f"enumeration status      : {enumeration.status} / {enumeration.search_space_status}")
    print(f"attempt_count           : {enumeration.attempt_count}")
    print(f"enumeration fingerprint : {enumeration.enumeration_fingerprint}")
    if enumeration.missing_decisions:
        print(f"missing decisions       : {enumeration.missing_decisions}")
    if enumeration.attempt_count != 18 or enumeration.status != "COMPLETE":
        print("BLOCKED: enumeration is not the complete 18-cell grid")
        return 2

    by_identity = {
        (c["asset"], int(c["sequential_threshold"]), c["label_horizon_hours"]): c
        for c in prereg["cells"]
    }
    result_by_cell = {r["cell_id"]: r for r in results["results"]}

    ledger = AttemptLedger([LEDGER_PATH], enumeration=enumeration)
    written = 0
    for attempt in enumeration.attempts:
        threshold = int(attempt.parameterization["sequential_threshold"])
        cell = by_identity[(attempt.asset, threshold, attempt.label_horizon)]
        row = result_by_cell[cell["cell_id"]]
        status = "EXECUTED" if row["n"] >= 50 else "BLOCKED"
        entry = attempt.model_copy(
            update={
                "status": status,
                "produced_at_utc": results["generated_at_utc"],
                "producer_identity": "rg05-v2-research-execution",
            }
        )
        ledger.write(entry, LEDGER_PATH)
        written += 1
        print(
            f"  {cell['cell_id']} {attempt.asset:4s} N={threshold} "
            f"H={attempt.label_horizon:2d} n={row['n']:4d} -> {status} "
            f"attempt_id={attempt.attempt_id[:16]}..."
        )

    loaded = AttemptLedger([LEDGER_PATH], enumeration=enumeration)
    print(f"\nledger entries written  : {written}")
    print(f"ledger entries readable : {loaded.count()}")
    print(f"ledger path             : {LEDGER_PATH}")
    if loaded.count() != 18:
        print("BLOCKED: ledger did not persist all 18 attempts")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
