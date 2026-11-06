"""Forward evaluation of the units preregistered from the weekly discovery (HG-UNIVERSE-DISCOVERY-1105, CHG-2026-11-023).

Run once a day by ``run_single_evaluations.py``: every ``data/research/preregistrations/H-U100-*-lock.json``
is checked (spec and code hashes, ``discovered_unit.lock_problems``) and its unit evaluated on the research
universe daily panel; a unit whose lock fails is reported with its ``lock_problems`` and not evaluated.
CONTINUE / EVIDENCE MISSING carry no statistics. No unit preregistered yet: an empty list.

Usage:
    python scripts/research/discovered_units_evaluate.py --data-dir data --out result.json
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from sigforge.layer7_evolution.research.discovered_unit import evaluate_all


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", required=True)
    args = parser.parse_args(argv)
    Path(args.out).write_text(json.dumps(evaluate_all(Path(args.data_dir)), indent=2, default=str), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
