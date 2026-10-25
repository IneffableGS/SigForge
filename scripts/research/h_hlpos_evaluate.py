"""Evaluate H-HLPOS-24H on the stored data (read-only; writes only --out).

Reads data/hyperliquid/positioning.db and the universe v2 1h bars
(data/panels_v2/ohlcv_v2.db). The verdict is EVIDENCE MISSING until the
pre-registered number of pooled decisions exists
(docs/research/2026-10-25-h-hlpos-24h-preregistration.md).

Usage:
    python scripts/research/h_hlpos_evaluate.py [--data-dir data] [--out PATH]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

from sigforge.layer1_data.hyperliquid_positioning import DB_PATH
from sigforge.layer2_factor.v2_panels import OHLCV_DB, PANEL_DIR
from sigforge.layer7_evolution.research.h_hlpos import COHORT, COINS, build_trades, evaluate

# Frozen with the preregistration: decisions before this instant are not used.
FREEZE_AT = datetime.fromisoformat("2026-10-25T16:00:00+00:00")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    data = Path(args.data_dir)

    positioning: dict[str, list[dict]] = {}
    with sqlite3.connect(f"file:{(data / DB_PATH).as_posix()}?mode=ro", uri=True) as conn:
        conn.row_factory = sqlite3.Row
        for coin in COINS:
            positioning[coin] = [dict(r) for r in conn.execute(
                "SELECT * FROM cohort_positioning WHERE cohort = ? AND coin = ? ORDER BY snapshot_at",
                (COHORT, coin))]
    bars: dict[str, list[dict]] = {}
    with sqlite3.connect(f"file:{(data / PANEL_DIR / OHLCV_DB).as_posix()}?mode=ro", uri=True) as conn:
        for symbol in COINS.values():
            bars[symbol] = [{"ts": ts, "close": close} for ts, close in conn.execute(
                "SELECT ts, close FROM ohlcv_history WHERE symbol = ? AND timeframe = '1h' ORDER BY ts",
                (symbol,))]

    result = evaluate(build_trades(positioning, bars, freeze_at=FREEZE_AT))
    text = json.dumps(result, indent=2)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
