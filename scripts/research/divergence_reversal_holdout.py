"""The one-time test of the divergence reversal idea (owner 2026-11-13, CHG-2026-11-076). ONE SHOT.

Reads the declared spec (``config/research/studies/2026-11-13-divergence-reversal.json``; its sha256 and the
sha256 of every file it locks are in the result), the one-minute bars of the contracts it names
(``<data>/research/studies/minute_klines.db``, written by ``download_minute_klines.py``), finds the setups,
simulates the fills, applies the declared decision rule to the primary contracts once and writes
``<data>/research/studies/<study id, lower case>_result.json`` with the trades next to it. It refuses to run
again once the result exists.

``--count-only`` prints how many setups and entries each contract has and writes nothing: no price after an
entry is read, so it says nothing about the result. It exists to see that the bars load and the rules find
something before the one run that counts.

Exploration it is not: the parameters were fixed before any minute bar was read, and the run is entered in the
confirmatory test register. It places no order.

Usage:
    python scripts/research/divergence_reversal_holdout.py [--spec ...] [--data-dir data] [--count-only]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sigforge.layer7_evolution.research import divergence_reversal as dr  # noqa: E402
from sigforge.layer7_evolution.research.intraday_structure import DAY_MS, Bars  # noqa: E402

SPEC = Path("config/research/studies/2026-11-13-divergence-reversal.json")


def _ms(day: str) -> int:
    d = date.fromisoformat(day)
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def load_bars(store: Path, symbol: str, start_ms: int) -> Bars:
    """The one-minute bars of ``symbol`` from ``start_ms`` on, in time order."""
    with closing(sqlite3.connect(f"file:{store.as_posix()}?mode=ro", uri=True)) as conn:
        rows = conn.execute("SELECT ts, open, high, low, close, volume FROM klines_1m WHERE symbol = ? AND ts >= ? "
                            "ORDER BY ts", (symbol, start_ms)).fetchall()
    if not rows:
        raise SystemExit(f"no one-minute bars of {symbol} in {store}: run download_minute_klines.py first")
    data = np.array(rows, dtype=float)
    return Bars(data[:, 0].astype(np.int64), data[:, 1], data[:, 2], data[:, 3], data[:, 4], data[:, 5], 1)


def _coverage(bars: Bars) -> dict:
    span = int((bars.ts[-1] - bars.ts[0]) // 60_000) + 1
    return {"bars": len(bars), "first_utc": datetime.fromtimestamp(bars.ts[0] / 1000, tz=timezone.utc).isoformat(),
            "last_utc": datetime.fromtimestamp(bars.ts[-1] / 1000, tz=timezone.utc).isoformat(),
            "minutes_missing": span - len(bars)}


def run_group(store: Path, spec: dict, group: str, *, count_only: bool) -> tuple[list[dr.Trade], dict]:
    block = spec["data"][group]
    first, last = _ms(block["first_entry"]), _ms(block["last_entry"]) + DAY_MS - 1
    start = _ms(spec["data"]["warmup_start"]) if group == "primary" else 0
    trades: list[dr.Trade] = []
    per_symbol = {}
    for symbol in block["symbols"]:
        bars = load_bars(store, symbol, start)
        setups = dr.find_setups(bars, float(spec["data"]["tick_size"][symbol]), spec)
        if count_only:
            entries = sum(1 for s in setups if first <= s.t0 <= last and dr._entry(
                s, bars if s.side == dr.SHORT else dr.mirror(bars), 1.0 if s.side == dr.SHORT else -1.0) is not None)
            per_symbol[symbol] = {**_coverage(bars), "setups": len(setups), "entries_before_limits": entries}
            continue
        found, counts = dr.simulate(symbol, bars, setups, spec, first_entry=first, last_entry=last)
        trades += found
        per_symbol[symbol] = {**_coverage(bars), **counts, **dr.describe(found)}
    return trades, per_symbol


def _by(trades: list[dr.Trade], key) -> dict:
    groups: dict = {}
    for t in trades:
        groups.setdefault(key(t), []).append(t)
    return {str(k): dr.describe(v) for k, v in sorted(groups.items())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", default=str(SPEC))
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--count-only", action="store_true", help="count setups and entries, write nothing")
    args = parser.parse_args(argv)
    spec_path = Path(args.spec)
    raw = spec_path.read_bytes()
    spec = json.loads(raw)
    studies = Path(args.data_dir) / "research" / "studies"
    store = studies / "minute_klines.db"
    out = studies / f"{spec['study_id'].lower()}_result.json"
    if out.exists() and not args.count_only:
        print(f"REFUSED: {out} exists. The test is one shot; its result stands.")
        return 2

    if args.count_only:
        report = {group: run_group(store, spec, group, count_only=True)[1] for group in ("primary", "descriptive")}
        print(json.dumps(report, indent=1))
        return 0

    started = datetime.now(timezone.utc)
    primary, primary_symbols = run_group(store, spec, "primary", count_only=False)
    descriptive, descriptive_symbols = run_group(store, spec, "descriptive", count_only=False)
    decision = dr.decide(primary, spec["decision_rule"])
    result = {
        "study_id": spec["study_id"], "spec": spec_path.as_posix(), "spec_sha256": hashlib.sha256(raw).hexdigest(),
        "locked_files": {rel: hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() for rel in spec["locked_files"]},
        "run_at": started.isoformat(), "finished_at": datetime.now(timezone.utc).isoformat(),
        "one_shot": True, "verdict": decision["verdict"],
        "primary": {"decision": decision, "symbols": primary_symbols,
                    "by_side": _by(primary, lambda t: t.side),
                    "by_year": _by(primary, lambda t: datetime.fromtimestamp(t.entry_ts / 1000, tz=timezone.utc).year),
                    "with_rsi_divergence": dr.describe([t for t in primary if t.rsi_divergence]),
                    "with_rsi_and_volume_divergence": dr.describe(
                        [t for t in primary if t.rsi_divergence and t.volume_divergence])},
        "descriptive": {"note": spec["data"]["descriptive"]["note"], "symbols": descriptive_symbols,
                        "all": dr.describe(descriptive)},
        "note": "a pass makes a candidate for an incubation design; nothing here is an execution path",
    }
    studies.mkdir(parents=True, exist_ok=True)
    trades_path = studies / f"{spec['study_id'].lower()}_trades.jsonl"
    with trades_path.open("w", encoding="utf-8") as fh:
        for group, trades in (("primary", primary), ("descriptive", descriptive)):
            for t in trades:
                fh.write(json.dumps({"group": group, **dr.trade_row(t)}) + "\n")
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(json.dumps({"verdict": result["verdict"], **{k: decision[k] for k in (
        "trades", "mean_r", "mean_r_stress", "bootstrap_lower_bound_r", "win_rate", "checks")}}, indent=1))
    print(f"wrote {out} and {trades_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
