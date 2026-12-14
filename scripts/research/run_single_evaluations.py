"""Run the preregistered single evaluations once a day and keep the first verdict (07 DP-1 / DP-3).

For each evaluate script: check its lock, run the script itself
(``main(["--data-dir", ..., "--out", tmp])``, nothing re-implemented), and pass its
result(s) to ``application.single_evaluation.record_outcomes``: the first verdict that
is not EVIDENCE MISSING / CONTINUE is written once to
data/research/single_evaluations/<unit>.json and never overwritten. Progress goes to
runs.ndjson; status.json lists every unit with its projected completion date (and is
read by the data-source health matrix).

Since the 2026-11-04 unit amendment (docs/research/2026-11-04-unit-amendment-sequential-evaluation.md)
the only script is the amended evaluator. The original preregistration locks are still
verified every run: the amendment rests on those files being unchanged, so a mismatch
marks every amended unit INVALID. The two withdrawn units are listed as WITHDRAWN.

``LATER_WITHDRAWALS`` are units withdrawn afterwards without touching the locked files: the
frozen evaluators still run them, but their results are dropped here, never recorded, and they
are listed as WITHDRAWN. H-TAKER-4H: its replica on unused 2020-2025 history failed
(HO-TAKER-4H, docs/research/2026-11-04-holdout-batch-2-result.md). H-OICONF-4H, H-FUND-4H,
H-HLPOS-24H, and H-LOWVOL-1W were formally withdrawn on 2026-12-03 before look 1
(UNIT-WITHDRAWAL-2026-12-03, docs/research/2026-12-03-forward-units-withdrawal.md). Other units
keep their frozen boundaries; withdrawing a unit never re-allocates significance.

``DISCOVERED_SCRIPT`` evaluates the units the owner preregistered from the weekly discovery
(HG-UNIVERSE-DISCOVERY-1105; ``layer7_evolution.research.discovered_unit``): each has its own lock under
``data/research/preregistrations/``; a unit whose spec or locked code changed is listed INVALID and never recorded.

Usage:
    python scripts/research/run_single_evaluations.py [--data-dir data]
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.lock_provenance import verify_historic_lock_compatibility
from sigforge.application.single_evaluation import (
    STATE_WAITING,
    lock_mismatches,
    projected_completion,
    record_outcomes,
    withdrawn_rows,
)
from sigforge.layer7_evolution.research.amended_units import AMENDMENT_ID, WITHDRAWN_UNITS
from sigforge.layer7_evolution.research.discovered_unit import UNIT_PREFIX as DISCOVERED_UNIT_PREFIX

ROOT = Path(__file__).resolve().parents[2]
UNITS = (  # (evaluate script, lock)
    ("scripts/research/amended_units_evaluate.py", "docs/audits/2026-11-04-unit-amendment-lock.json"),
    ("scripts/research/low_vol_forward_evaluate.py", "docs/audits/2026-11-04-h-lowvol-1w-preregistration-lock.json"),
)
DISCOVERED_SCRIPT = "scripts/research/discovered_units_evaluate.py"  # per-unit locks in data/research/preregistrations
LATER_WITHDRAWALS = {
    "H-TAKER-4H": "UNIT-WITHDRAWAL-2026-11-04",
    "H-OICONF-4H": "UNIT-WITHDRAWAL-2026-12-03",
    "H-FUND-4H": "UNIT-WITHDRAWAL-2026-12-03",
    "H-HLPOS-24H": "UNIT-WITHDRAWAL-2026-12-03",
    "H-LOWVOL-1W": "UNIT-WITHDRAWAL-2026-12-03",
}
ORIGINAL_LOCKS = (  # preregistrations the amendment builds on; their files must stay unchanged
    "docs/audits/2026-10-26-h-xrev-4h-preregistration-lock.json",
    "docs/audits/2026-10-26-h-newinfo-family-preregistration-lock.json",
    "docs/audits/2026-10-25-h-hlpos-24h-preregistration-lock.json",
)


def run_frozen(script: str, data_dir: Path) -> list[dict]:
    spec = importlib.util.spec_from_file_location(Path(script).stem, ROOT / script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "result.json"
        module.main(["--data-dir", str(data_dir), "--out", str(out)])
        result = json.loads(out.read_text(encoding="utf-8"))
    return result if isinstance(result, list) else [result]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    out_dir = data / "research" / "single_evaluations"
    out_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    history_path = out_dir / "runs.ndjson"
    history = [json.loads(line) for line in history_path.read_text(encoding="utf-8").splitlines()
               if line.strip()] if history_path.exists() else []

    rows, errors = [], []
    original_bad = [f"{Path(lock).name}: {rel}" for lock in ORIGINAL_LOCKS
                    for rel in lock_mismatches(ROOT / lock, root=ROOT)]
    for script, lock in UNITS:
        provenance = verify_historic_lock_compatibility(
            ROOT / lock,
            root=ROOT,
            withdrawn_units=LATER_WITHDRAWALS.keys(),
        )
        bad = original_bad + list(provenance["blocking_mismatches"])
        try:
            results = [r for r in run_frozen(script, data) if r.get("unit_id") not in LATER_WITHDRAWALS]
        except Exception as exc:  # noqa: BLE001 - one unit failing must not stop the others
            errors.append(f"{script}: {type(exc).__name__}: {exc}")
            continue
        reason = f"lock mismatch: {', '.join(bad)}" if bad else None
        if reason:
            errors.append(f"{script}: {reason}")
        rows.extend(record_outcomes(results, out_dir, now=now, invalid_reason=reason))
    try:
        # the discovered evaluator speaks only for discovered units
        discovered = [r for r in run_frozen(DISCOVERED_SCRIPT, data)
                      if str(r.get("unit_id", "")).startswith(DISCOVERED_UNIT_PREFIX)]
    except Exception as exc:  # noqa: BLE001 - the other units' rows are still written
        errors.append(f"{DISCOVERED_SCRIPT}: {type(exc).__name__}: {exc}")
        discovered = []
    for result in discovered:
        problems = result.pop("lock_problems", None) or []
        reason = f"lock mismatch: {', '.join(problems)}" if problems else None
        if reason:
            errors.append(f"{result['unit_id']}: {reason}")
        rows.extend(record_outcomes([result], out_dir, now=now, invalid_reason=reason))
    rows.extend(withdrawn_rows(WITHDRAWN_UNITS, amendment=AMENDMENT_ID))
    for uid, record in LATER_WITHDRAWALS.items():
        rows.extend(withdrawn_rows((uid,), amendment=record))

    with history_path.open("a", encoding="utf-8") as fh:
        for row in rows:
            if row["state"] == STATE_WAITING:
                entry = {"at": now.isoformat(), "unit_id": row["unit_id"], "progress": row["progress"]}
                history.append(entry)
                fh.write(json.dumps(entry) + "\n")
    for row in rows:
        if row["state"] == STATE_WAITING and row.get("required"):
            row["projected_completion"] = projected_completion(history, row["unit_id"], required=row["required"],
                                                               now=now)
        print(json.dumps(row, ensure_ascii=False))
    (out_dir / "status.json").write_text(json.dumps(
        {"finished_utc": now.isoformat(), "errors": errors, "units": rows}, indent=2), encoding="utf-8")
    for line in errors:
        print(f"ERROR {line}", file=sys.stderr)
    return 2 if errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
