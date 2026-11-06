"""Exploratory evidence of S2 trend following (staged-capital ladder, CHG-2026-11-028). ONE SHOT.

Reads the declared spec (``config/research/incubation/2026-11-05-s2-trend-following.json``; its sha256 goes
into every exploration-ledger record), the perpetual daily closes and the funding settlements of the
research universe store (``data/research/universe100/{perp_daily,derivatives}.db``) and the point-in-time
membership of each trial's contract. Writes ``data/research/incubation/<strategy>_evidence.json`` and one
exploration-ledger record per trial, and refuses to run again once the report exists: the spec is fixed
before the results are seen.

Price history is treated as fully used (``data_usage`` PRICE-EARLY-RESEARCH), so this is exploratory
evidence only; it sets the strategy's expected band for the ladder, it is never a confirmation.

Usage:
    python scripts/research/trend_following_evidence.py [--spec ...] [--data-dir data]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import statistics
import sys
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import research_members
from sigforge.layer7_evolution.research import trend_following as tf
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord,
    append_exploration,
    exploration_summary,
)

SPEC = Path("config/research/incubation/2026-11-05-s2-trend-following.json")
STORE = Path("research") / "universe100"
LEDGER = Path("research") / "discovery" / "exploration_ledger.jsonl"
OUT_DIR = Path("research") / "incubation"


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def _members(contract_path: Path) -> dict[str, list[str]]:
    contract = load_index_contract(contract_path)
    if contract_path.name.startswith("binance_perp_index100"):
        return research_members(contract)
    perp = dict(contract.perp_symbols)
    return {m: [perp.get(s, s) for s in month.members] for m, month in contract.months.items()}


def _baseline(periods: list[dict], members: dict[str, list[str]], closes: dict, excluded: set[str]) -> list[float]:
    """Equal-weight long of the same month's members with both closes (context, not a trial; no cost)."""
    out = []
    for p in periods:
        day = date.fromisoformat(p["day"])
        rets = []
        for sym in members.get(day.strftime("%Y-%m")) or []:
            c = closes.get(sym) or {}
            entry, exit_ = c.get((day - timedelta(days=1)).isoformat()), tf._exit_close(c, day)
            if sym not in excluded and entry and exit_:
                rets.append(exit_ / entry - 1)
        out.append(statistics.fmean(rets) if rets else 0.0)
    return out


def _per_year(periods: list[dict]) -> dict[str, dict]:
    years: dict[str, list[dict]] = {}
    for p in periods:
        years.setdefault(p["day"][:4], []).append(p)
    return {y: tf.summarize(ps) for y, ps in sorted(years.items())}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", default=str(SPEC))
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data, spec_path = Path(args.data_dir), Path(args.spec)
    raw = spec_path.read_bytes()
    spec = json.loads(raw)
    spec_sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    out = data / OUT_DIR / f"{spec['strategy_id'].lower()}_evidence.json"
    if out.exists():
        print(f"REFUSED: {out} exists; the evidence of this spec was already computed (one shot)", file=sys.stderr)
        return 2
    rule = spec["rule"]
    closes: dict[str, dict[str, float]] = {}
    with closing(_ro(data / STORE / "perp_daily.db")) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[day] = float(close)
    funding: dict[str, list[tuple[int, float]]] = {}
    with closing(_ro(data / STORE / "derivatives.db")) as conn:
        for sym, t, rate in conn.execute("SELECT symbol, funding_time, rate FROM funding_rates ORDER BY symbol, funding_time"):
            funding.setdefault(sym, []).append((int(t), float(rate)))

    ledger = data / LEDGER
    report = {"strategy_id": spec["strategy_id"], "spec": spec_path.as_posix(), "spec_sha256": spec_sha,
              "generated_at": datetime.now(timezone.utc).isoformat(), "evidence_status": spec["evidence_status"],
              "trials": {}}
    for trial in spec["trials"]:
        members = _members(Path(trial["contract"]))
        excluded = set(trial["excluded"])
        periods = tf.weekly_periods(members, closes, funding, start=date.fromisoformat(trial["start"]),
                                    end=date.fromisoformat(trial["end"]), cost_bps_per_side=rule["cost_bps_per_side"],
                                    excluded=excluded, target_annual_vol=rule.get("target_annual_vol"),
                                    risk_multiplier=float(rule.get("risk_multiplier", 1.0)),
                                    max_gross=float(rule.get("max_gross", 1.0)))
        zs = [p["net"] / (p["predicted_vol"] / 52 ** 0.5) for p in periods if p.get("predicted_vol")]
        held = [(p["day"], s) for p in periods for s in p["weights"]]
        lo_hi = {p["day"]: (tf._ms(date.fromisoformat(p["day"])), tf._ms(date.fromisoformat(p["day"])) + 7 * 86400000)
                 for p in periods}
        funded = sum(1 for d, s in held if tf._funding_sum(funding.get(s, ()), *lo_hi[d]) != 0)
        base = _baseline(periods, members, closes, excluded)
        nets = [p["net"] for p in periods]
        corr = statistics.correlation(nets, base) if len(nets) > 2 and statistics.pstdev(base) > 0 else None
        stats = tf.summarize(periods)
        report["trials"][trial["trial"]] = {
            **{k: trial[k] for k in ("universe", "contract", "start", "end", "excluded", "role")},
            "summary": stats, "per_year": _per_year(periods),
            "baseline_equal_weight_long": tf.summarize([{"net": r} for r in base]),
            "correlation_with_baseline": corr,
            "funding_coverage": funded / len(held) if held else None,
            "ex_ante_bias": statistics.pstdev(zs) if len(zs) > 2 else None,
            "weeks": [{k: p[k] for k in ("day", "symbols", "gross", "cost", "funding", "net", "turnover",
                                         "gross_exposure", "net_exposure", "predicted_vol")} for p in periods]}
        append_exploration(ExplorationRecord(
            exploration_id=f"{spec['strategy_id']}:{trial['trial']}:{spec_sha[:12]}", unit_id=spec["strategy_id"],
            utc_day=datetime.now(timezone.utc).date().isoformat(), description=trial["trial"], outcome="RECORDED",
            parameters={"spec": spec_path.as_posix(), "spec_sha256": spec_sha, "trial": trial["trial"],
                        "universe": trial["universe"], "start": trial["start"], "end": trial["end"]},
            exploratory_stat={k: stats.get(k) for k in ("weeks", "mean_weekly", "std_weekly", "sharpe_annualized",
                                                        "max_drawdown", "mean_turnover", "mean_funding")}), ledger)
    tradable = report["trials"][spec["trials"][0]["trial"]]["summary"]
    report["expectation"] = {"rule": spec["expectation_rule"], "expected_mean_weekly": 0.5 * tradable["mean_weekly"],
                             "std_weekly": tradable["std_weekly"],
                             "expected_sharpe_annualized": 0.5 * tradable["sharpe_annualized"]
                             if tradable.get("sharpe_annualized") is not None else None}
    report["ledger"] = exploration_summary(ledger)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, t in report["trials"].items():
        s = t["summary"]
        print(f"{name}: weeks={s['weeks']} sharpe={s['sharpe_annualized']:.2f} mean/wk={s['mean_weekly']:.4%} "
              f"maxDD={s['max_drawdown']:.1%} turnover={s['mean_turnover']:.2f} funding/wk={s['mean_funding']:.4%} "
              f"net_exposure={s['mean_net_exposure']:.2f} corr_baseline={t['correlation_with_baseline']} "
              f"ex_ante_bias={t['ex_ante_bias']}")
    print(f"wrote {out}; ledger {report['ledger']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
