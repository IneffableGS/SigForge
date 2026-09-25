"""RG-05 v2 Research Execution — 18-cell Sequential Direction on real data.

Executes the Human-authorized DEC-RESEARCH-ALPHA-2026-09-17 research round:
SEQ-DIR-3 and SEQ-DIR-5 across SOL/BTC/ETH at H{6,12,24}.

All signals strictly backward-looking. All results honestly recorded.
CONTROLLED EXECUTION — results are research evidence, not production trading.
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / "data" / "rg05_v2_research"
OUT.mkdir(parents=True, exist_ok=True)

COST_RT = 0.0014  # 14 bps RT
OOS_START = pd.Timestamp("2026-01-01T00:00:00Z")
ASSETS = ("SOL", "BTC", "ETH")
HORIZONS = (6, 12, 24)
THRESHOLDS = (3, 5)

DATA_FILES = {
    "SOL": ROOT / "data/production_alpha/sol_usdt/raw/klines_1h.csv",
    "BTC": ROOT / "data/experiment1b_research/raw/BTCUSDT-1h.csv",
    "ETH": ROOT / "data/experiment1b_research/raw/ETHUSDT-1h.csv",
}

# LOCK reference
LOCK = json.load(open(ROOT / "docs/research/rg-05/research_unit_lock.json", encoding="utf-8"))


def load_asset(asset: str) -> pd.DataFrame:
    df = pd.read_csv(DATA_FILES[asset])
    df["timestamp_utc"] = pd.to_datetime(df["timestamp_utc"], format="ISO8601", utc=True)
    df = df.sort_values("timestamp_utc").drop_duplicates("timestamp_utc").set_index("timestamp_utc")
    for col in ("close", "high", "low", "volume"):
        df[col] = df[col].astype(float)
    return df


def compute_run_lengths(close: pd.Series) -> tuple[pd.Series, pd.Series]:
    """Compute run_length_up and run_length_down per HG-RG-05 zero-return semantics.
    
    direction[t] = +1 if return[t] > 0, -1 if return[t] < 0, 0 if return[t] == 0
    run_length_up[t] = run_length_up[t-1] + 1 if direction[t] == +1, else 0
    run_length_down[t] = run_length_down[t-1] + 1 if direction[t] == -1, else 0
    """
    ret = close.pct_change()
    direction = pd.Series(np.sign(ret), index=close.index)

    run_up = pd.Series(0, index=close.index)
    run_down = pd.Series(0, index=close.index)
    up_acc = 0
    down_acc = 0
    for i in range(len(close)):
        d = direction.iloc[i]
        if d == 1:
            up_acc += 1
            down_acc = 0
        elif d == -1:
            down_acc += 1
            up_acc = 0
        else:  # direction == 0 → BREAKS BOTH RUNS
            up_acc = 0
            down_acc = 0
        run_up.iloc[i] = up_acc
        run_down.iloc[i] = down_acc
    return run_up, run_down


def evaluate_cell(signal: pd.Series, close: pd.Series, horizon: int, oos_start: pd.Timestamp) -> dict:
    """Evaluate one (signal, horizon) pair on the OOS window.
    
    Non-overlap: every horizon-th bar. Cost: 14bps RT per position entry.
    """
    pos = signal.reindex(close.index).fillna(0)
    fwd = close.pct_change(horizon).shift(-horizon)

    returns = fwd * pos
    oos_mask = close.index >= oos_start
    oos_returns = returns[oos_mask].dropna()

    # non-overlap: every horizon-th observation
    oos_returns = oos_returns.iloc[::horizon]

    # only count non-zero positions (flat bars don't count)
    active = pos[oos_mask].reindex(oos_returns.index).fillna(0)
    non_zero = active != 0
    net = oos_returns[non_zero] - COST_RT * (non_zero.astype(float))

    n = len(net)
    if n < 2:
        return {"n": n, "mean_bps": None, "ci_low_bps": None, "ci_high_bps": None, "std_bps": None}

    mean = net.mean()
    std = net.std()
    se = std / math.sqrt(n) if n > 1 and std > 0 else 0.0

    return {
        "n": n,
        "mean_bps": round(mean * 10000, 4),
        "ci_low_bps": round((mean - 1.96 * se) * 10000, 4),
        "ci_high_bps": round((mean + 1.96 * se) * 10000, 4),
        "std_bps": round(std * 10000, 4),
    }


def main() -> int:
    print("RG-05 v2 Research Execution — 18-cell Sequential Direction")
    print(f"LOCK: identity={LOCK['identity_sha256'][:16]}... lock={LOCK['lock_sha256'][:16]}...")
    print(f"OOS start: {OOS_START}")

    # load data
    data = {a: load_asset(a) for a in ASSETS}
    print(f"Loaded {len(data)} assets: {[(a, len(d)) for a, d in data.items()]}")

    # compute run lengths
    run_lengths = {}
    for asset in ASSETS:
        close = data[asset]["close"]
        up, down = compute_run_lengths(close)
        run_lengths[asset] = (up, down)
        nz_up = (up >= 3).sum()
        nz_down = (down >= 3).sum()
        print(f"  {asset}: run_length_up>=3 count={nz_up}, run_length_down>=3 count={nz_down}")

    # define all 18 cells
    cells = []
    cid = 0
    for threshold in THRESHOLDS:
        for asset in ASSETS:
            for h in HORIZONS:
                cid += 1
                cells.append({
                    "cell_id": f"RG05V2-{cid:03d}",
                    "threshold": threshold,
                    "asset": asset,
                    "horizon": h,
                })

    print(f"Total cells: {len(cells)}")

    # execute all 18 cells
    results = []
    for cell in cells:
        asset = cell["asset"]
        threshold = cell["threshold"]
        h = cell["horizon"]
        up, down = run_lengths[asset]

        # signal: +1 if run_length_up >= threshold (continuation), -1 if run_length_down >= threshold, else 0
        signal = pd.Series(0, index=close_index := data[asset].index)
        signal[up >= threshold] = 1
        signal[down >= threshold] = -1

        evaluation = evaluate_cell(signal, data[asset]["close"], h, OOS_START)
        results.append({**cell, **evaluation})

        status = "CERTIFIABLE" if evaluation.get("ci_low_bps") is not None and evaluation["ci_low_bps"] >= 22.0 and evaluation["n"] >= 50 else "not_certifiable"
        print(f"  {cell['cell_id']}: {asset} N={threshold} H={h} n={evaluation['n']} mean={evaluation.get('mean_bps','N/A')} ci_low={evaluation.get('ci_low_bps','N/A')} → {status}")

    # compute p-values and Holm correction
    from sigforge.application.multiplicity_governance import holm_step_down, one_sided_p_value

    p_values = []
    for r in results:
        if r.get("n", 0) >= 2 and r.get("mean_bps") is not None and r.get("std_bps") is not None and r["std_bps"] > 0:
            p = one_sided_p_value(r["mean_bps"], r["std_bps"], r["n"])
        else:
            p = 1.0
        r["p_value"] = round(p, 8)
        p_values.append(p)

    holm_results = holm_step_down(p_values, alpha=0.05)
    for i, r in enumerate(results):
        r["holm_significant"] = holm_results[i]

    # summary
    certified = sum(1 for r in results if r.get("ci_low_bps") is not None and r["ci_low_bps"] >= 22.0 and r.get("n", 0) >= 50)
    holm_sig = sum(1 for h in holm_results if h)
    positive_ci = sum(1 for r in results if r.get("ci_low_bps") is not None and r["ci_low_bps"] > 0)

    print(f"\n=== EXECUTION SUMMARY ===")
    print(f"Total cells: {len(results)}")
    print(f"n>=50: {sum(1 for r in results if r.get('n',0)>=50)}")
    print(f"CI-low>0: {positive_ci}")
    print(f"CI-low>=22 & n>=50: {certified}")
    print(f"Holm significant: {holm_sig}")

    # write output
    output = {
        "kind": "rg05_v2_research_results",
        "gate_id": "DEC-RESEARCH-ALPHA-2026-09-17",
        "lock_identity_sha256": LOCK["identity_sha256"],
        "lock_sha256": LOCK["lock_sha256"],
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "oos_start": str(OOS_START),
        "cost_rt_bps": COST_RT * 10000,
        "total_cells": len(cells),
        "multiplicity": {
            "method": "Holm step-down",
            "scope": "Research-Unit-wise",
            "alpha": 0.05,
            "tests_conducted": len(results),
        },
        "results": results,
    }
    out_path = OUT / "research_results.json"
    out_path.write_text(json.dumps(output, indent=2, default=str), encoding="utf-8")
    print(f"Results written to {out_path}")

    return 0


if __name__ == "__main__":
    sys.exit(main())
