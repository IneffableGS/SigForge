"""Evaluate the units amended on 2026-11-04 (read-only; writes only --out).

Same interface as the frozen evaluate scripts (``main(["--data-dir", ..., "--out", ...])``),
so ``run_single_evaluations.py`` runs it the same way. Before a unit's first look, and at an
interim look that does not stop, the result carries counts only.

Usage:
    python scripts/research/amended_units_evaluate.py [--unit H-FUND-4H ...] [--data-dir data] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer7_evolution.research.amended_units import AMENDED_UNITS, evaluate_unit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--unit", nargs="+", default=list(AMENDED_UNITS), choices=list(AMENDED_UNITS))
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    now = datetime.now(timezone.utc)
    results = [evaluate_unit(uid, data_dir=Path(args.data_dir), now=now) for uid in args.unit]
    text = json.dumps(results, indent=2, ensure_ascii=False)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
