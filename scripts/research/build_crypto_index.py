"""Build the crypto 20 index contract from Binance public data (symbol standard, CHG-2026-11-013).

Writes:
- ``<data>/universe/binance_index20_v1.json``: rule, monthly membership history, fingerprint;
- ``<data>/research/crypto_index/daily_bars.db``: daily spot bars (close, quote volume) of
  every candidate, also the input of the index panels (``build_index_panels.py``);
- ``<data>/research/crypto_index/status.json``.

Candidates: for each month, the 45 eligible USDT spot pairs with the largest quote volume
over the three previous months (``data/research/pit_universe/monthly_quote_volume.json``,
refreshed here for months it lacks). Only candidates get daily bars; the rule itself
(``layer0_universe.crypto_index``) decides membership from the daily bars. Pairs Binance
has removed from ``exchangeInfo`` entirely cannot be seen (known limitation, recorded in
the contract).

Usage:
    python scripts/research/build_crypto_index.py [--data-dir data] [--start 2023-01]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.core.config.proxy import apply_data_proxy
from sigforge.core.config.settings import load_sigforge_settings
from sigforge.layer0_universe.crypto_index import (
    CONTRACT_RELPATH,
    IndexRule,
    build_index_history,
    perp_spot_symbol,
    write_index_contract,
)
from sigforge.layer0_universe.pit_membership import eligible_symbol

SPOT = "https://api.binance.com/api/v3"
FAPI = "https://fapi.binance.com/fapi/v1"
CANDIDATES_PER_MONTH = 45
HISTORY_START = date(2022, 6, 1)  # bars before the first month: 90-day lookback (seasoning uses the listing day)
DAY_MS = 86_400_000


def _get(url: str):
    for attempt in range(6):
        try:
            with urllib.request.urlopen(url, timeout=30) as resp:
                return json.loads(resp.read())
        except Exception:  # noqa: BLE001 - flaky proxy; give up after six tries
            if attempt == 5:
                raise
            time.sleep(2 + 3 * attempt)


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def _day(ms: int) -> str:
    return datetime.fromtimestamp(ms / 1000, tz=timezone.utc).date().isoformat()


def _months(start: str, end: str) -> list[str]:
    out, y, m = [], int(start[:4]), int(start[5:7])
    while f"{y}-{m:02d}" <= end:
        out.append(f"{y}-{m:02d}")
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    return out


def _prev(month: str, k: int) -> list[str]:
    y, m = int(month[:4]), int(month[5:7])
    out = []
    for _ in range(k):
        y, m = (y - 1, 12) if m == 1 else (y, m - 1)
        out.append(f"{y}-{m:02d}")
    return out


def _fetch_monthly(symbol: str, since_month: str) -> dict[str, float]:
    since = _ms(date(int(since_month[:4]), int(since_month[5:7]), 1))
    rows = _get(f"{SPOT}/klines?symbol={urllib.parse.quote(symbol)}&interval=1M&startTime={since}&limit=100") or []
    time.sleep(0.05)
    return {_day(r[0])[:7]: float(r[7]) for r in rows}


def refresh_monthly_volume(cache: Path, symbols: list[str], months: list[str], *,
                           fetch=_fetch_monthly) -> dict[str, dict[str, float]]:
    """Monthly quote volume per symbol, fetched incrementally (resumable cache + checked marker).

    A symbol is fetched in full once (from 2022-01), then only when the month before the
    latest index month has not been checked yet, so a daily run makes no requests within
    a month and one request per symbol after a month rollover.
    """
    volumes = json.loads(cache.read_text(encoding="utf-8")) if cache.exists() else {}
    marker_path = cache.with_suffix(".checked.json")
    checked = json.loads(marker_path.read_text(encoding="utf-8")) if marker_path.exists() else {}
    need = _prev(months[-1], 1)[0]
    for sym in symbols:
        if checked.get(sym) == need:
            continue
        since = "2022-01" if sym not in checked else _prev(need, 3)[-1]
        volumes.setdefault(sym, {}).update(fetch(sym, since))
        checked[sym] = need
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps(volumes), encoding="utf-8")
    marker_path.write_text(json.dumps(checked), encoding="utf-8")
    return volumes


def candidates(volumes: dict[str, dict[str, float]], months: list[str]) -> list[str]:
    chosen: set[str] = set()
    for month in months:
        prior = _prev(month, 3)
        score = {s: sum(v.get(p, 0.0) for p in prior) for s, v in volumes.items() if eligible_symbol(s)}
        chosen.update(sorted((s for s in score if score[s] > 0), key=lambda s: -score[s])[:CANDIDATES_PER_MONTH])
    return sorted(chosen)


def fetch_daily_bars(db: Path, symbols: list[str], end: date) -> dict[str, str]:
    """Daily bars into sqlite (resumable); returns symbol -> listing day (first spot bar)."""
    db.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db)
    conn.execute("CREATE TABLE IF NOT EXISTS daily_bars (symbol TEXT, day TEXT, close REAL, quote_volume REAL, "
                 "PRIMARY KEY (symbol, day))")
    conn.execute("CREATE TABLE IF NOT EXISTS listing (symbol TEXT PRIMARY KEY, first_day TEXT)")
    listing = dict(conn.execute("SELECT symbol, first_day FROM listing"))
    end_ms = _ms(end)
    for sym in symbols:
        if sym not in listing:
            first = _get(f"{SPOT}/klines?symbol={urllib.parse.quote(sym)}&interval=1d&startTime=0&limit=1") or []
            if not first:
                continue
            listing[sym] = _day(first[0][0])
            conn.execute("INSERT OR REPLACE INTO listing VALUES (?, ?)", (sym, listing[sym]))
        last = conn.execute("SELECT MAX(day) FROM daily_bars WHERE symbol = ?", (sym,)).fetchone()[0]
        start = max(_ms(HISTORY_START), _ms(date.fromisoformat(listing[sym])),
                    _ms(date.fromisoformat(last)) + DAY_MS if last else 0)
        while start < end_ms:
            rows = _get(f"{SPOT}/klines?symbol={urllib.parse.quote(sym)}&interval=1d&startTime={start}"
                        f"&endTime={end_ms - 1}&limit=1000") or []
            rows = [r for r in rows if r[6] < end_ms]  # closed bars only
            if not rows:
                break
            conn.executemany("INSERT OR REPLACE INTO daily_bars VALUES (?, ?, ?, ?)",
                             [(sym, _day(r[0]), float(r[4]), float(r[7])) for r in rows])
            start = rows[-1][0] + DAY_MS
            time.sleep(0.05)
        conn.commit()
    conn.close()
    return listing


def load_daily(db: Path, symbols: list[str]) -> tuple[dict[str, dict[str, float]], dict[str, dict[str, float]]]:
    """(symbol -> day -> quote volume, symbol -> day -> close)."""
    volume: dict[str, dict[str, float]] = {s: {} for s in symbols}
    close: dict[str, dict[str, float]] = {s: {} for s in symbols}
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for sym, day, c, qv in conn.execute("SELECT symbol, day, close, quote_volume FROM daily_bars"):
            if sym in volume:
                volume[sym][day] = qv
                close[sym][day] = c
    return volume, close


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--start", default="2023-01")
    args = parser.parse_args(argv)
    data = Path(args.data_dir)
    apply_data_proxy(load_sigforge_settings("config"))
    now = datetime.now(timezone.utc)
    months = _months(args.start, now.strftime("%Y-%m"))

    spot_info = _get(f"{SPOT}/exchangeInfo")["symbols"]
    spot = sorted(s["symbol"] for s in spot_info if s.get("quoteAsset") == "USDT" and eligible_symbol(s["symbol"]))
    spot_set = {s["symbol"] for s in spot_info if s.get("quoteAsset") == "USDT"}
    perp_info = _get(f"{FAPI}/exchangeInfo")["symbols"]
    perp_onboard: dict[str, str | None] = {}
    perp_symbols: dict[str, str] = {}
    for s in perp_info:
        if s.get("contractType") == "PERPETUAL" and s.get("quoteAsset") == "USDT":
            key = perp_spot_symbol(s["symbol"], spot_set)
            if key is None:  # perpetual without a spot pair
                continue
            day = _day(int(s["onboardDate"]))
            if not perp_onboard.get(key) or day < perp_onboard[key]:
                perp_onboard[key] = day
                perp_symbols[key] = s["symbol"]

    volumes = refresh_monthly_volume(data / "research" / "pit_universe" / "monthly_quote_volume.json", spot, months)
    cands = candidates(volumes, months)
    db = data / "research" / "crypto_index" / "daily_bars.db"
    listing = fetch_daily_bars(db, cands, now.date())
    daily, closes = load_daily(db, cands)
    rule = IndexRule()
    history = build_index_history(months, daily, listing, perp_onboard, rule=rule, daily_close=closes)
    limitations = [
        "pairs removed from Binance exchangeInfo entirely are invisible (spot and USDT-M perpetual)",
        "perpetual availability uses the onboardDate of perpetuals listed today; a perpetual delisted earlier "
        "makes its coin ineligible for the months before",
        f"candidates per month: top {CANDIDATES_PER_MONTH} by quote volume over the three previous months",
    ]
    out = data / CONTRACT_RELPATH
    body = write_index_contract(out, history, rule, generated_at=now.isoformat(), limitations=limitations,
                                perp_symbols={s: p for s, p in perp_symbols.items() if s != p},
                                sources={"spot": f"{SPOT}/exchangeInfo + klines 1d/1M", "perp": f"{FAPI}/exchangeInfo",
                                         "candidates": len(cands), "daily_bars": db.as_posix()})
    status = {"finished_utc": now.isoformat(), "errors": [], "months": len(history),
              "latest": history[-1].month if history else None,
              "underfilled": [m.month for m in history if m.flags], "fingerprint": body["fingerprint"]}
    (data / "research" / "crypto_index").mkdir(parents=True, exist_ok=True)
    (data / "research" / "crypto_index" / "status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    latest = history[-1]
    print(json.dumps({**status, "latest_core": latest.core, "latest_members": latest.members}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
