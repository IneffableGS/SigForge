"""Run a declared exploratory screen batch (07 DP-7; HG-EVOLVE-1103 D2). NOT governed evidence.

The batch is a spec file (``factor_screen.load_screen_spec``) written before the run;
its sha256 goes into every exploration-ledger record and the DSR trial count is the
ledger total plus this batch. Sources:

- ``pit_price``: daily price factors (``layer2_factor.pit_price_panel``) on the research
  point-in-time universe (``data/research/pit_universe/``, built by
  ``pit_universe_survivorship.py``) or on the static v2 list (``panels_v2/ohlcv_v2.db``);
- ``vision``: Data Vision derivative factors on the v2 1d panel (v2 symbols only); a candidate may
  declare ``window_hours`` (default 24) for the metric window;
- ``index_panel``: the crypto 20 index panels (``build_index_panels.py``; ``panel`` 1d =
  daily holding, 1w = weekly holding), point-in-time index membership (CHG-2026-11-013);
- ``research_panel``: the research universe "crypto 100" panels (``build_research_panels.py``), each candidate
  inside its own declared ``period``; the card adds ``leg_liquidity_usdt`` (``weekly_discovery.leg_liquidity``,
  a capacity proxy) and the ledger record carries ``library_entry`` / ``quarter`` (CHG-2026-11-023).

Usage:
    python scripts/research/factor_screen_run.py --spec config/research/discovery/<batch>.json [--data-dir data]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from sigforge.layer2_factor.pit_price_panel import build_pit_price_factors
from sigforge.layer2_factor.vision_derivative_factors import build_vision_factors
from sigforge.layer7_evolution.research import factor_diagnostics
from sigforge.layer7_evolution.research.exploration_accounting import exploration_summary
from sigforge.layer7_evolution.research.factor_screen import (
    load_panel_factor,
    load_screen_spec,
    record_screen,
    screen_factor,
)
from sigforge.layer7_evolution.research.weekly_discovery import leg_liquidity

LEDGER = Path("research") / "discovery" / "exploration_ledger.jsonl"
BLOCK_1D = 5
BLOCK_1W = 4  # a month of weekly periods
INDEX_DIR = Path("research") / "crypto_index"
RESEARCH_DIR = Path("research") / "universe100"


def v2_closes(data: Path) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    with sqlite3.connect(f"file:{(data / 'panels_v2' / 'ohlcv_v2.db').as_posix()}?mode=ro", uri=True) as conn:
        for sym, ts, close in conn.execute("SELECT symbol, ts, close FROM ohlcv_history WHERE timeframe = '1d'"):
            out.setdefault(sym.replace("/", ""), {})[ts] = float(close)
    return out


def price_panels(data: Path, period: list[str]) -> dict[str, tuple[dict, dict]]:
    pit_dir = data / "research" / "pit_universe"
    pit_members = json.loads((pit_dir / "membership_top20.json").read_text(encoding="utf-8"))["members"]
    pit_closes = json.loads((pit_dir / "daily_closes.json").read_text(encoding="utf-8"))
    closes = v2_closes(data)
    months = sorted(pit_members)
    v2_members = {m: sorted(closes) for m in months}
    return {"pit_top20": build_pit_price_factors(pit_members, pit_closes, start=period[0], end=period[1]),
            "v2": build_pit_price_factors(v2_members, closes, start=period[0], end=period[1])}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", required=True)
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data, spec = Path(args.data_dir), load_screen_spec(args.spec)
    ledger = data / LEDGER
    trials = int(exploration_summary(ledger)["tests_conducted"]) + len(spec["candidates"])
    cost = float(spec["cost_bps_round_trip"])
    end = spec["discovery_end"]

    prices = price_panels(data, spec["price_period"]) if any(
        c["source"] == "pit_price" for c in spec["candidates"]) else {}
    vision = None
    if any(c["source"] == "vision" for c in spec["candidates"]):
        db = data / "panels_v2" / "factor_panel_v2_1d.db"
        _, fwd = load_panel_factor(db, "ret_1d", "1d")
        lo, hi = spec["vision_period"]
        stamps = sorted(ts for ts in fwd if lo <= ts <= hi and ts < end)
        symbols = sorted({s for ts in stamps for s in fwd[ts]})
        windows = sorted({int(c.get("window_hours", 24)) for c in spec["candidates"] if c["source"] == "vision"})
        vis = {w: build_vision_factors(data / "binance_vision" / "vision.db", data / "derivatives_history.db",
                                       timestamps=stamps, window_hours=w, symbols=symbols) for w in windows}
        vision = (vis, fwd, {b: load_panel_factor(db, b, "1d")[0] for b in ("ret_1d", "vol_6d")})

    index_panels: dict[str, tuple[Path, dict]] = {}
    for panel in sorted({c["panel"] for c in spec["candidates"] if c["source"] == "index_panel"}):
        db = data / INDEX_DIR / f"factor_panel_index20_{panel}.db"
        lo, hi = spec["index_period"]
        _, fwd = load_panel_factor(db, "ret_1d", panel)
        index_panels[panel] = (db, {ts: v for ts, v in fwd.items() if lo <= ts <= hi and ts < end})

    research_cache: dict[tuple[Path, str], tuple[dict, dict]] = {}
    report = {"generated_at": datetime.now(timezone.utc).isoformat(), "governed": False, "batch_id": spec["batch_id"],
              "spec": args.spec, "spec_sha256": spec["spec_sha256"], "number_of_trials": trials, "results": []}
    for c in spec["candidates"]:
        if c["source"] == "pit_price":
            factors, fwd = prices[c["universe"]]
            panel = {ts: v for ts, v in factors[c["factor"]].items() if ts < end}
            baselines = {b: factors[b] for b in ("ret_1d", "vol_28d") if b != c["factor"]}
        elif c["source"] == "index_panel":
            db, fwd = index_panels[c["panel"]]
            panel = {ts: v for ts, v in load_panel_factor(db, c["factor"], c["panel"])[0].items() if ts in fwd}
            baselines = {b: load_panel_factor(db, b, c["panel"])[0] for b in ("ret_1d", "vol_28d") if b != c["factor"]}
        elif c["source"] == "research_panel":
            db = data / RESEARCH_DIR / f"factor_panel_u100_{c['panel']}.db"
            lo, hi = c["period"]
            if (db, "ret_1d") not in research_cache:
                research_cache[(db, "ret_1d")] = load_panel_factor(db, "ret_1d", c["panel"])
            _, fwd_all = research_cache[(db, "ret_1d")]
            fwd = {ts: v for ts, v in fwd_all.items() if lo <= ts < hi and ts < end}
            panel = {ts: v for ts, v in load_panel_factor(db, c["factor"], c["panel"])[0].items() if ts in fwd}
            baselines = {b: load_panel_factor(db, b, c["panel"])[0] for b in ("ret_1d", "vol_28d") if b != c["factor"]}
            size = load_panel_factor(db, "size_qv90", c["panel"])[0]
        else:
            vis, fwd, baselines = vision
            panel = vis[int(c.get("window_hours", 24))][c["factor"]]
        weighting = c.get("weighting", "equal")
        risk = factors["vol_28d"] if weighting == "inverse_vol" else None
        block = BLOCK_1W if c.get("panel") == "1w" else BLOCK_1D
        card = screen_factor(panel, fwd, direction=c["direction"], cost_bps=cost, block_size=block,
                             baselines=baselines, number_of_trials=trials,
                             rebalance_every=int(c.get("rebalance_every", 1)), weighting=weighting, risk=risk)
        if c["source"] == "research_panel":
            card["leg_liquidity_usdt"] = leg_liquidity(panel, fwd, size)
        record_screen(card, ledger, unit_id=spec["batch_id"],
                      description=f"{c['factor']} {c['universe']} {c['direction']} r{c.get('rebalance_every', 1)} "
                                  f"{c.get('weighting', 'equal')}"
                                  + (f" w{c['window_hours']}h" if "window_hours" in c else ""),
                      parameters={**{k: v for k, v in c.items() if k != "rationale"}, "spec_sha256": spec["spec_sha256"]})
        report["results"].append({**c, **card})
        print(f"{c['factor']:24s} {c['universe']:9s} {c['direction']:5s} {card['status']:12s} n={card['n_periods']:4d} "
              f"dirIC={card.get('direction_rank_ic_mean')} incIC={card.get('incremental_rank_ic_mean')} "
              f"gross={card.get('gross_bps')} turn={card.get('mean_turnover')} "
              f"scaled={card.get('net_turnover_scaled_bps')} boot=({card.get('scaled_net_boot_lo_bps')}, "
              f"{card.get('scaled_net_boot_hi_bps')}) dsr={card.get('deflated_sharpe_probability')}")
    out = data / "research" / f"factor_screen_{spec['batch_id'].lower()}.json"
    out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"wrote {out}; ledger: {exploration_summary(ledger)}")
    try:  # the same results taken apart for the factor library page; never a reason to fail the batch
        print(f"diagnostics: {factor_diagnostics.write_batch(report, data, cost_bps=cost)}")
    except Exception as exc:  # noqa: BLE001 - the screens are already recorded
        print(f"diagnostics skipped: {type(exc).__name__}: {exc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
