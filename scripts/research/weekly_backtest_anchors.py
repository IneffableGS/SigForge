"""Weekly backtest engine: reproduce the incubation evidence it is anchored to (HG-RESEARCH-AUTHORING-1111).

Runs the engine (``layer7_evolution/research/weekly_backtest``) with the spec equivalent to each anchor and
compares the weekly net series with the evidence file under ``<data>/research/incubation``:

- S2-U100 and S2-INDEX20 (trend following)  -> rule ``trend_sign``, lookbacks 28 and 84 days;
- S3-FUNDCARRY-1W (funding carry holdout)   -> rule ``quantile_long_short``, quantile 0.3, short high funding;
- S5-RIDGE and S5-GBM-D3 (machine-learning factor) -> the model experiment protocol
  (``model_experiment_job``) with the S5 features and settings, book rule ``count_long_short``, 10 a side.

This replays evidence that was already produced and counted: the same spec on the same stores. It tests no new
idea, writes nothing and appends nothing to the exploration ledger. The stores are rebuilt from time to time, so
the comparison uses a tolerance and prints the largest difference; exit code 1 when an anchor is off.

Usage:
    python scripts/research/weekly_backtest_anchors.py [--data-dir data] [--tolerance 1e-9] [--skip-models]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

from sigforge.layer2_factor.research_panels import derivative_factors
from sigforge.layer7_evolution.research import model_experiment_job as mxj
from sigforge.layer7_evolution.research import trend_following as tf
from sigforge.layer7_evolution.research import weekly_backtest as wb
from sigforge.layer7_evolution.research import weekly_research_data as wrd

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = Path("research") / "incubation"
S2_SPEC = ROOT / "config/research/incubation/2026-11-05-s2-trend-following.json"
S3_SPEC = ROOT / "config/research/incubation/2026-11-06-s3-funding-carry-holdout.json"
S5_SPEC = ROOT / "config/research/incubation/2026-11-06-s5-ml-gbm-factor.json"
S5_MODELS = {"S5-RIDGE": {"family": "ridge", "alpha": 1.0},
             "S5-GBM-D3": {"family": "gbm", "n_estimators": 300, "learning_rate": 0.03, "max_depth": 3,
                           "min_child_samples": 200}}


def compare(name: str, periods: list[dict], weeks: list[dict], summary: dict, tolerance: float) -> bool:
    mine = {p["day"]: p["net"] for p in periods}
    theirs = {w["day"]: float(w["net"]) for w in weeks}
    if set(mine) != set(theirs):
        print(f"{name}: OFF - {len(mine)} weeks against {len(theirs)} in the evidence")
        return False
    worst = max((abs(mine[d] - theirs[d]) for d in mine), default=0.0)
    got = wb.summarize(periods)
    ok = worst <= tolerance
    print(f"{name}: {'OK' if ok else 'OFF'} - weeks {got['weeks']}, mean/wk {got['mean_weekly']:.6%} "
          f"(evidence {summary['mean_weekly']:.6%}), Sharpe {got['sharpe_annualized']:.4f} "
          f"(evidence {summary['sharpe_annualized']:.4f}), largest weekly difference {worst:.3e}")
    return ok


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--tolerance", type=float, default=1e-9)
    parser.add_argument("--skip-models", action="store_true", help="leave out the S5 anchors (they refit the models)")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    closes, funding = wrd.load_closes(data), wrd.load_funding(data)
    ok = True

    s2 = json.loads(S2_SPEC.read_text(encoding="utf-8"))
    evidence = json.loads((data / EVIDENCE / "s2-tsmom-1w_evidence.json").read_text(encoding="utf-8"))
    for trial in s2["trials"]:
        members = wrd.load_members(data, trial["universe"])
        periods = wb.run({"kind": "trend_sign", "lookbacks_days": s2["rule"]["lookbacks_days"]},
                         members_by_month=members, closes_by_symbol=closes, funding=funding,
                         start=date.fromisoformat(trial["start"]), end=date.fromisoformat(trial["end"]),
                         excluded=trial["excluded"], cost_bps_per_side=s2["rule"]["cost_bps_per_side"])
        found = evidence["trials"][trial["trial"]]
        ok &= compare(trial["trial"], periods, found["weeks"], found["summary"], args.tolerance)

    s3 = json.loads(S3_SPEC.read_text(encoding="utf-8"))
    hold = s3["holdout"]
    members = wrd.load_members(data, "u100")
    skip = set(hold["excluded_symbols"])
    start, end = date.fromisoformat(hold["start"]), date.fromisoformat(hold["end"])
    signal = {}
    for day in tf._mondays(start, end):  # the signal exactly as funding_carry.target_weights computes it
        eligible = [s for s in members.get(day.strftime("%Y-%m")) or [] if s not in skip and s in closes and s in funding]
        panel = derivative_factors({day.strftime("%Y-%m"): eligible}, funding, {}, days=[day])["funding_7d"]
        signal[day] = dict(next(iter(panel.values()), {}))
    periods = wb.run({"kind": "quantile_long_short", "direction": "short", "quantile": 0.3},
                     members_by_month=members, closes_by_symbol=closes, funding=funding, start=start, end=end,
                     signal=signal, excluded=skip, cost_bps_per_side=s3["rule"]["cost_bps_per_side"])
    found = json.loads((data / EVIDENCE / "s3-fundcarry-1w_holdout.json").read_text(encoding="utf-8"))
    ok &= compare("S3-FUNDCARRY-1W", periods, found["weeks"], found["summary"], args.tolerance)

    if not args.skip_models:
        s5 = json.loads(S5_SPEC.read_text(encoding="utf-8"))
        feats, wf = s5["features"], s5["walk_forward"]
        evidence = json.loads((data / EVIDENCE / "s5-ml-gbm-1w_evidence.json").read_text(encoding="utf-8"))
        oos_end = date.fromisoformat(wf["oos_end"])
        for trial, model in S5_MODELS.items():
            spec = mxj.check_spec({"features": {"panel": feats["panel"], "funding": feats["funding"],
                                                "from_closes": list(feats["from_closes"])},
                                   "model": model, "seed": 0, "oos_end": wf["oos_end"], "per_leg": 10},
                                  panel_factors=wrd.panel_factor_ids(data), today=oos_end + timedelta(days=14))
            assert mxj.feature_names(spec) == evidence["features"], (mxj.feature_names(spec), evidence["features"])
            result, _, _ = mxj.run_spec(data, trial, trial, spec, "anchor")
            found = evidence["trials"][trial]
            ok &= compare(trial, result["weeks"], found["weeks"], found["summary"], args.tolerance)
            print(f"  RankIC mean {result['summary']['rank_ic_mean']:.6f} (evidence {found['rank_ic_mean']:.6f})")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
