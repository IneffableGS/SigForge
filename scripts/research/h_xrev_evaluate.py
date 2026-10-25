"""Evaluate H-XREV-4H on the universe v2 4h panel (read-only; writes only --out).

The verdict is EVIDENCE MISSING until the pre-registered number of post-freeze
periods exists (docs/research/2026-10-26-h-xrev-4h-preregistration.md).

Usage:
    python scripts/research/h_xrev_evaluate.py [--data-dir data] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from sigforge.layer2_factor.store import FactorPanelStore
from sigforge.layer2_factor.v2_panels import panel_db_path
from sigforge.layer7_evolution.research.h_xrev import build_periods, evaluate, periods_after

# Frozen with the preregistration: periods before this instant are not used.
FREEZE_AT = datetime.fromisoformat("2026-10-25T20:00:00+00:00")
EXCHANGE = "binance"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)

    store = FactorPanelStore(panel_db_path(Path(args.data_dir), "4h"))
    timestamps = periods_after(store.list_timestamps(exchange=EXCHANGE, limit=1_000_000, ascending=True), FREEZE_AT)
    result = evaluate(build_periods(store, exchange=EXCHANGE, timestamps=timestamps))
    text = json.dumps(result, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
