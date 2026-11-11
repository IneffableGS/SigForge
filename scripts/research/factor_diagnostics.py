"""Write the diagnostics of a screened batch (the same results taken apart; NOT a new trial, NOT evidence).

``factor_screen_run.py`` writes them right after a batch; this entry point fills them in for a batch that
ran before the diagnostics existed. Rules: ``sigforge.layer7_evolution.research.factor_diagnostics`` (the
decomposition stays inside each record's own window and must reconcile with the recorded net return).

Usage:
    python scripts/research/factor_diagnostics.py --report data/research/factor_screen_<batch>.json [--data-dir data]

Exit code 1 if an entry does not reconcile with its record.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sigforge.layer7_evolution.research.factor_diagnostics import STATUS_NOT_RECONCILED, write_batch


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--report", required=True)
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    report = json.loads(Path(args.report).read_text(encoding="utf-8"))
    costs = {r.get("cost_bps_round_trip") for r in report.get("results") or [] if r.get("library_entry")}
    if len(costs) != 1 or None in costs:
        print(f"the report does not carry one round-trip cost for its library entries: {sorted(map(str, costs))}")
        return 2
    statuses = write_batch(report, Path(args.data_dir), cost_bps=float(costs.pop()))
    for entry, status in sorted(statuses.items()):
        print(f"{entry:24s} {status}")
    if not statuses:
        print("no research_panel library entry in the report; nothing written")
    return 1 if STATUS_NOT_RECONCILED in statuses.values() else 0


if __name__ == "__main__":
    sys.exit(main())
