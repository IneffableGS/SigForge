"""Prospective power of a weekly low-volatility long-short unit (07 R-B; design aid, NOT evidence).

Rebuilds the in-sample weekly series of the rule that a preregistration would freeze
(research point-in-time top-20, ``vol_28d`` from closes before Monday 00:00 UTC, long the
calmest 30% / short the most volatile 30%, held Monday to Sunday buy-and-hold, cost
34 bps x turnover) and estimates how often one single evaluation of ``L`` future weeks
would pass the Research Gate (mean > 0 and block-bootstrap CI-low >= 22 bps per period)
if the future looked like the past (``x1.0``) or had half the edge (``x0.5``). Both
blocks of the simulation resample 4-week blocks of the in-sample series.

Usage:
    python scripts/research/low_volatility_power.py [--weighting equal|inverse_vol] [--data-dir data]
"""
from __future__ import annotations

import argparse
import json
import math
import random
import statistics
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer7_evolution.alpha.measure import long_short_leg_weights, risk_balanced_leg_weights

DAY = timedelta(days=1)
FIRST_MONDAY = datetime(2023, 3, 6, tzinfo=timezone.utc)
LAST_MONDAY = datetime(2026, 10, 19, tzinfo=timezone.utc)  # last full week before the discovery end
COST_PER_FULL_TURNOVER_BPS = 34.0
GATE_CI_LOW_BPS = 22.0
BLOCK = 4
LENGTHS = (52, 78, 104, 156)
SIMS = 300


def vol_28d(closes: dict[str, float], t: datetime) -> float | None:
    back = [(t - k * DAY).isoformat() for k in range(30)]
    if not all(b in closes for b in back[1:30]):
        return None
    return statistics.stdev(math.log(closes[back[k]] / closes[back[k + 1]]) for k in range(1, 29))


def week_return(closes: dict[str, float], t: datetime) -> float:
    """Close of Sunday's bar (or the last close inside the week) over the close before Monday."""
    last = None
    for k in range(7):
        last = closes.get((t + k * DAY).isoformat(), last)
    return 0.0 if last is None else last / closes[(t - DAY).isoformat()] - 1


def weekly_series(members, closes, weighting: str) -> list[float]:
    nets, prev, t = [], None, FIRST_MONDAY
    while t <= LAST_MONDAY:
        vols = {s: v for s in members.get(t.strftime("%Y-%m"), [])
                if (t - DAY).isoformat() in closes.get(s, {}) and (v := vol_28d(closes[s], t)) is not None}
        top, bottom = (risk_balanced_leg_weights(vols, vols, 0.3) if weighting == "inverse_vol"
                       else long_short_leg_weights(vols, 0.3))
        long_w, short_w = bottom, top
        turnover = 1.0 if prev is None else sum(
            sum(abs(n.get(s, 0.0) - o.get(s, 0.0)) for s in set(n) | set(o)) / 2
            for n, o in ((long_w, prev[0]), (short_w, prev[1]))) / 2
        prev = (long_w, short_w)
        gross = (sum(w * week_return(closes[s], t) for s, w in long_w.items())
                 - sum(w * week_return(closes[s], t) for s, w in short_w.items()))
        nets.append(gross * 1e4 - COST_PER_FULL_TURNOVER_BPS * turnover)
        t += 7 * DAY
    return nets


def block_sample(x: list[float], length: int, rng: random.Random) -> list[float]:
    out: list[float] = []
    while len(out) < length:
        i = rng.randrange(0, len(x) - BLOCK + 1)
        out.extend(x[i:i + BLOCK])
    return out[:length]


def ci_low(x: list[float], seed: int, n_boot: int = 300) -> float:
    rng = random.Random(seed)
    means = sorted(statistics.mean(block_sample(x, len(x), rng)) for _ in range(n_boot))
    return means[int(0.025 * n_boot)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--weighting", choices=("equal", "inverse_vol"), default="inverse_vol")
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    pit = Path(args.data_dir) / "research" / "pit_universe"
    members = json.loads((pit / "membership_top20.json").read_text(encoding="utf-8"))["members"]
    closes = json.loads((pit / "daily_closes.json").read_text(encoding="utf-8"))
    nets = weekly_series(members, closes, args.weighting)
    mean = statistics.mean(nets)
    report = {"weighting": args.weighting, "weeks": len(nets), "mean_net_bps": mean, "sd_bps": statistics.stdev(nets),
              "annualized_sharpe": mean / statistics.stdev(nets) * math.sqrt(52),
              "in_sample_ci_low_bps": ci_low(nets, seed=0, n_boot=1000), "pass_rate": {}}
    rng = random.Random(1)
    for shrink in (1.0, 0.5):
        shifted = [x - (1 - shrink) * mean for x in nets]
        for length in LENGTHS:
            passes = 0
            for i in range(SIMS):
                s = block_sample(shifted, length, rng)
                passes += statistics.mean(s) > 0 and ci_low(s, seed=i) >= GATE_CI_LOW_BPS
            report["pass_rate"][f"x{shrink}_{length}w"] = passes / SIMS
    out = Path(args.data_dir) / "research" / f"low_volatility_power_{args.weighting}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
