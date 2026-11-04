"""Run the holdout stage of two-stage batch 2 (HO-TAKER-4H) once (CHG-2026-11-015).

Frozen with ``docs/research/2026-11-04-holdout-batch-2-preregistration.md``. Refuses - exit 2,
nothing evaluated, nothing written - unless every file of the lock is unchanged, the bar
database holds exactly the files recorded in the lock, the registry shows the signal-data
windows unused, and at least ``MIN_COVERAGE`` of the decision periods are scorable (data
availability only). Then evaluates once (``evaluate_holdout_stage``) and writes the result to
``--out`` (default ``<data>/research/two_stage/HOLDOUT-B2/holdout.json``); an existing result is
printed, never recomputed. ``--fingerprints`` prints the data fingerprint for the lock.

Usage:
    python scripts/research/holdout_b2_stage_run.py [--data-dir data] [--fingerprints]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

from sigforge.application.single_evaluation import lock_mismatches
from sigforge.layer7_evolution.research.holdout_taker_4h import (
    BLOCK_SIZE,
    FAMILY_ID,
    MIN_COVERAGE,
    PERIOD_HOURS,
    SEGMENTS,
    UNIT_ID,
    V2_SYMBOLS,
    build_periods,
    coverage,
    unused_check,
)
from sigforge.layer7_evolution.research.two_stage_evaluation import evaluate_holdout_stage

ROOT = Path(__file__).resolve().parents[2]
LOCK = "docs/audits/2026-11-04-holdout-batch-2-preregistration-lock.json"
N_BOOT = 2000
SEED = 0


def data_fingerprint(db: Path) -> str:
    digest = hashlib.sha256()
    if not db.is_file():
        return hashlib.sha256(b"MISSING").hexdigest()
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for row in conn.execute("SELECT kind, symbol, period, sha256 FROM files ORDER BY 1, 2, 3"):
            digest.update(("|".join(map(str, row)) + "\n").encode("utf-8"))
    return digest.hexdigest()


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
    db = data / "research" / "holdout_b2" / "bars_4h.db"
    lock_path = Path(args.lock) if args.lock else ROOT / LOCK
    out = Path(args.out) if args.out else data / "research" / "two_stage" / FAMILY_ID / "holdout.json"

    if args.fingerprints:
        print(json.dumps({"data_fingerprint": data_fingerprint(db)}, indent=2))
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
    if data_fingerprint(db) != lock.get("data_fingerprint"):
        return _refuse("bars_4h.db differs from the files recorded in the lock")
    conflicts = unused_check(V2_SYMBOLS, segments=SEGMENTS)
    if conflicts:
        return _refuse(f"{UNIT_ID}: window used before: {', '.join(c['id'] for c in conflicts)}")
    cov = coverage(db, segments=SEGMENTS, symbols=V2_SYMBOLS)
    share = cov["scorable_periods"] / max(1, cov["decision_periods"])
    if share < MIN_COVERAGE:
        return _refuse(f"{UNIT_ID}: {share:.1%} of decision periods scorable, below {MIN_COVERAGE:.0%}")

    periods = build_periods(db, segments=SEGMENTS, symbols=V2_SYMBOLS)
    result = evaluate_holdout_stage({UNIT_ID: periods}, period_hours=PERIOD_HOURS, block_size=BLOCK_SIZE, seed=SEED,
                                    n_boot=N_BOOT)[UNIT_ID]
    body = {"family_id": FAMILY_ID, "evaluated_at": datetime.now(timezone.utc).isoformat(),
            "lock": lock_path.name, "lock_sha256": hashlib.sha256(lock_path.read_bytes()).hexdigest(),
            "data_fingerprint": lock["data_fingerprint"], "block_size": BLOCK_SIZE, "n_boot": N_BOOT, "seed": SEED,
            "units": {UNIT_ID: {**result, "coverage": cov,
                                "segments": [[a.isoformat(), b.isoformat()] for a, b in SEGMENTS]}}}
    text = json.dumps(body, indent=2, sort_keys=True, default=str)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({**body, "result_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()},
                              indent=2, sort_keys=True, default=str), encoding="utf-8")
    print(json.dumps({k: result.get(k) for k in ("verdict", "n_periods", "net_mean_bps", "net_ci_low_bps",
                                                  "net_ci_high_bps", "p_value", "stressed_net_mean_bps",
                                                  "sharpe_annualized", "z", "criteria")}, indent=2, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
