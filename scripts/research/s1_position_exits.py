"""S1 exits inside the week: the exploratory evidence (CHG-2026-11-041). ONE SHOT.

Reads a declared spec (``config/research/incubation/2026-11-06-s1-position-exits.json``, or the post-hoc
short-leg follow-up ``2026-11-06-s1-short-leg-exits.json`` with ``--spec``; its sha256 is in the
report and in every exploration-ledger record), rebuilds the S1 book exactly as the live trader forms it
(``application/low_vol_book``: the crypto 20 members of each Monday's month, the 28-day volatility from the crypto
index daily bars, risk-balanced legs, gross 110 USDT), downloads the Data Vision daily klines of the perpetuals it
holds (``<data>/research/s1_exits/klines_1d``), runs the baseline and every declared variant through
``layer7_evolution/research/position_exits.simulate``, applies the declared decision rule once, appends one
exploration-ledger record per variant and writes ``data/research/incubation/s1-position-exits_exploratory.json``
(or the spec's ``output``). It refuses to run a spec again once its report exists.

Usage:
    python scripts/research/s1_position_exits.py [--spec ...] [--data-dir data] [--workers 8]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import sqlite3
import sys
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.application.low_vol_book import BookSpec, book_notionals, target_legs, vol_28d_at
from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, load_index_contract, month_view
from sigforge.layer1_data.sources.vision_download import http_get
from sigforge.layer7_evolution.research import position_exits as px
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord,
    append_exploration,
    exploration_summary,
)
from sigforge.layer7_evolution.research.trend_following import _mondays

SPEC = Path("config/research/incubation/2026-11-06-s1-position-exits.json")
OUT = Path("research") / "incubation" / "s1-position-exits_exploratory.json"
KLINES = Path("research") / "s1_exits" / "klines_1d"
BARS = Path("research") / "crypto_index" / "daily_bars.db"
FUNDING = Path("research") / "universe100" / "derivatives.db"
LEDGER = Path("research") / "discovery" / "exploration_ledger.jsonl"
VISION = "https://data.binance.vision/data/futures/um/monthly/klines/{s}/1d/{s}-1d-{m}.zip"


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def _stamp(d: date) -> str:
    return f"{d.isoformat()}T00:00:00+00:00"


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def _norm(symbol: str) -> str:
    return symbol.replace("/", "").split(":")[0].upper()


def _fetch(cache: Path, job: tuple[str, str]) -> tuple[tuple[str, str], dict[str, tuple] | None]:
    sym, month = job
    path = cache / f"{sym}-1d-{month}.zip"
    if not path.exists():
        for attempt in range(4):  # the route to Binance drops at times (CHG-2026-11-040): retry the download
            try:
                status, body = http_get(VISION.format(s=sym, m=month))
                break
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(5 * (attempt + 1))
        if status != 200 or not body:
            return job, None
        path.write_bytes(body)
    rows: dict[str, tuple] = {}
    with zipfile.ZipFile(path) as z:
        for name in z.namelist():
            for rec in csv.reader(io.TextIOWrapper(z.open(name), encoding="utf-8")):
                if rec and rec[0].isdigit():
                    t = int(rec[0])
                    day = datetime.fromtimestamp(t / 1000 if t < 10**14 else t / 1e6, tz=timezone.utc).date()
                    rows[day.isoformat()] = (float(rec[1]), float(rec[2]), float(rec[3]), float(rec[4]))
    return job, rows


def _months(d0: date, d1: date) -> list[str]:
    out, cur = [], date(d0.year, d0.month, 1)
    while cur <= d1:
        out.append(cur.strftime("%Y-%m"))
        cur = date(cur.year + (cur.month == 12), cur.month % 12 + 1, 1)
    return out


def build_weeks(data: Path, spec: dict, *, workers: int = 8) -> dict:
    """The S1 book of every Monday of the spec's window as the live trader forms it, with the Data Vision daily
    klines of the held perpetuals and their funding: the inputs of ``position_exits.simulate`` (also read by the
    dynamic-exit study, CHG-2026-11-043)."""
    book = spec["book"]
    first, last = (date.fromisoformat(spec["window"][k]) for k in ("first_monday", "last_monday"))
    contract = load_index_contract(data / CONTRACT_RELPATH)
    closes: dict[str, dict[str, float]] = {}
    with closing(_ro(data / BARS)) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[_stamp(date.fromisoformat(day))] = float(close)
    bspec = BookSpec(equity_usdt=book["equity_usdt"], gross_leverage=book["gross_usdt"] / book["equity_usdt"],
                     symbol_leverage=3, excluded=("BTCUSDT",))
    plan = []
    for monday in _mondays(first, last):
        view = month_view(contract, datetime(monday.year, monday.month, monday.day, 12, tzinfo=timezone.utc))
        members = list(view.members)
        perp = {_norm(m): contract.perp_symbols.get(m, m) for m in members}
        member_of = {perp[_norm(m)]: m for m in members}
        mins = {_norm(m): (20.0 if perp[_norm(m)] == "ETHUSDT" else 5.0) for m in members}
        notional = book_notionals(target_legs(members, closes, monday), bspec, min_notional=mins)
        targets = {perp.get(s, s): v for s, v in notional.items()}
        sigma = {}
        for p in targets:
            v = vol_28d_at(closes.get(member_of[p], {}), monday)
            sigma[p] = v * math.sqrt(7) if v else None
        plan.append({"monday": monday, "targets": targets, "sigma_w": sigma, "member_of": member_of})

    held_any = sorted({p for w in plan for p in w["targets"]})
    jobs = sorted({(p, m) for w in plan for p in w["targets"]
                   for m in _months(w["monday"] - timedelta(days=1), w["monday"] + timedelta(days=6))})
    cache = data / KLINES
    cache.mkdir(parents=True, exist_ok=True)
    klines: dict[str, dict[str, tuple]] = {}
    missing_files = []
    with ThreadPoolExecutor(workers) as pool:
        for (sym, month), rows in pool.map(lambda j: _fetch(cache, j), jobs):
            if rows is None:
                missing_files.append(f"{sym} {month}")
            else:
                klines.setdefault(sym, {}).update(rows)
    funding: dict[str, list[tuple[int, float]]] = {}
    with closing(_ro(data / FUNDING)) as conn:
        q = f"SELECT symbol, funding_time, rate FROM funding_rates WHERE symbol IN ({','.join('?' * len(held_any))})"
        for sym, t, r in conn.execute(q, held_any):
            funding.setdefault(sym, []).append((int(t), float(r)))

    fallback_days = 0
    unknown_funding = 0
    weeks = []
    prev_targets: dict[str, float] = {}
    member_all = {p: m for w in plan for p, m in w["member_of"].items()}
    for w in plan:
        monday = w["monday"]

        def ohlc(p: str, d: date) -> tuple[float, float, float, float]:
            nonlocal fallback_days
            row = klines.get(p, {}).get(d.isoformat())
            if row:
                return row
            fallback_days += 1
            c = closes.get(member_all.get(p, p), {}).get(_stamp(d))
            if c is None:
                raise SystemExit(f"no price for {p} on {d}")
            return (c, c, c, c)

        syms = set(w["targets"]) | set(prev_targets)
        entry = {p: ohlc(p, monday - timedelta(days=1))[3] for p in syms}
        days = {p: [ohlc(p, monday + timedelta(days=k)) for k in range(7)] for p in w["targets"]}
        lo, hi = _ms(monday), _ms(monday + timedelta(days=7))
        fund = {}
        for p in w["targets"]:
            rows = [r for t, r in funding.get(p, ()) if lo <= t < hi]
            if not rows:
                unknown_funding += 1
            fund[p] = sum(rows)
        sig = {p: (s if s else 0.0) for p, s in w["sigma_w"].items()}
        weeks.append({"day": monday.isoformat(), "targets": w["targets"], "entry": entry, "sigma_w": sig, "days": days,
                      "funding": fund})
        prev_targets = w["targets"]
    return {"weeks": weeks, "plan": plan, "closes": closes, "contract": contract, "klines": klines,
            "funding": funding, "member_all": member_all, "held_any": held_any, "jobs": jobs,
            "missing_files": missing_files, "fallback_days": fallback_days, "unknown_funding": unknown_funding}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", default=str(SPEC))
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(argv)
    data, spec_path = Path(args.data_dir), Path(args.spec)
    raw = spec_path.read_bytes()
    spec = json.loads(raw)
    out = data / (OUT.parent / spec["output"] if spec.get("output") else OUT)  # one report per declared spec
    if out.exists():
        print(f"REFUSED: {out} exists; the evidence was already produced (one shot)", file=sys.stderr)
        return 2
    sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    book, costs = spec["book"], spec["costs"]
    apply_data_proxy(load_sigforge_settings("config"))

    built = build_weeks(data, spec, workers=args.workers)
    weeks, held_any, jobs = built["weeks"], built["held_any"], built["jobs"]
    missing_files, fallback_days, unknown_funding = (built["missing_files"], built["fallback_days"],
                                                     built["unknown_funding"])

    equity = book["equity_usdt"]
    rules = {"BASE": px.ExitRule("BASE")}
    for v in spec["variants"]:
        rules[v["trial"]] = px.ExitRule(v["trial"], stop_sigma=v.get("stop_sigma"), take_sigma=v.get("take_sigma"),
                                        book_stop=v.get("book_stop"), book_take=v.get("book_take"),
                                        legs=v.get("legs", "both"))
    thirds = [weeks[i * len(weeks) // 3:(i + 1) * len(weeks) // 3] for i in range(3)]
    report: dict = {"strategy_id": spec["strategy_id"], "spec": spec_path.as_posix(), "spec_sha256": sha,
                    "evaluated_at": datetime.now(timezone.utc).isoformat(), "weeks": len(weeks),
                    "symbols": len(held_any), "kline_files": len(jobs), "kline_files_missing": missing_files,
                    "symbol_days_without_kline": fallback_days, "symbol_weeks_without_funding": unknown_funding,
                    "periods": [[t[0]["day"], t[-1]["day"]] for t in thirds], "variants": {}}
    for name, rule in rules.items():
        recs = px.simulate(weeks, rule, equity=equity, cost_bps=float(costs["cost_bps_per_side"]),
                           slip=float(costs["exit_slip"]))
        exits: dict[str, int] = {}
        for r in recs:
            for k, n in r["exits"].items():
                exits[k] = exits.get(k, 0) + n
        by_day = {r["day"]: r for r in recs}
        sub = [px.summarize([by_day[w["day"]] for w in t], equity=equity).get("sharpe_annualized") for t in thirds]
        report["variants"][name] = {"rule": rule.__dict__, "summary": px.summarize(recs, equity=equity),
                                    "period_sharpe": sub, "exits": exits,
                                    "mean_turnover_usdt": sum(r["turnover"] for r in recs) / len(recs),
                                    "weeks": [{k: r[k] for k in ("day", "gross", "funding", "cost", "net", "turnover",
                                                                 "exits")} for r in recs]}
    base = report["variants"]["BASE"]
    bs = base["summary"]
    passed = {}
    for v in spec["variants"]:
        r = report["variants"][v["trial"]]
        s = r["summary"]
        checks = {"sharpe_plus_0_10": (s["sharpe_annualized"] or -9) >= (bs["sharpe_annualized"] or -9) + 0.10,
                  "mean_at_least_90pct": s["mean_weekly_usdt"] >= 0.9 * bs["mean_weekly_usdt"],
                  "drawdown_not_larger": s["max_drawdown_usdt"] <= bs["max_drawdown_usdt"] + 1e-9,
                  "two_of_three_periods": sum(1 for a, b in zip(r["period_sharpe"], base["period_sharpe"], strict=True)
                                              if a is not None and b is not None and a > b) >= 2}
        r["checks"] = checks
        if all(checks.values()):
            passed[v["trial"]] = s["sharpe_annualized"]
    chosen = max(passed, key=passed.get) if passed else None
    report.update({"adopted": chosen, "decision_rule": spec["decision_rule"],
                   "decision": f"ADOPT {chosen}" if chosen else "NONE_ADOPTED: the weekly rebalance stays the only exit",
                   "giveback_vs_30_usdt": {k: report["variants"][k]["summary"]["peak_giveback_usdt"]
                                           for k in ["BASE", *([chosen] if chosen else [])]}})
    for v in spec["variants"]:
        s = report["variants"][v["trial"]]["summary"]
        append_exploration(ExplorationRecord(
            exploration_id=f"{spec['strategy_id']}:{v['trial']}:{sha[:12]}", unit_id="H-LOWVOL-1W",
            utc_day=datetime.now(timezone.utc).date().isoformat(), description=f"{v['trial']}: {v['role']}",
            outcome="RECORDED", parameters={"spec": spec_path.as_posix(), "spec_sha256": sha, **v},
            exploratory_stat={"stat_kind": "EXPLORATORY", **{k: s.get(k) for k in (
                "weeks", "mean_weekly_usdt", "std_weekly_usdt", "sharpe_annualized", "max_drawdown_usdt",
                "worst_week_usdt")}, "period_sharpe": report["variants"][v["trial"]]["period_sharpe"]}), data / LEDGER)
    report["ledger"] = exploration_summary(data / LEDGER)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, r in report["variants"].items():
        s = r["summary"]
        print(f"{name:9s} mean/wk={s['mean_weekly_usdt']:+.3f} sharpe={s['sharpe_annualized']:.2f} "
              f"mdd={s['max_drawdown_usdt']:.1f} worst={s['worst_week_usdt']:.1f} giveback={s['peak_giveback_usdt']:.1f} "
              f"periods={[round(x, 2) if x is not None else None for x in r['period_sharpe']]} exits={r['exits']} "
              f"turnover={r['mean_turnover_usdt']:.0f}")
    print(f"weeks={report['weeks']} fallback_days={fallback_days} unknown_funding={unknown_funding} "
          f"missing_files={len(missing_files)} -> {report['decision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
