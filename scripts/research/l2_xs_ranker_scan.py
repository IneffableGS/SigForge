"""Exploratory walk-forward scan of a cross-sectional multi-factor ranker (OI-11 step 3b).

NOT governed evidence: the panels' history was already used by the 2026-10-25
skill scan, so a good result here only justifies a prospective preregistration.

For each panel (universe v2 4h: 1 year; 1d: 4 years) and each timestamp:
  features = cross-sectional rank (centered, in [-0.5, 0.5]) of every panel factor,
  target   = next-bar return minus the cross-sectional mean (relative direction).
A ridge regression on the expanding past (first fit after WARMUP_DAYS, refit
every REFIT_DAYS, only rows whose forward bar closed before the fit time) scores
the next timestamps; the portfolio is long the top 30% / short the bottom 30%,
equal weight, as in H-XREV-4H. Baseline: the single-factor reversal (long the
lowest trailing one-bar return). Cost: 2 x PRODUCTION_CONSERVATIVE_TCA_BPS per
period (full turnover), plus a turnover-scaled cost for reference.

Usage:
    python scripts/research/l2_xs_ranker_scan.py [--data-dir data] [--out data/research/l2_xs_ranker_scan_20261026.json]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer7_evolution.research.regime_mean_reversion import PanelTrade
from sigforge.layer7_evolution.research.mean_reversion_cost_sensitivity import time_block_bootstrap_mean_ci

PANELS = {"4h": ("factor_panel_v2_4h.db", "ret_4h", 6), "1d": ("factor_panel_v2_1d.db", "ret_1d", 1)}
BAR = {"4h": timedelta(hours=4), "1d": timedelta(days=1)}
QUANTILE = 0.3
WARMUP_DAYS = 120
REFIT_DAYS = 30
RIDGE_ALPHA = 1.0
COST_BPS = 2 * PRODUCTION_CONSERVATIVE_TCA_BPS


def load_panel(path: Path, horizon: str) -> tuple[pd.DataFrame, pd.Series]:
    with sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True) as conn:
        fv = pd.read_sql_query("SELECT ts, symbol, factor_id, value FROM factor_values", conn)
        fw = pd.read_sql_query("SELECT ts, symbol, return_pct FROM forward_returns WHERE horizon = ?", conn,
                               params=(horizon,))
    x = fv.pivot_table(index=["ts", "symbol"], columns="factor_id", values="value").dropna()
    y = fw.set_index(["ts", "symbol"])["return_pct"]
    idx = x.index.intersection(y.index)
    return x.loc[idx].sort_index(), y.loc[idx].sort_index()


def centered_rank(frame: pd.DataFrame | pd.Series):
    return frame.groupby(level="ts").rank(pct=True) - 0.5


def long_short(score: pd.Series, fwd: pd.Series) -> tuple[float, frozenset, frozenset] | None:
    n = len(score)
    k = max(1, int(np.floor(n * QUANTILE)))
    if n < 2 * k:
        return None
    order = score.sort_values()
    short, long_ = order.index[:k], order.index[-k:]
    return float(fwd.loc[long_].mean() - fwd.loc[short].mean()), frozenset(long_), frozenset(short)


def run_strategy(scores: dict[str, pd.Series], fwd: pd.Series) -> list[dict]:
    out, prev = [], None
    for ts in sorted(scores):
        res = long_short(scores[ts], fwd.xs(ts, level="ts"))
        if res is None:
            continue
        gross, lg, sh = res
        turnover = 1.0 if prev is None else (len(lg - prev[0]) / len(lg) + len(sh - prev[1]) / len(sh)) / 2
        prev = (lg, sh)
        out.append({"ts": ts, "gross_bps": gross * 1e4, "turnover": turnover})
    return out


def summarize(rows: list[dict], block: int) -> dict:
    if not rows:
        return {"n_periods": 0}
    gross = np.array([r["gross_bps"] for r in rows])
    turn = np.array([r["turnover"] for r in rows])
    trades = [PanelTrade(symbol="portfolio", timestamp=int(datetime.fromisoformat(r["ts"]).timestamp()),
                         direction=1, regime="all", gross_bps=g, net_bps=g - COST_BPS, mae_bps=None)
              for r, g in zip(rows, gross)]
    lo, _, hi = time_block_bootstrap_mean_ci(trades, block_size=block, seed=0, n_boot=2000)
    return {"n_periods": len(rows), "gross_bps": round(float(gross.mean()), 2),
            "net_full_turnover_bps": round(float(gross.mean() - COST_BPS), 2),
            "net_ci_full_turnover_bps": [round(lo, 2) if lo is not None else None, round(hi, 2) if hi is not None else None],
            "mean_turnover": round(float(turn.mean()), 3),
            "net_turnover_scaled_bps": round(float((gross - COST_BPS * turn).mean()), 2)}


def rank_ic(scores: dict[str, pd.Series], fwd: pd.Series) -> dict:
    ics = []
    for ts, s in scores.items():
        f = fwd.xs(ts, level="ts").loc[s.index]
        if len(s) >= 5:
            ics.append(s.rank().corr(f.rank()))
    ics = np.array([v for v in ics if np.isfinite(v)])
    return {"ic_mean": round(float(ics.mean()), 4), "ic_t": round(float(ics.mean() / ics.std(ddof=1) * np.sqrt(len(ics))), 2),
            "n": len(ics)} if len(ics) > 2 else {"n": len(ics)}


def scan_panel(data_dir: Path, tf: str) -> dict:
    db, short_factor, block = PANELS[tf]
    x, y = load_panel(data_dir / "panels_v2" / db, tf)
    xr = centered_rank(x)
    target = y - y.groupby(level="ts").transform("mean")
    stamps = sorted(xr.index.get_level_values("ts").unique())
    t_dt = {ts: datetime.fromisoformat(ts) for ts in stamps}
    start = t_dt[stamps[0]] + timedelta(days=WARMUP_DAYS)
    ranker, baseline, coefs = {}, {}, []
    beta, next_fit = None, start
    for ts in stamps:
        now = t_dt[ts]
        if now < start:
            continue
        if now >= next_fit:
            # only rows whose forward bar has closed by `now`
            train = [s for s in stamps if t_dt[s] + BAR[tf] <= now]
            xt = xr.loc[train].to_numpy()
            yt = target.loc[xr.loc[train].index].to_numpy()
            beta = np.linalg.solve(xt.T @ xt + RIDGE_ALPHA * np.eye(xt.shape[1]), xt.T @ yt)
            coefs.append({"fit_at": ts, **{c: round(float(b), 6) for c, b in zip(xr.columns, beta)}})
            next_fit = now + timedelta(days=REFIT_DAYS)
        row = xr.xs(ts, level="ts")
        ranker[ts] = pd.Series(row.to_numpy() @ beta, index=row.index)
        baseline[ts] = -row[short_factor]
    return {
        "timeframe": tf, "factors": list(xr.columns), "oos_from": start.isoformat(),
        "ranker": {**summarize(run_strategy(ranker, y), block), **rank_ic(ranker, y)},
        "baseline_reversal": {**summarize(run_strategy(baseline, y), block), **rank_ic(baseline, y)},
        "coefficients": coefs,
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=Path("data"))
    ap.add_argument("--out", type=Path, default=Path("data/research/l2_xs_ranker_scan_20261026.json"))
    args = ap.parse_args()
    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "governed": False,
              "cost_bps_per_period_full_turnover": COST_BPS, "quantile": QUANTILE,
              "panels": [scan_panel(args.data_dir, tf) for tf in PANELS]}
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    for p in report["panels"]:
        print(p["timeframe"], "ranker", {k: v for k, v in p["ranker"].items()})
        print(p["timeframe"], "baseline", {k: v for k, v in p["baseline_reversal"].items()})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
