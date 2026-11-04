"""How much does the static universe v2 bias historical 1d research? (HG-EVOLVE-1103 D4). NOT evidence.

The v2 contract is a fixed list of 20 pairs chosen on 2026-10-25, but the 1d panel goes
back to 2022-10. This script builds a research point-in-time universe (each month: top
20 eligible USDT spot pairs by the previous month's quote volume, including pairs
Binance has since halted, as far as /api/v3/exchangeInfo still lists them) and runs
the same screens on both:

- equal-weight mean daily forward return of the members (what survivorship inflates);
- the 1d single-factor reversal (``ret_1d``, short) of ``l2_xs_ranker_scan.py``.

Same period as the reversal acceptance run: 2023-03-02 .. 2026-10-24. Writes
data/research/pit_universe/ (membership, bars) and the exploration ledger.

Usage:
    python scripts/research/pit_universe_survivorship.py [--data-dir data]
"""
from __future__ import annotations

import argparse
import json
import time
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from sigforge.contracts.production_costs import PRODUCTION_CONSERVATIVE_TCA_BPS
from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.pit_membership import eligible_symbol, monthly_membership
from sigforge.layer7_evolution.research.factor_screen import load_panel_factor, record_screen, screen_factor

API = "https://api.binance.com/api/v3"
START, END = "2023-03-02T00:00:00+00:00", "2026-10-24T00:00:00+00:00"
TOP_N = 20
DAY = timedelta(days=1)


def _get(path: str):
    for attempt in range(6):
        try:
            with urllib.request.urlopen(f"{API}/{path}", timeout=30) as resp:
                return json.loads(resp.read())
        except Exception:  # noqa: BLE001 - flaky proxy; give up after six tries
            if attempt == 5:
                raise
            time.sleep(2 + 3 * attempt)


def _month(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).strftime("%Y-%m")


def _iso_day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).replace(hour=0).isoformat()


def daily_closes(symbol: str) -> dict[str, float]:
    start = int(datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    end = int(datetime(2026, 10, 25, tzinfo=timezone.utc).timestamp() * 1000)
    out: dict[str, float] = {}
    while start < end:
        rows = _get(f"klines?symbol={urllib.parse.quote(symbol)}&interval=1d&startTime={start}&endTime={end - 1}"
                    "&limit=1000")
        if not rows:
            break
        out.update({_iso_day(r[0]): float(r[4]) for r in rows if r[6] < end})
        start = rows[-1][0] + 86_400_000
        time.sleep(0.1)
    return out


def pit_panel(members: dict[str, list[str]], closes: dict[str, dict[str, float]]) -> tuple[dict, dict]:
    """factor ret_1d(ts) from bars closed before ts; forward = the bar starting at ts (v2 panel convention)."""
    factors: dict[str, dict[str, float]] = {}
    forwards: dict[str, dict[str, float]] = {}
    day = datetime.fromisoformat(START)
    while day <= datetime.fromisoformat(END):
        ts, d1, d2 = day.isoformat(), (day - DAY).isoformat(), (day - 2 * DAY).isoformat()
        for sym in members.get(day.strftime("%Y-%m"), []):
            c = closes.get(sym, {})
            if all(k in c for k in (ts, d1, d2)):
                factors.setdefault(ts, {})[sym] = c[d1] / c[d2] - 1
                forwards.setdefault(ts, {})[sym] = c[ts] / c[d1] - 1
        day += DAY
    return factors, forwards


def ew_mean_bps(forwards: dict, stamps: list[str]) -> float:
    return float(np.mean([np.mean(list(forwards[ts].values())) for ts in stamps if forwards.get(ts)]) * 1e4)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    out_dir = data / "research" / "pit_universe"
    out_dir.mkdir(parents=True, exist_ok=True)
    apply_data_proxy(load_sigforge_settings("config"))

    info = _get("exchangeInfo")["symbols"]
    status = {s["symbol"]: s["status"] for s in info if s.get("quoteAsset") == "USDT" and eligible_symbol(s["symbol"])}
    cache = out_dir / "monthly_quote_volume.json"  # resumable: the proxy drops connections now and then
    volumes: dict[str, dict[str, float]] = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    since = int(datetime(2023, 1, 1, tzinfo=timezone.utc).timestamp() * 1000)
    for i, sym in enumerate(s for s in sorted(status) if s not in volumes):
        rows = _get(f"klines?symbol={urllib.parse.quote(sym)}&interval=1M&startTime={since}&limit=60") or []
        volumes[sym] = {_month(r[0]): float(r[7]) for r in rows}
        if i % 50 == 0:
            cache.write_text(json.dumps(volumes), encoding="utf-8")
        time.sleep(0.1)
    cache.write_text(json.dumps(volumes), encoding="utf-8")
    months = sorted({datetime.fromisoformat(START).strftime("%Y-%m"), *(
        (datetime.fromisoformat(START) + timedelta(days=31 * i)).strftime("%Y-%m") for i in range(48))})
    months = [m for m in months if m <= END[:7]]
    members = monthly_membership(volumes, months=months, top_n=TOP_N)
    union = sorted({s for ms in members.values() for s in ms})
    bars = out_dir / "daily_closes.json"
    closes: dict[str, dict[str, float]] = json.loads(bars.read_text(encoding="utf-8")) if bars.exists() else {}
    for sym in (s for s in union if s not in closes):
        closes[sym] = daily_closes(sym)
        bars.write_text(json.dumps(closes), encoding="utf-8")
    (out_dir / "membership_top20.json").write_text(json.dumps(
        {"rule": f"top {TOP_N} eligible USDT spot pairs by previous-month quote volume", "members": members,
         "status_now": {s: status[s] for s in union}}, indent=2), encoding="utf-8")

    pit_f, pit_w = pit_panel(members, closes)
    v2_f, v2_w = load_panel_factor(data / "panels_v2" / "factor_panel_v2_1d.db", "ret_1d", "1d")
    stamps = sorted(ts for ts in pit_f if START <= ts <= END and ts in v2_f)
    ledger = data / "research" / "discovery" / "exploration_ledger.jsonl"
    cards = {}
    for name, (f, w) in {"static_v2": (v2_f, v2_w), "pit_top20": (pit_f, pit_w)}.items():
        card = screen_factor({ts: f[ts] for ts in stamps}, w, direction="short",
                             cost_bps=PRODUCTION_CONSERVATIVE_TCA_BPS, block_size=5)
        record_screen(card, ledger, unit_id="DISCOVERY-PIT-1103", description=f"ret_1d reversal on {name}",
                      parameters={"universe": name, "timeframe": "1d"})
        cards[name] = {**card, "ew_mean_forward_bps": ew_mean_bps(w, stamps)}

    v2_syms = {s.replace("/", "") for ts in stamps for s in v2_f[ts]}
    overlap = [len(set(pit_f[ts]) & {s.replace("/", "") for s in v2_f[ts]}) for ts in stamps]
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(), "governed": False, "period": [START, END],
        "days": len(stamps), "pit_distinct_members": len(union),
        "pit_members_not_in_v2": sorted(set(union) - v2_syms),
        "pit_members_not_trading_now": sorted(s for s in union if status[s] != "TRADING"),
        "mean_daily_overlap_with_v2": float(np.mean(overlap)),
        "cards": cards,
        "survivorship_ew_bps_per_day": cards["static_v2"]["ew_mean_forward_bps"] - cards["pit_top20"]["ew_mean_forward_bps"],
        "limitation": "pairs that Binance removed from exchangeInfo entirely are missing from the PIT universe",
    }
    path = data / "research" / "pit_universe_survivorship_20261103.json"
    path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "cards"}, indent=2))
    for name, card in cards.items():
        print(name, {k: card.get(k) for k in ("n_periods", "ew_mean_forward_bps", "gross_bps", "direction_rank_ic_mean",
                                               "rank_ic_t", "mean_turnover", "net_turnover_scaled_bps")})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
