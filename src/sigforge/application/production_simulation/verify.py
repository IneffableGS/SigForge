"""Independent verifier for production-E2E simulation evidence.

Reads published evidence only — it never re-runs the simulation and never
writes into the run directory. Any missing / modified / reordered / mismatched
artifact fails closed and names the stage, fingerprint and invariant involved.

CLI:
    python -m sigforge.application.production_simulation.verify --run <dir> [--out <path>]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sigforge.application.production_simulation.evidence import (
    REQUIRED_STAGES,
    STAGE_STATUSES,
    VERDICTS,
    chain_fingerprint,
    evidence_fingerprint,
    fingerprint,
    stage_file,
)


def _read_jsonl(path: Path) -> tuple[list[dict], list[str]]:
    rows: list[dict] = []
    problems: list[str] = []
    if not path.is_file():
        return rows, [f"stages.jsonl: missing at {path}"]
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            problems.append(f"stages.jsonl:{number}: unparseable record")
    return rows, problems


def verify_run(run_dir: Path | str) -> dict:
    """Verify published simulation evidence; returns {verdict, problems, checks}."""
    run_dir = Path(run_dir)
    problems: list[str] = []
    checks: dict = {"run_dir": str(run_dir), "stages": []}

    run_path = run_dir / "run.json"
    if not run_path.is_file():
        return {
            "verdict": "FAIL",
            "problems": [f"run.json: missing at {run_path}"],
            "checks": checks,
        }
    try:
        run_doc = json.loads(run_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {
            "verdict": "FAIL",
            "problems": [f"run.json: unparseable at {run_path}"],
            "checks": checks,
        }
    for key in (
        "simulation_run_id",
        "scope",
        "input_fingerprint",
        "chain_fingerprint",
        "evidence_fingerprint",
        "git_head_sha",
    ):
        if not run_doc.get(key):
            problems.append(f"run.json: required field missing/empty: {key}")
    if run_doc.get("scope") != "simulation":
        problems.append(
            f"run.json: scope must be 'simulation', got {run_doc.get('scope')!r}"
        )

    rows, row_problems = _read_jsonl(run_dir / "stages.jsonl")
    problems.extend(row_problems)
    checks["stages"] = [row.get("stage") for row in rows]

    expected_order = list(REQUIRED_STAGES[: len(rows)])
    if checks["stages"] != expected_order:
        problems.append(
            "stage order invalid: expected "
            f"{expected_order} got {checks['stages']}"
        )

    for row in rows:
        stage = row.get("stage")
        if stage not in REQUIRED_STAGES:
            problems.append(f"{stage}: unknown stage identity")
            continue
        if row.get("status") not in STAGE_STATUSES:
            problems.append(f"{stage}: invalid status {row.get('status')!r}")
        snapshot = run_dir / stage_file(stage)
        if not snapshot.is_file():
            problems.append(f"{stage}: stage snapshot missing ({snapshot.name})")
            continue
        doc = json.loads(snapshot.read_text(encoding="utf-8"))
        payload = doc.get("payload")
        recomputed = fingerprint(payload)
        if recomputed != row.get("output_fingerprint"):
            problems.append(
                f"{stage}: output fingerprint mismatch "
                f"(recorded {row.get('output_fingerprint')}, recomputed {recomputed})"
            )
        if doc.get("git_head_sha") != run_doc.get("git_head_sha"):
            problems.append(
                f"{stage}: git_head_sha inconsistent with run.json "
                f"({doc.get('git_head_sha')} != {run_doc.get('git_head_sha')})"
            )

    for index in range(1, len(rows)):
        if rows[index].get("input_fingerprint") != rows[index - 1].get(
            "output_fingerprint"
        ):
            problems.append(
                f"{rows[index].get('stage')}: input_fingerprint does not chain to "
                f"previous output_fingerprint"
            )

    terminal = [
        row for row in rows if row.get("status") in ("FAIL", "DENY")
    ]
    if terminal:
        first = rows.index(terminal[0])
        for row in rows[first + 1 :]:
            if row.get("status") != "SKIPPED":
                problems.append(
                    f"{row.get('stage')}: must be SKIPPED after "
                    f"{terminal[0].get('stage')} {terminal[0].get('status')}"
                )

    verdict_path = run_dir / "verdict.json"
    verdict = None
    if not verdict_path.is_file():
        problems.append(f"verdict.json: missing at {verdict_path}")
    else:
        verdict = json.loads(verdict_path.read_text(encoding="utf-8")).get("verdict")
        if verdict not in VERDICTS:
            problems.append(f"verdict: invalid simulation verdict {verdict!r}")
        expected = "SIMULATION_FAIL" if terminal else "SIMULATION_PASS"
        if verdict in VERDICTS and verdict != expected:
            problems.append(
                f"verdict: inconsistent with stage outcomes "
                f"(recorded {verdict}, expected {expected})"
            )

    if run_doc.get("chain_fingerprint"):
        recomputed_chain = chain_fingerprint(rows)
        if recomputed_chain != run_doc["chain_fingerprint"]:
            problems.append(
                "chain_fingerprint mismatch (recorded "
                f"{run_doc['chain_fingerprint']}, recomputed {recomputed_chain})"
            )
    if run_doc.get("evidence_fingerprint"):
        recomputed_evidence = evidence_fingerprint(run_dir)
        if recomputed_evidence != run_doc["evidence_fingerprint"]:
            problems.append(
                "evidence_fingerprint mismatch (recorded "
                f"{run_doc['evidence_fingerprint']}, recomputed {recomputed_evidence})"
            )

    checks["verdict"] = verdict
    checks["recorded_chain_fingerprint"] = run_doc.get("chain_fingerprint")
    return {
        "run_dir": str(run_dir),
        "verdict": "PASS" if not problems else "FAIL",
        "problems": problems,
        "checks": checks,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="production-simulation-verify")
    parser.add_argument("--run", required=True, help="simulation run evidence dir")
    parser.add_argument(
        "--out",
        default=None,
        help="optional report path; refuses to overwrite an existing file",
    )
    args = parser.parse_args(argv)
    report = verify_run(Path(args.run))
    if args.out:
        out = Path(args.out)
        if out.exists():
            print(
                json.dumps(
                    {
                        "verdict": "REFUSED",
                        "error": f"{out} already exists; refusing to overwrite",
                    },
                    sort_keys=True,
                )
            )
            return 3
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(report, indent=2, sort_keys=True), encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if report["verdict"] == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
