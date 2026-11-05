"""Stage 1 of S4 new-perpetual fade: the announcement event study (CHG-2026-11-035). ONE SHOT.

Reads the declared spec (``config/research/incubation/2026-11-06-s4-new-perp-fade-holdout.json``; its sha256 is in
the result), the Binance announcements (catalog 48, ``data/announcements/binance.db``), the perpetual daily closes
and the research universe membership, builds the declared events (``listing_events.build_events``), fetches each
event's funding settlements from public ``GET /fapi/v1/fundingRate``, applies the pre-declared decision rule once and
writes ``data/research/incubation/s4-newperp-fade_holdout.json``. It refuses to run again once the result exists.

Choices fixed before the run (2026-11-06, no return or funding value seen; a count-only availability check found
funding for 129 of 131 events):
- closes are the Data Vision daily closes of every USDT perpetual (``research/universe100/perp_daily.db``, contracts
  delisted later included), so the event set does not depend on which contracts survived;
- an event without both closes is left out, nothing is estimated (a contract delisted within the holding period is
  therefore missing, which can only understate a short);
- the means and the bootstrap use the events whose funding is known; the coverage is their share of the events
  with both closes;
- the market leg of the market-adjusted return carries no cost of its own (the spec declares one round trip).

Usage:
    python scripts/research/listing_event_holdout.py [--spec ...] [--data-dir data]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sqlite3
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members
from sigforge.layer1_data.sources.vision_download import http_get
from sigforge.layer7_evolution.research import listing_events as le
from sigforge.layer7_evolution.research.trend_following import _ms

SPEC = Path("config/research/incubation/2026-11-06-s4-new-perp-fade-holdout.json")
ANNOUNCEMENTS = Path("announcements") / "binance.db"
BARS = Path("research") / "universe100" / "perp_daily.db"
OUT_DIR = Path("research") / "incubation"  # <strategy id, lower case>_holdout.json
FAPI = "https://fapi.binance.com"
CATALOG = 48
MIN_COVERAGE = 0.80


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def _funding(event: dict, hold_days: int) -> float | None:
    entry = date.fromisoformat(event["entry_day"])
    lo, hi = _ms(entry + timedelta(days=1)), _ms(entry + timedelta(days=hold_days + 1)) - 1
    status, body = http_get(f"{FAPI}/fapi/v1/fundingRate?symbol={event['symbol']}&startTime={lo}&endTime={hi}&limit=1000")
    if status != 200 or not body:
        return None
    rows = sorted((int(x["fundingTime"]), float(x["fundingRate"])) for x in json.loads(body))
    return le.held_funding(rows, entry_day=entry, hold_days=hold_days) if rows else None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--spec", default=str(SPEC))
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    data, spec_path = Path(args.data_dir), Path(args.spec)
    raw = spec_path.read_bytes()
    spec = json.loads(raw)
    out = data / OUT_DIR / f"{spec['strategy_id'].lower()}_holdout.json"
    if out.exists():
        print(f"REFUSED: {out} exists; the event study was already evaluated (one shot)", file=sys.stderr)
        return 2
    sha = hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    trade, stats = spec["trade"], spec["statistics"]
    start, end = (date.fromisoformat(d) for d in spec["events"]["window"])
    hold = int(trade["hold_days"])
    apply_data_proxy(load_sigforge_settings("config"))

    with closing(_ro(data / ANNOUNCEMENTS)) as conn:
        rows = conn.execute("SELECT title, release_ms FROM announcements WHERE catalog_id = ?", (CATALOG,)).fetchall()
    closes: dict[str, dict[str, float]] = {}
    with closing(_ro(data / BARS)) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                closes.setdefault(sym, {})[day] = float(close)
    first_day = {sym: min(days) for sym, days in closes.items()}
    members = research_members(load_index_contract(data / RESEARCH_CONTRACT_RELPATH))
    market = le.market_index(members, closes, start=start - timedelta(days=1), end=end + timedelta(days=hold + 10))

    events = le.build_events(rows, first_day, start=start, end=end)
    with ThreadPoolExecutor(args.workers) as pool:
        funded = dict(zip((e["symbol"] for e in events), pool.map(lambda e: _funding(e, hold), events), strict=True))
    funding = {sym: f for sym, f in funded.items() if f is not None}
    records = le.event_records(events, closes, market, funding, hold_days=hold,
                               cost_round_trip=float(trade["cost_bps_round_trip"]) / 1e4)
    summary = le.summarize_events(records, n_boot=int(stats["n_boot"]), seed=int(stats["seed"]))
    enter = ((summary.get("funding_coverage") or 0.0) >= MIN_COVERAGE and summary.get("mean_net_2x_cost", -1.0) > 0
             and summary.get("p_positive_2x_cost", 1.0) <= 0.10)
    result = {"strategy_id": spec["strategy_id"], "spec": spec_path.as_posix(), "spec_sha256": sha,
              "evaluated_at": datetime.now(timezone.utc).isoformat(), "summary": summary,
              "decision": "ENTER_TIER0" if enter else "NOT_ENTERED", "decision_rule": spec["decision_rule"],
              "sources": {"announcements": f"{(data / ANNOUNCEMENTS).as_posix()} catalog {CATALOG}",
                          "closes": (data / BARS).as_posix(), "funding": f"{FAPI}/fapi/v1/fundingRate"},
              "events": records}
    if enter:
        result["expectation"] = {"event_return": 0.5 * summary["mean_net"], "event_std": summary["std_net"],
                                 "rule": "half the holdout mean per event, its standard deviation"}
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    s = summary
    print(f"{spec['strategy_id']}: events={s['events']} measured={s['measured']} funded={s['funded']} "
          f"coverage={s['funding_coverage'] or 0:.0%} months={s.get('months')} mean net={s.get('mean_net', 0):.2%} "
          f"2x-cost={s.get('mean_net_2x_cost', 0):.2%} median 2x={s.get('median_net_2x_cost', 0):.2%} "
          f"hit={s.get('hit_rate_2x_cost', 0):.0%} price={s.get('mean_price', 0):.2%} funding={s.get('mean_funding', 0):.2%} "
          f"p(2x)={s.get('p_positive_2x_cost', 1):.3f} -> {result['decision']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
