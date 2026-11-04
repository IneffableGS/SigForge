"""First exploratory factor screen batch (HG-EVOLVE-1103 D2). NOT governed evidence.

1. Tool acceptance: the single-factor reversal of ``l2_xs_ranker_scan.py`` on the same
   periods (4h from 2026-02-23T16:00, 1464 periods; 1d from 2023-03-02, 1333 periods).
2. Candidates: Data Vision derivative factors (``layer2_factor/vision_derivative_factors``)
   on the universe v2 4h and 1d panels. Directions are declared here, before the run;
   the batch size is the DSR trial count. Only timestamps before DISCOVERY_END are used:
   the H-XREV-4H and H-NEWINFO prospective windows start there.

Every screen is appended to the exploration ledger. A result here can only justify
writing a preregistration; it is not a claim.

Usage:
    python scripts/research/factor_screen_batch.py [--data-dir data]
        [--out data/research/factor_screen_20261103.json]
        [--ledger data/research/discovery/exploration_ledger.jsonl]
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.layer2_factor.vision_derivative_factors import build_vision_factors
from sigforge.layer7_evolution.research.exploration_accounting import exploration_summary
from sigforge.layer7_evolution.research.factor_screen import load_panel_factor, record_screen, screen_factor

DISCOVERY_END = "2026-10-25T20:00:00+00:00"  # H-XREV-4H freeze; H-NEWINFO froze at 2026-10-26T00:00
VISION_START = "2025-10-27T00:00:00+00:00"   # first full day of local Data Vision metrics
ACCEPTANCE = (("4h", "ret_4h", "2026-02-23T16:00:00+00:00", 1464, 6),
              ("1d", "ret_1d", "2023-03-02T00:00:00+00:00", 1333, 1))
# timeframe -> (window hours, bootstrap block, baseline price factors)
TIMEFRAMES = {"4h": (4, 6, ("ret_4h", "vol_24h")), "1d": (24, 5, ("ret_1d", "vol_6d"))}
CANDIDATES = (  # (factor id, declared direction, rationale)
    ("vis_taker_ratio", "long", "follow aggressive flow (historical analogue of H-TAKER-4H)"),
    ("vis_oi_change", "long", "new open interest = capital entering the coin"),
    ("vis_top_position_ratio", "long", "follow top-trader positioning"),
    ("vis_global_account_ratio", "short", "fade crowded retail accounts"),
    ("vis_funding", "short", "fade expensive longs (historical analogue of H-FUND-4H)"),
)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--out", default="data/research/factor_screen_20261103.json")
    parser.add_argument("--ledger", default="data/research/discovery/exploration_ledger.jsonl")
    args = parser.parse_args(argv)
    data, ledger = Path(args.data_dir), Path(args.ledger)
    cost = PRODUCTION_CONSERVATIVE_TCA_BPS
    trials = int(exploration_summary(ledger)["tests_conducted"]) + len(CANDIDATES) * len(TIMEFRAMES)
    report: dict = {"generated_at": datetime.now(timezone.utc).isoformat(), "governed": False,
                    "discovery_end": DISCOVERY_END, "cost_bps_round_trip_per_leg": cost,
                    "number_of_trials": trials, "acceptance": [], "candidates": []}

    for tf, fid, start, n, block in ACCEPTANCE:
        f, w = load_panel_factor(data / "panels_v2" / f"factor_panel_v2_{tf}.db", fid, tf)
        keep = [ts for ts in sorted(f) if ts >= start and ts in w][:n]
        card = screen_factor({ts: f[ts] for ts in keep}, w, direction="short", cost_bps=cost, block_size=block)
        record_screen(card, ledger, unit_id="DISCOVERY-ACCEPTANCE", description=f"{fid} reversal vs l2_xs_ranker_scan",
                      parameters={"timeframe": tf, "factor": fid})
        report["acceptance"].append({"timeframe": tf, "factor": fid, **card})

    for tf, (window_h, block, base_ids) in TIMEFRAMES.items():
        db = data / "panels_v2" / f"factor_panel_v2_{tf}.db"
        _, forwards = load_panel_factor(db, base_ids[0], tf)
        baselines = {b: load_panel_factor(db, b, tf)[0] for b in base_ids}
        stamps = sorted(ts for ts in forwards if VISION_START <= ts < DISCOVERY_END)
        symbols = sorted({s for ts in stamps for s in forwards[ts]})
        factors = build_vision_factors(data / "binance_vision" / "vision.db", data / "derivatives_history.db",
                                       timestamps=stamps, window_hours=window_h, symbols=symbols)
        for fid, direction, why in CANDIDATES:
            card = screen_factor(factors[fid], forwards, direction=direction, cost_bps=cost, block_size=block,
                                 baselines=baselines, number_of_trials=trials)
            record_screen(card, ledger, unit_id="DISCOVERY-VISION-1103", description=f"{fid} {tf} {direction}",
                          parameters={"timeframe": tf, "factor": fid, "window_hours": window_h, "rationale": why})
            report["candidates"].append({"timeframe": tf, "factor": fid, "rationale": why, **card})
            print(f"{tf} {fid:26s} {direction:5s} {card['status']:12s} n={card['n_periods']:4d} "
                  f"dirIC={card.get('direction_rank_ic_mean')} incIC={card.get('incremental_rank_ic_mean')} "
                  f"gross={card.get('gross_bps')} turn={card.get('mean_turnover')} "
                  f"scaled={card.get('net_turnover_scaled_bps')} boot=({card.get('scaled_net_boot_lo_bps')}, "
                  f"{card.get('scaled_net_boot_hi_bps')}) dsr={card.get('deflated_sharpe_probability')}")

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {out}; ledger {ledger}: {exploration_summary(ledger)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
