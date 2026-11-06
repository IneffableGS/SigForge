"""S1 dynamic exits (optimal stopping on the estimated move to Sunday): the exploratory evidence (CHG-2026-11-043).
ONE SHOT.

Reads the declared spec (``config/research/incubation/2026-11-06-s1-dynamic-exits.json``; its sha256 is in the
report and in every exploration-ledger record) and the book spec it names, rebuilds the 190 S1 weeks with
``scripts/research/s1_position_exits.build_weeks`` (the same klines and funding), builds one row per position and
decision close (``layer7_evolution/research/dynamic_exits.position_rows``), fits each declared model walk-forward
per leg, turns the estimates into exits at the closes (``exit_days``), simulates the out-of-sample weeks against the
weekly rebalance and the short-leg bracket (``position_exits.simulate``), applies the declared decision rule once,
appends one exploration-ledger record per trial and writes ``data/research/incubation/s1-dynexit_exploratory.json``.
It refuses to run again once the report exists.

Usage:
    python scripts/research/s1_dynamic_exits.py [--spec ...] [--data-dir data]
"""
from __future__ import annotations

import argparse
import hashlib
import importlib.util
import json
import statistics
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.crypto_index import month_view
from sigforge.layer7_evolution.research import dynamic_exits as dx
from sigforge.layer7_evolution.research import position_exits as px
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord,
    append_exploration,
    exploration_summary,
)

SPEC = Path("config/research/incubation/2026-11-06-s1-dynamic-exits.json")
OUT = Path("research") / "incubation" / "s1-dynexit_exploratory.json"
LEDGER = Path("research") / "discovery" / "exploration_ledger.jsonl"
ROOT = Path(__file__).resolve().parents[2]


def _runner():
    spec = importlib.util.spec_from_file_location("s1_position_exits", ROOT / "scripts/research/s1_position_exits.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _models() -> dict:
    import lightgbm
    from sklearn.linear_model import Ridge
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    return {"S1DX-RIDGE": lambda: make_pipeline(StandardScaler(), Ridge(alpha=10.0)),
            "S1DX-GBM": lambda: lightgbm.LGBMRegressor(
                n_estimators=300, learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=200,
                subsample=0.8, subsample_freq=1, colsample_bytree=0.8, random_state=0, n_jobs=4, verbose=-1)}


def _stamp(d: date) -> str:
    return f"{d.isoformat()}T00:00:00+00:00"


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def _ranks(values: dict[str, float]) -> dict[str, float]:
    order = sorted(values, key=lambda s: values[s])
    return {s: (i + 1) / len(order) for i, s in enumerate(order)}


def _rank_corr(a: list[float], b: list[float]) -> float | None:
    if len(a) < 10:
        return None
    ra, rb = np.argsort(np.argsort(a)), np.argsort(np.argsort(b))
    return float(np.corrcoef(ra, rb)[0, 1])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", default=str(SPEC))
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data, spec_path = Path(args.data_dir), Path(args.spec)
    out = data / OUT
    if out.exists():
        print(f"REFUSED: {out} exists; the evidence was already produced (one shot)", file=sys.stderr)
        return 2
    raw = spec_path.read_bytes()
    spec = json.loads(raw)
    sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    book_spec = json.loads((ROOT / spec["book_spec"].split(":")[0]).read_bytes())
    costs, equity = book_spec["costs"], book_spec["book"]["equity_usdt"]
    apply_data_proxy(load_sigforge_settings("config"))
    built = _runner().build_weeks(data, book_spec)
    weeks, closes, contract, funding = built["weeks"], built["closes"], built["contract"], built["funding"]

    rows_by_week: dict[str, list[dict]] = {}
    skipped = {"no_sigma": 0, "no_pre_closes": 0}
    btc_missing = 0
    for w, p in zip(weeks, built["plan"], strict=True):
        monday = date.fromisoformat(w["day"])
        members = list(month_view(contract, datetime(monday.year, monday.month, monday.day, 12, tzinfo=timezone.utc)).members)
        sunday = _stamp(monday - timedelta(days=1))

        def since(member: str, k: int) -> float | None:
            c0, ck = closes.get(member, {}).get(sunday), closes.get(member, {}).get(_stamp(monday + timedelta(days=k)))
            return ck / c0 - 1 if c0 and ck else None

        market = [statistics.fmean([r for m in members if (r := since(m, k)) is not None] or [0.0]) for k in range(7)]
        btc = [since("BTCUSDT", k) for k in range(7)]
        if any(b is None for b in btc):
            btc_missing += 1
            btc = [b or 0.0 for b in btc]
        ranks = _ranks({s: v for s, v in w["sigma_w"].items() if v})
        for sym, n in w["targets"].items():
            sig = w["sigma_w"].get(sym)
            if not sig:
                skipped["no_sigma"] += 1
                continue
            member = p["member_of"][sym]
            pre = [closes.get(member, {}).get(_stamp(monday - timedelta(days=7 - k))) for k in range(7)]
            if any(c is None for c in pre):
                skipped["no_pre_closes"] += 1
                continue
            fund_days = [sum(r for t, r in funding.get(sym, ()) if _ms(monday + timedelta(days=k)) <= t
                             < _ms(monday + timedelta(days=k + 1))) for k in range(7)]
            rows_by_week.setdefault(w["day"], []).extend(dx.position_rows(
                week_day=w["day"], sym=sym, side=1 if n > 0 else -1, entry=w["entry"][sym], sigma_w=sig,
                days=w["days"][sym], vol_rank=ranks[sym], market=market, btc=btc, funding_by_day=fund_days,
                pre_closes=pre))
    all_rows = [r for rs in rows_by_week.values() for r in rs]

    wf, cost = spec["walk_forward"], float(spec["exit"]["cost"])
    models = _models()
    preds = {name: dx.walk_forward(rows_by_week, make_model=models[name], first_oos=wf["first_oos"],
                                   retrain_every=int(wf["retrain_every_weeks"]), embargo_weeks=int(wf["embargo_weeks"]))
             for name in ("S1DX-RIDGE", "S1DX-GBM")}
    exits = {name: dx.exit_days(all_rows, pr, cost=cost) for name, pr in preds.items()}
    oos = [w for w in weeks if w["day"] >= wf["first_oos"]]
    thirds = [oos[i * len(oos) // 3:(i + 1) * len(oos) // 3] for i in range(3)]
    bracket = dict(stop_sigma=2.0, take_sigma=2.0, legs="short")
    runs = {"BASE": (px.ExitRule("BASE"), None),
            "S1X-SHORT-BR2": (px.ExitRule("S1X-SHORT-BR2", **bracket), None),
            "S1DX-RIDGE": (px.ExitRule("S1DX-RIDGE"), exits["S1DX-RIDGE"]),
            "S1DX-GBM": (px.ExitRule("S1DX-GBM"), exits["S1DX-GBM"]),
            "S1DX-GBM+BR2": (px.ExitRule("S1DX-GBM+BR2", **bracket), exits["S1DX-GBM"])}
    report: dict = {"strategy_id": spec["strategy_id"], "spec": spec_path.as_posix(), "spec_sha256": sha,
                    "evaluated_at": datetime.now(timezone.utc).isoformat(), "weeks": len(weeks), "oos_weeks": len(oos),
                    "rows": len(all_rows), "skipped_positions": skipped, "weeks_without_btc": btc_missing,
                    "periods": [[t[0]["day"], t[-1]["day"]] for t in thirds], "variants": {}}
    for name, (rule, closing) in runs.items():
        recs = px.simulate(oos, rule, equity=equity, cost_bps=float(costs["cost_bps_per_side"]),
                           slip=float(costs["exit_slip"]), close_exits=closing)
        total: dict[str, int] = {}
        for r in recs:
            for k, v in r["exits"].items():
                total[k] = total.get(k, 0) + v
        by_day = {r["day"]: r for r in recs}
        report["variants"][name] = {
            "summary": px.summarize(recs, equity=equity), "exits": total,
            "period_sharpe": [px.summarize([by_day[w["day"]] for w in t], equity=equity).get("sharpe_annualized")
                              for t in thirds],
            "mean_turnover_usdt": sum(r["turnover"] for r in recs) / len(recs),
            "weeks": [{k: r[k] for k in ("day", "net", "turnover", "exits")} for r in recs]}

    diagnostics: dict = {}
    oos_rows = [r for r in all_rows if r["week"] >= wf["first_oos"]]
    for name, pr in preds.items():
        d = {}
        for side, leg in ((1, "long"), (-1, "short")):
            pairs = [(pr[(r["week"], r["sym"], r["day"])], r["y"]) for r in oos_rows
                     if r["side"] == side and (r["week"], r["sym"], r["day"]) in pr]
            est, lab = [a for a, _ in pairs], [b for _, b in pairs]
            order = np.argsort(est)
            deciles = [float(np.mean(np.array(lab)[chunk])) for chunk in np.array_split(order, 10)] if pairs else []
            d[leg] = {"rows": len(pairs), "rank_corr": _rank_corr(est, lab), "label_mean_by_estimate_decile": deciles}
        diagnostics[name] = d
    gains = {}
    for side, leg in ((1, "long"), (-1, "short")):
        legrows = [r for r in all_rows if r["side"] == side]
        model = models["S1DX-GBM"]().fit(np.array([[float(r[f]) for f in dx.FEATURES] for r in legrows]),
                                          np.array([r["y"] for r in legrows]))
        g = model.booster_.feature_importance("gain")
        gains[leg] = {f: float(v / g.sum()) for f, v in sorted(zip(dx.FEATURES, g, strict=True), key=lambda kv: -kv[1])}
    diagnostics["gbm_gain_share_all_rows"] = gains
    report["diagnostics"] = diagnostics

    ref = report["variants"]["S1X-SHORT-BR2"]
    rs = ref["summary"]
    passed = {}
    for t in spec["trials"]:
        v = report["variants"][t["trial"]]
        s = v["summary"]
        checks = {"sharpe_plus_0_10": (s["sharpe_annualized"] or -9) >= (rs["sharpe_annualized"] or -9) + 0.10,
                  "mean_at_least_90pct": s["mean_weekly_usdt"] >= 0.9 * rs["mean_weekly_usdt"],
                  "drawdown_not_larger": s["max_drawdown_usdt"] <= rs["max_drawdown_usdt"] + 1e-9,
                  "two_of_three_periods": sum(1 for a, b in zip(v["period_sharpe"], ref["period_sharpe"], strict=True)
                                              if a is not None and b is not None and a > b) >= 2}
        v["checks"] = checks
        if all(checks.values()):
            passed[t["trial"]] = s["sharpe_annualized"]
    chosen = max(passed, key=passed.get) if passed else None
    report.update({"adopted": chosen, "decision_rule": spec["decision_rule"],
                   "decision": (f"REPLACE the forward test with {chosen}" if chosen
                                else "KEEP S1X-SHORT-BR2 as the forward test; the models are reported, not used")})
    for t in spec["trials"]:
        s = report["variants"][t["trial"]]["summary"]
        append_exploration(ExplorationRecord(
            exploration_id=f"{spec['strategy_id']}:{t['trial']}:{sha[:12]}", unit_id="H-LOWVOL-1W",
            utc_day=datetime.now(timezone.utc).date().isoformat(), description=f"{t['trial']}: {t['model']}",
            outcome="RECORDED", parameters={"spec": spec_path.as_posix(), "spec_sha256": sha, **t},
            exploratory_stat={"stat_kind": "EXPLORATORY", "oos_weeks": len(oos), **{k: s.get(k) for k in (
                "mean_weekly_usdt", "sharpe_annualized", "max_drawdown_usdt", "worst_week_usdt")},
                "period_sharpe": report["variants"][t["trial"]]["period_sharpe"]}), data / LEDGER)
    report["ledger"] = exploration_summary(data / LEDGER)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, v in report["variants"].items():
        s = v["summary"]
        print(f"{name:14s} mean/wk={s['mean_weekly_usdt']:+.3f} sharpe={s['sharpe_annualized']:.2f} "
              f"mdd={s['max_drawdown_usdt']:.1f} worst={s['worst_week_usdt']:.1f} "
              f"periods={[round(x, 2) if x is not None else None for x in v['period_sharpe']]} exits={v['exits']} "
              f"turnover={v['mean_turnover_usdt']:.0f}")
    for name in ("S1DX-RIDGE", "S1DX-GBM"):
        print(name, {leg: (d["rows"], None if d["rank_corr"] is None else round(d["rank_corr"], 3))
                     for leg, d in diagnostics[name].items()})
    print("gains", {leg: list(g)[:4] for leg, g in gains.items()})
    print(f"rows={len(all_rows)} oos_weeks={len(oos)} skipped={skipped} btc_missing={btc_missing} -> {report['decision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
