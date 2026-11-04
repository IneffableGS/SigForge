"""Run the holdout stage of two-stage batch 1 once (CHG-2026-11-015).

Frozen with ``docs/research/2026-11-04-holdout-batch-1-preregistration.md``. Refuses - exit 2,
nothing evaluated, nothing written - unless:

1. every file of the preregistration lock is unchanged (``single_evaluation.lock_mismatches``);
2. ``index_history.json`` has the fingerprint recorded in the lock (the universe frozen before
   any return was computed), and the downloaded files are those recorded in the lock
   (``data_fingerprints``: sha256 over each database's verified file list);
3. no unit's signal-data window overlaps the data usage registry (``holdout_units.unused_check``);
4. every unit has at least ``MIN_COVERAGE`` of its decision days scorable, counted from data
   availability only (``holdout_units.holdout_coverage``).

Then it evaluates the family once (``two_stage_evaluation.evaluate_holdout_stage``) and writes
the result to ``--out`` (default ``<data>/research/two_stage/HOLDOUT-B1/holdout.json``). An
existing result is never recomputed or overwritten: the runner prints it and exits 0.

``--fingerprints`` prints the index and data fingerprints for the lock and evaluates nothing.

Usage:
    python scripts/research/holdout_stage_run.py [--data-dir data] [--fingerprints]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.single_evaluation import lock_mismatches
from sigforge.layer7_evolution.research.holdout_units import (
    FAMILY_BLOCK_SIZE,
    FAMILY_ID,
    HOLDOUT_UNITS,
    MIN_COVERAGE,
    PERIOD_HOURS,
    build_holdout_periods,
    decision_days,
    holdout_coverage,
    holdout_universe,
    unused_check,
)
from sigforge.layer7_evolution.research.two_stage_evaluation import evaluate_holdout_stage

ROOT = Path(__file__).resolve().parents[2]
LOCK = "docs/audits/2026-11-04-holdout-batch-1-preregistration-lock.json"
N_BOOT = 2000
SEED = 0
DATA_DBS = ("perp_daily.db", "funding.db", "vision.db")


def data_fingerprints(hold: Path) -> dict[str, str]:
    """sha256 over each database's ``files`` rows (kind, symbol, period / day, file sha256), sorted."""
    out: dict[str, str] = {}
    for name in DATA_DBS:
        digest = hashlib.sha256()
        path = hold / name
        if not path.is_file():
            digest.update(b"MISSING")
        else:
            with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as conn:
                cols = [r[1] for r in conn.execute("PRAGMA table_info(files)")]
                if not cols:
                    digest.update(b"NO_FILES_TABLE")
                else:
                    period = "period" if "period" in cols else "day"
                    for row in conn.execute(f"SELECT kind, symbol, {period}, sha256 FROM files ORDER BY 1, 2, 3"):
                        digest.update(("|".join(map(str, row)) + "\n").encode("utf-8"))
        out[name] = digest.hexdigest()
    return out


def _refuse(reason: str) -> int:
    print(f"REFUSED: {reason}", file=sys.stderr)
    return 2


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--lock", default=None)
    parser.add_argument("--out", default=None)
    parser.add_argument("--fingerprints", action="store_true")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    hold = data / "research" / "holdout"
    lock_path = Path(args.lock) if args.lock else ROOT / LOCK
    out = Path(args.out) if args.out else data / "research" / "two_stage" / FAMILY_ID / "holdout.json"

    if args.fingerprints:
        index = json.loads((hold / "index_history.json").read_text(encoding="utf-8"))
        print(json.dumps({"index_fingerprint": index.get("fingerprint"), "data_fingerprints": data_fingerprints(hold)},
                         indent=2))
        return 0
    if out.exists():
        saved = json.loads(out.read_text(encoding="utf-8"))
        print(json.dumps({"family_id": saved["family_id"], "evaluated_at": saved["evaluated_at"],
                          "verdicts": {u: r["verdict"] for u, r in saved["units"].items()}}, indent=2))
        return 0
    if not lock_path.is_file():
        return _refuse(f"lock missing: {lock_path}")
    bad = lock_mismatches(lock_path, root=ROOT)
    if bad:
        return _refuse(f"lock mismatch: {', '.join(bad)}")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    index = json.loads((hold / "index_history.json").read_text(encoding="utf-8"))
    if index.get("fingerprint") != lock.get("index_fingerprint"):
        return _refuse("index_history.json is not the index frozen in the lock")
    if data_fingerprints(hold) != lock.get("data_fingerprints"):
        return _refuse("the holdout databases differ from the files recorded in the lock")
    index_months = {m["month"]: tuple(m["members"]) for m in index["months"]}
    dbs = {"vision_db": hold / "vision.db", "funding_db": hold / "funding.db", "bars_db": hold / "perp_daily.db"}

    coverage = {}
    for unit in HOLDOUT_UNITS:
        symbols = {s for d in decision_days(unit) for s in holdout_universe(unit, index_months, d)}
        conflicts = unused_check(unit, symbols)
        if conflicts:
            return _refuse(f"{unit.unit_id}: window used before: {', '.join(c['id'] for c in conflicts)}")
        coverage[unit.unit_id] = holdout_coverage(unit, index_months=index_months, **dbs)
        share = coverage[unit.unit_id]["scorable_days"] / max(1, coverage[unit.unit_id]["decision_days"])
        if share < MIN_COVERAGE:
            return _refuse(f"{unit.unit_id}: {share:.1%} of decision days scorable, below {MIN_COVERAGE:.0%}")

    family, degenerate = {}, {}
    for unit in HOLDOUT_UNITS:
        family[unit.unit_id], degenerate[unit.unit_id] = build_holdout_periods(unit, index_months=index_months, **dbs)
    results = evaluate_holdout_stage(family, period_hours=PERIOD_HOURS, block_size=FAMILY_BLOCK_SIZE, seed=SEED,
                                     n_boot=N_BOOT)
    units = {u.unit_id: {**results[u.unit_id], "coverage": coverage[u.unit_id],
                         "degenerate_days": degenerate[u.unit_id], "unit": asdict(u)} for u in HOLDOUT_UNITS}
    body = {"family_id": FAMILY_ID, "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "lock": lock_path.name, "lock_sha256": hashlib.sha256(lock_path.read_bytes()).hexdigest(),
            "index_fingerprint": index["fingerprint"], "block_size": FAMILY_BLOCK_SIZE, "n_boot": N_BOOT,
            "seed": SEED, "units": units}
    text = json.dumps(body, indent=2, sort_keys=True, default=str)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({**body, "result_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()},
                              indent=2, sort_keys=True, default=str), encoding="utf-8")
    print(json.dumps({u: {k: r.get(k) for k in ("verdict", "n_periods", "net_mean_bps", "net_ci_low_bps",
                                                  "sharpe_annualized", "z", "criteria")}
                      for u, r in units.items()}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
