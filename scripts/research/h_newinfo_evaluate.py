"""Evaluate the OI-11 step 4 hypothesis family on its panels (read-only; writes only --out).

Usage:
    python scripts/research/h_newinfo_evaluate.py [--unit H-TAKER-4H ...] [--data-dir data] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_factor.v2_panels import PANEL_DIR
from sigforge.layer7_evolution.research.h_newinfo import UNITS, build_periods, evaluate, post_freeze

EXCHANGE = "binance"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--unit", nargs="+", default=list(UNITS), choices=list(UNITS))
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    results = []
    for unit_id in args.unit:
        unit = UNITS[unit_id]
        path = Path(args.data_dir) / PANEL_DIR / unit.panel_db
        if not path.is_file():
            results.append({"unit_id": unit_id, "verdict": "EVIDENCE MISSING", "reason": f"no panel {path.name}"})
            continue
        store = FactorPanelStore(path)
        stamps = post_freeze(store.list_timestamps(exchange=EXCHANGE, limit=1_000_000, ascending=True))
        results.append(evaluate(unit, build_periods(unit, store, exchange=EXCHANGE, timestamps=stamps)))
    text = json.dumps(results, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
