"""Stage 1 of S3 funding carry: the historical holdout (CHG-2026-11-034). ONE SHOT.

Reads the declared spec (``config/research/incubation/2026-11-06-s3-funding-carry-holdout.json``; its sha256 is
in the result), the research universe membership, the perpetual daily closes and the funding settlements, runs
``layer7_evolution/research/funding_carry.weekly_periods`` on the holdout window without the symbols any earlier
research used, applies the pre-declared decision rule once and writes
``data/research/incubation/s3-fundcarry-1w_holdout.json``. It refuses to run again once the result exists.

Usage:
    python scripts/research/funding_carry_holdout.py [--spec ...] [--data-dir data]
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

from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members
from sigforge.layer7_evolution.research import funding_carry as fc

SPEC = Path("config/research/incubation/2026-11-06-s3-funding-carry-holdout.json")
STORE = Path("research") / "universe100"
OUT_DIR = Path("research") / "incubation"  # <strategy id, lower case>_holdout.json


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", default=str(SPEC))
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--derivatives-db", default=None,
                        help="funding and daily metrics (default <data>/research/universe100/derivatives.db)")
    args = parser.parse_args(argv)
    data, spec_path = Path(args.data_dir), Path(args.spec)
    out = data / OUT_DIR / f"{json.loads(spec_path.read_bytes())['strategy_id'].lower()}_holdout.json"
    if out.exists():
        print(f"REFUSED: {out} exists; the holdout was already evaluated (one shot)", file=sys.stderr)
        return 2
    raw = spec_path.read_bytes()
    spec = json.loads(raw)
    sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    hold, rule, stats = spec["holdout"], spec["rule"], spec["statistics"]
    members = research_members(load_index_contract(data / RESEARCH_CONTRACT_RELPATH))
    closes: dict[str, dict[str, float]] = {}
    with closing(_ro(data / STORE / "perp_daily.db")) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[day] = float(close)
    factor = rule.get("factor_id", "funding_7d")
    funding: dict[str, list[tuple[int, float]]] = {}
    metrics: dict[str, dict[str, tuple]] = {}
    with closing(_ro(Path(args.derivatives_db) if args.derivatives_db else data / STORE / "derivatives.db")) as conn:
        for sym, t, r in conn.execute("SELECT symbol, funding_time, rate FROM funding_rates ORDER BY symbol, funding_time"):
            funding.setdefault(sym, []).append((int(t), float(r)))
        if factor != "funding_7d":
            for sym, day, oi, top, ls, taker in conn.execute(
                    "SELECT symbol, day, oi_value_close, toptrader_ls_mean, long_short_mean, taker_ratio_mean FROM metrics_1d"):
                metrics.setdefault(sym, {})[day] = (oi, top, ls, taker)
    periods = fc.weekly_periods(members, closes, funding, start=date.fromisoformat(hold["start"]),
                                end=date.fromisoformat(hold["end"]), cost_bps_per_side=rule["cost_bps_per_side"],
                                excluded=set(hold["excluded_symbols"]), factor=factor, metrics=metrics or None)
    summary = fc.summarize(periods, block=stats["block_weeks"], n_boot=stats["n_boot"], seed=stats["seed"])
    enter = (summary.get("mean_weekly_2x_cost", -1) > 0 and summary.get("p_positive_2x_cost", 1.0) <= 0.10)
    held = sorted({s for p in periods for s in p["weights"]})
    leaked = sorted(set(held) & set(hold["excluded_symbols"]))
    result = {"strategy_id": spec["strategy_id"], "spec": spec_path.as_posix(), "spec_sha256": sha,
              "evaluated_at": datetime.now(timezone.utc).isoformat(), "summary": summary,
              "decision": "ENTER_TIER0" if enter and not leaked else "NOT_ENTERED",
              "decision_rule": spec["decision_rule"], "symbols_held": len(held), "excluded_symbols_held": leaked,
              "weeks": [{k: p[k] for k in ("day", "symbols", "gross", "funding", "cost", "net", "net_2x_cost",
                                           "turnover", "net_exposure")} for p in periods]}
    if enter and not leaked:
        result["expectation"] = {"weekly_return": 0.5 * summary["mean_weekly"], "weekly_std": summary["std_weekly"],
                                 "rule": spec["expectation_rule"]}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2), encoding="utf-8")
    s = summary
    print(f"{spec['strategy_id']} holdout: weeks={s['weeks']} mean/wk={s['mean_weekly']:.4%} 2x-cost={s['mean_weekly_2x_cost']:.4%} "
          f"sharpe={s['sharpe_annualized']:.2f} p(2x)={s['p_positive_2x_cost']:.3f} funding/wk={s['mean_funding']:.4%} "
          f"price/wk={s['mean_gross']:.4%} symbols/wk={s['mean_symbols']:.1f} -> {result['decision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
