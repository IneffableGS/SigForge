"""S5 machine-learning factor: the walk-forward exploratory evidence (CHG-2026-11-036). ONE SHOT.

Reads the declared spec (``config/research/incubation/2026-11-06-s5-ml-gbm-factor.json``; its sha256 is in the
report and in every exploration-ledger record), the research universe membership, the point-in-time weekly price
factors, the perpetual daily closes and the funding settlements; builds the ranked features
(``layer7_evolution/research/ml_factor.feature_rows``), fits each declared model walk-forward, trades the
10-a-side book on the out-of-sample Mondays (``funding_carry.book_period``), appends one exploration-ledger record
per trial, applies the pre-declared decision rule once and writes
``data/research/incubation/s5-ml-gbm-1w_evidence.json``. It refuses to run again once the report exists.

Usage:
    python scripts/research/ml_factor_evidence.py [--spec ...] [--data-dir data]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import statistics
import sys
from contextlib import closing
from datetime import date, datetime, timezone
from pathlib import Path

import numpy as np

from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members
from sigforge.layer2_factor.research_panels import derivative_factors
from sigforge.layer7_evolution.research import funding_carry as fc
from sigforge.layer7_evolution.research import ml_factor as ml
from sigforge.layer7_evolution.research.exploration_accounting import (
    ExplorationRecord,
    append_exploration,
    exploration_summary,
)
from sigforge.layer7_evolution.research.trend_following import _mondays

SPEC = Path("config/research/incubation/2026-11-06-s5-ml-gbm-factor.json")
STORE = Path("research") / "universe100"
OUT = Path("research") / "incubation" / "s5-ml-gbm-1w_evidence.json"
LEDGER = Path("research") / "discovery" / "exploration_ledger.jsonl"
OTHERS = {"S2-TSMOM-VT-1W": ("s2-tsmom-vt-1w_evidence.json", ("trials", "S2VT-INDEX20", "weeks")),
          "S3-FUNDCARRY-1W": ("s3-fundcarry-1w_holdout.json", ("weeks",))}


def _models() -> dict:
    """The declared trials, constructed exactly as the spec writes them."""
    import lightgbm
    from sklearn.linear_model import Ridge

    return {
        "S5-RIDGE": lambda: Ridge(alpha=1.0),
        "S5-GBM-D3": lambda: lightgbm.LGBMRegressor(
            n_estimators=300, learning_rate=0.03, max_depth=3, num_leaves=7, min_child_samples=200, subsample=0.8,
            subsample_freq=1, colsample_bytree=0.8, random_state=0, n_jobs=4, verbose=-1),
        "S5-GBM-D5": lambda: lightgbm.LGBMRegressor(
            n_estimators=500, learning_rate=0.03, max_depth=5, num_leaves=31, min_child_samples=100, subsample=0.8,
            subsample_freq=1, colsample_bytree=0.8, random_state=0, n_jobs=4, verbose=-1),
    }


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def _rank_ic(scores: dict[str, float], rets: dict[str, float | None]) -> float | None:
    common = [s for s in scores if rets.get(s) is not None]
    if len(common) < 10:
        return None
    a = ml.cross_sectional_ranks({s: scores[s] for s in common}, common)
    b = ml.cross_sectional_ranks({s: rets[s] for s in common}, common)
    return float(np.corrcoef([a[s] for s in common], [b[s] for s in common])[0, 1])


def _weeks_of(data: Path, name: str, path: tuple[str, ...]) -> dict[str, float]:
    f = data / "research" / "incubation" / name
    if not f.exists():
        return {}
    node = json.loads(f.read_text(encoding="utf-8"))
    for key in path:
        node = node[key]
    return {w["day"]: float(w["net"]) for w in node}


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
    wf, book, stats, feats = spec["walk_forward"], spec["book"], spec["statistics"], spec["features"]
    features = [*feats["panel"], *feats["funding"], *feats["from_closes"]]
    first, oos_start, oos_end = (date.fromisoformat(wf[k]) for k in ("first_training_week", "oos_start", "oos_end"))
    mondays = _mondays(first, oos_end)

    members = research_members(load_index_contract(data / RESEARCH_CONTRACT_RELPATH))
    closes: dict[str, dict[str, float]] = {}
    with closing(_ro(data / STORE / "perp_daily.db")) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[day] = float(close)
    values: dict[str, dict[date, dict[str, float]]] = {f: {} for f in features}
    with closing(_ro(data / STORE / "factor_panel_u100_1w.db")) as conn:
        for ts, sym, fid, v in conn.execute(
                f"SELECT ts, symbol, factor_id, value FROM factor_values WHERE factor_id IN ({','.join('?' * len(feats['panel']))})",
                feats["panel"]):
            if v is not None:
                values[fid].setdefault(date.fromisoformat(ts[:10]), {})[sym] = float(v)
    funding: dict[str, list[tuple[int, float]]] = {}
    with closing(_ro(data / STORE / "derivatives.db")) as conn:
        for sym, t, r in conn.execute("SELECT symbol, funding_time, rate FROM funding_rates ORDER BY symbol, funding_time"):
            funding.setdefault(sym, []).append((int(t), float(r)))
    for ts, by_sym in derivative_factors(members, funding, {}, days=mondays)["funding_7d"].items():
        values["funding_7d"][date.fromisoformat(ts[:10])] = by_sym

    rows = ml.feature_rows(members, values, closes, days=mondays, features=features)
    models = _models()
    ledger = data / LEDGER
    report: dict = {"strategy_id": spec["strategy_id"], "spec": spec_path.as_posix(), "spec_sha256": sha,
                    "evaluated_at": datetime.now(timezone.utc).isoformat(), "features": features,
                    "weeks_with_rows": len(rows), "mean_symbols": statistics.fmean(len(r["symbols"]) for r in rows.values()),
                    "trials": {}}
    others = {sid: _weeks_of(data, *where) for sid, where in OTHERS.items()}
    records: list[ExplorationRecord] = []
    for trial in spec["trials"]:
        name = trial["trial"]
        built: list = []

        def make(name=name, built=built):
            built.append(models[name]())
            return built[-1]

        scores, log = ml.walk_forward_scores(rows, make_model=make, first_training_week=first, oos_start=oos_start,
                                             oos_end=oos_end, retrain_every=int(wf["retrain_every_weeks"]))
        periods, prev, ics = [], {}, []
        for day in sorted(scores):
            w = ml.book_weights(scores[day], rows[day]["vol"])
            periods.append(fc.book_period(w, prev, closes, funding, day, cost_bps_per_side=float(book["cost_bps_per_side"])))
            prev = periods[-1]["weights"]
            ic = _rank_ic(scores[day], rows[day]["ret"])
            if ic is not None:
                ics.append(ic)
        summary = fc.summarize(periods, block=int(stats["block_weeks"]), n_boot=int(stats["n_boot"]), seed=int(stats["seed"]))
        per_year: dict[str, list[float]] = {}
        for p in periods:
            per_year.setdefault(p["day"][:4], []).append(p["net"])
        nets = {p["day"]: p["net"] for p in periods}
        corr = {}
        for sid, weeks in others.items():
            common = sorted(set(nets) & set(weeks))
            corr[sid] = ({"weeks": len(common), "correlation": statistics.correlation([nets[d] for d in common],
                                                                                    [weeks[d] for d in common])}
                         if len(common) > 10 else {"weeks": len(common), "correlation": None})
        last = built[-1]
        importance = (dict(zip(features, (float(v) for v in last.booster_.feature_importance("gain")), strict=True))
                      if hasattr(last, "booster_") else
                      dict(zip(features, (float(v) for v in getattr(last, "coef_", [])), strict=True)))
        report["trials"][name] = {
            "model": trial["model"], "summary": summary, "rank_ic_mean": statistics.fmean(ics) if ics else None,
            "rank_ic_weeks": len(ics), "per_year_net": {y: {"weeks": len(v), "mean": statistics.fmean(v)} for y, v in sorted(per_year.items())},
            "correlation": corr, "last_model": {"importance_gain" if hasattr(last, "booster_") else "coefficients": importance},
            "retrainings": log,
            "weeks": [{k: p[k] for k in ("day", "symbols", "gross", "funding", "cost", "net", "net_2x_cost", "turnover",
                                         "net_exposure")} for p in periods]}
        records.append(ExplorationRecord(
            exploration_id=f"{spec['strategy_id']}:{name}:{sha[:12]}", unit_id=spec["strategy_id"],
            utc_day=datetime.now(timezone.utc).date().isoformat(), description=f"{name}: {trial['role']}", outcome="RECORDED",
            parameters={"spec": spec_path.as_posix(), "spec_sha256": sha, "trial": name, "model": trial["model"],
                        "oos_start": wf["oos_start"], "oos_end": wf["oos_end"]},
            exploratory_stat={"stat_kind": "EXPLORATORY", **{k: summary.get(k) for k in (
                "weeks", "mean_weekly", "std_weekly", "sharpe_annualized", "mean_weekly_2x_cost", "p_positive_2x_cost")},
                "rank_ic_mean": report["trials"][name]["rank_ic_mean"]}))

    for record in records:  # after every trial ran: a failure part way leaves no partial accounting behind
        append_exploration(record, ledger)
    gbm ={k: v["summary"] for k, v in report["trials"].items() if k.startswith("S5-GBM")}
    chosen = max(gbm, key=lambda k: gbm[k].get("mean_weekly_2x_cost", float("-inf")))
    s, ridge = gbm[chosen], report["trials"]["S5-RIDGE"]["summary"]
    enter = (s.get("mean_weekly_2x_cost", -1) > 0 and s.get("p_positive_2x_cost", 1.0) <= 0.05
             and (s.get("sharpe_annualized") or float("-inf")) > (ridge.get("sharpe_annualized") or float("-inf")))
    report.update({"chosen_trial": chosen, "decision": "ENTER_TIER0" if enter else "NOT_ENTERED",
                   "decision_rule": spec["decision_rule"], "ledger": exploration_summary(ledger)})
    if enter:
        report["expectation"] = {"rule": spec["expectation_rule"], "weekly_return": 0.5 * s["mean_weekly"],
                                 "weekly_std": s["std_weekly"]}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for name, t in report["trials"].items():
        x = t["summary"]
        print(f"{name}: weeks={x['weeks']} mean/wk={x['mean_weekly']:.3%} 2x={x['mean_weekly_2x_cost']:.3%} "
              f"sharpe={x['sharpe_annualized']:.2f} p(2x)={x['p_positive_2x_cost']:.3f} ic={t['rank_ic_mean']:.4f} "
              f"turnover={x['mean_turnover']:.2f} corr={ {k: (round(v['correlation'], 2) if v['correlation'] is not None else None) for k, v in t['correlation'].items()} }")
    print(f"chosen {chosen} -> {report['decision']}; ledger {report['ledger']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
