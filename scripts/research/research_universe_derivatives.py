"""Derivatives of the research universe "加密 100" (HG-UNIVERSE-DISCOVERY-1105 item 2, CHG-2026-11-023). DATA ONLY.

Computes no return, factor or statistic. Incremental: only files not stored yet are fetched, so it runs daily
or weekly (the weekly discovery runs it first). ``<data>/research/universe100/derivatives.db``:

- ``funding_rates`` - every settlement of each member in its member months and the month before
  (``research_derivatives.funding_months``). Data Vision monthly ``fundingRate`` files up to the last full
  month; a month whose file is not published yet (the current one, and the last one for a day or two) from
  public REST ``GET /fapi/v1/fundingRate`` (market data, no key), replaced on every run and superseded by
  the monthly file once it appears; a month Data Vision never published, from REST once
  (``research_derivatives.rest_funding_months``). A stored month's rows are replaced as a whole, never mixed.
- ``metrics_1d`` - the daily aggregate of the 5-minute ``metrics`` files (open interest value, top-trader
  position ratio, account ratio, taker ratio; ``research_derivatives.aggregate_metrics_day``) for member days
  from ``--metrics-from`` (default ``weekly_discovery.DERIVATIVE_START``, the window discovery may read; earlier
  days can be fetched later for a two-stage holdout without being looked at here).
- ``files`` - one row per stored file; ``sha256`` NULL marks a file still missing after the publication lag
  (``research_derivatives.is_settled``), which is not requested again.

Needs the research universe contract (``build_research_universe.py``); fails closed without it.

Usage:
    python scripts/research/research_universe_derivatives.py [--data-dir data] [--workers 8] [--metrics-from 2025-10-27]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.crypto_index import load_index_contract
from sigforge.layer0_universe.research_universe import RESEARCH_CONTRACT_RELPATH, research_members
from sigforge.layer1_data.sources import research_derivatives as rd
from sigforge.layer1_data.sources.binance_vision import (
    file_url,
    monthly_file_url,
    parse_funding_rates,
    parse_metrics,
)
from sigforge.layer1_data.sources.vision_download import download, http_get, open_db
from sigforge.layer7_evolution.research.weekly_discovery import DERIVATIVE_START

OUT = Path("research") / "universe100"
FAPI = "https://fapi.binance.com"
REST_WORKERS = 4  # fundingRate shares 500 requests / 5 min / IP; at most ~200 requests per run


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--metrics-from", default=DERIVATIVE_START.isoformat())
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    out = data / OUT
    apply_data_proxy(load_sigforge_settings("config"))
    contract = load_index_contract(data / RESEARCH_CONTRACT_RELPATH)  # raises when missing or tampered
    members = research_members(contract)
    started = datetime.now(timezone.utc)
    today = started.date()
    last_full_month = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m")
    db = open_db(out / "derivatives.db", rd.SCHEMA)
    have = {(k, s, p) for k, s, p in db.execute("SELECT kind, symbol, period FROM files")}
    report: dict = {"started_utc": started.isoformat(), "contract_fingerprint": contract.fingerprint, "steps": {}}

    def settle(kind: str, missing: list) -> int:
        settled = [(kind, s, p) for s, p in missing if rd.is_settled(p, today)]
        db.executemany("INSERT OR REPLACE INTO files VALUES (?, ?, ?, NULL, 0)", settled)
        db.commit()
        return len(settled)

    def replace_month(symbol: str, month: str, rows: list[tuple]) -> None:
        lo, hi = rd.month_bounds_ms(month)
        db.execute("DELETE FROM funding_rates WHERE symbol = ? AND funding_time >= ? AND funding_time < ?",
                   (symbol, lo, hi))
        db.executemany("INSERT OR REPLACE INTO funding_rates VALUES (?, ?, ?)",
                       [r for r in rows if lo <= r[1] < hi])

    # 1. funding: monthly files up to the last full month
    need = rd.funding_months(members)
    jobs = {monthly_file_url("fundingRate", s, m): (s, m) for s, ms in need.items() for m in ms
            if m <= last_full_month and ("fundingRate", s, m) not in have}

    def save_funding(key, body):
        rows = parse_funding_rates(body, key[0])
        replace_month(key[0], key[1], rows)
        db.execute("INSERT OR REPLACE INTO files VALUES ('fundingRate', ?, ?, ?, ?)",
                   (key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows)))
        db.commit()

    step = download(jobs, args.workers, save_funding, "funding monthly")
    report["steps"]["funding_monthly"] = {"files": len(jobs), "settled_missing": settle("fundingRate", step["missing"]),
                                          "missing": len(step["missing"]), "errors": step["errors"][:50]}

    # 2. funding: months without a published monthly file, from REST (re-fetched every run)
    files = db.execute("SELECT kind, symbol, period, sha256 FROM files").fetchall()
    rest = rd.rest_funding_months(
        need, stored={(s, p) for k, s, p, h in files if k == "fundingRate" and h is not None},
        missing_monthly={(s, p) for k, s, p, h in files if k == "fundingRate" and h is None},
        tried_rest={(s, p) for k, s, p, h in files if k == "fundingRate_rest"}, last_full_month=last_full_month)

    def fetch_rest(key):
        lo, hi = rd.month_bounds_ms(key[1])
        status, body = http_get(f"{FAPI}/fapi/v1/fundingRate?symbol={key[0]}&startTime={lo}&endTime={hi - 1}"
                                f"&limit=1000")
        return key, status, body

    errors = []
    with ThreadPoolExecutor(max_workers=REST_WORKERS) as pool:
        for key, status, body in pool.map(fetch_rest, rest):
            if status == 400 and key[1] < last_full_month:  # a settled month of a delisted contract: not again
                db.execute("INSERT OR REPLACE INTO files VALUES ('fundingRate_rest', ?, ?, NULL, 0)", key)
                db.commit()
                continue
            if status != 200:
                errors.append([*key, f"HTTP {status}"])
                continue
            rows = rd.parse_rest_funding(body, key[0])
            replace_month(key[0], key[1], rows)
            db.execute("INSERT OR REPLACE INTO files VALUES ('fundingRate_rest', ?, ?, ?, ?)",
                       (key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows)))
            db.commit()
    report["steps"]["funding_rest"] = {"symbol_months": len(rest), "errors": errors[:50]}

    # 3. metrics: member days inside the window
    start, end = date.fromisoformat(args.metrics_from), today - timedelta(days=1)
    have_m = {(s, p) for k, s, p in have if k == "metrics"}
    jobs = {file_url("metrics", s, date.fromisoformat(d)): (s, d)
            for s, d in rd.metrics_days(members, start=start, end=end, have=have_m)}

    def save_metrics(key, body):
        rows = parse_metrics(body, key[0])
        row = rd.aggregate_metrics_day(rows, key[1])
        if row is not None:
            db.execute("INSERT OR REPLACE INTO metrics_1d VALUES (?, ?, ?, ?, ?, ?, ?, ?)", row)
        db.execute("INSERT OR REPLACE INTO files VALUES ('metrics', ?, ?, ?, ?)",
                   (key[0], key[1], hashlib.sha256(body).hexdigest(), len(rows)))
        db.commit()

    step = download(jobs, args.workers, save_metrics, "metrics daily")
    report["steps"]["metrics"] = {"window": [start.isoformat(), end.isoformat()], "files": len(jobs),
                                  "settled_missing": settle("metrics", step["missing"]),
                                  "missing": len(step["missing"]), "errors": step["errors"][:50]}

    # 4. coverage of what the members need
    member_months = {(s, m) for m, syms in members.items() for s in syms}
    funded = {(s, datetime.fromtimestamp(t / 1000, timezone.utc).strftime("%Y-%m"))
              for s, t in db.execute("SELECT symbol, funding_time FROM funding_rates")}
    window_days = set(rd.metrics_days(members, start=start, end=end, have=set()))
    with_metrics = {(s, d) for s, d in db.execute("SELECT symbol, day FROM metrics_1d WHERE oi_value_close IS NOT NULL")}
    report["coverage"] = {
        "member_months": len(member_months), "member_months_with_funding": len(member_months & funded),
        "member_days_in_window": len(window_days), "member_days_with_open_interest": len(window_days & with_metrics)}
    report["finished_utc"] = datetime.now(timezone.utc).isoformat()
    (out / "derivatives_integrity.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["coverage"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
