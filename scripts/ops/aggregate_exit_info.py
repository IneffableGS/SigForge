"""Daily aggregates of liquidations and taker flow for H-EXITINFO-1 (CHG-2026-11-052). Data only.

Reads, read-only, ``<data>/market_streams/liquidations.db``, ``liquidations_bybit.db`` and ``stream_1s.db`` and
upserts one row per contract and complete UTC day into ``<data>/research/exit_info/daily.db``
(``layer1_data/exit_info``). Days already stored are skipped except the last two, recomputed for late rows; the
current day is never written. The preregistration (``docs/research/2026-11-06-h-exitinfo-preregistration.md``)
reads only the days after its lock.

Usage:
    python scripts/ops/aggregate_exit_info.py [--data-dir data]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from contextlib import closing
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from sigforge.layer1_data import exit_info as ei

STREAMS = Path("market_streams")
OUT = Path("research") / "exit_info" / "daily.db"


def _ro(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)


def _ms(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, tzinfo=timezone.utc).timestamp() * 1000)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--data-dir", default="data")
    args = ap.parse_args(argv)
    data = Path(args.data_dir)
    today = datetime.now(timezone.utc).date()
    out = data / OUT
    out.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(out)) as db:
        db.execute("CREATE TABLE IF NOT EXISTS daily (symbol TEXT, day TEXT, short_liq_usd REAL, long_liq_usd REAL, "
                   "liq_events INTEGER, bybit_buy_usd REAL, bybit_sell_usd REAL, bybit_events INTEGER, "
                   "taker_buy_usd REAL, taker_sell_usd REAL, seconds INTEGER, PRIMARY KEY (symbol, day))")
        done = {r[0] for r in db.execute("SELECT DISTINCT day FROM daily")}
        stream_db = data / STREAMS / "stream_1s.db"
        with closing(_ro(stream_db)) as conn:
            lo = conn.execute("SELECT MIN(ts_s) FROM stream_1s").fetchone()[0]
        first = datetime.fromtimestamp(lo, tz=timezone.utc).date() if lo else today
        days = [first + timedelta(days=k) for k in range((today - first).days)]
        todo = [d for d in days if d.isoformat() not in done or d >= today - timedelta(days=2)]
        written = 0
        for d in todo:
            a, b = _ms(d), _ms(d + timedelta(days=1))
            with closing(_ro(data / STREAMS / "liquidations.db")) as conn:
                liq = ei.liquidation_days(conn.execute(
                    "SELECT symbol, side, notional_usd, event_ts_ms FROM liquidation_events "
                    "WHERE event_ts_ms >= ? AND event_ts_ms < ?", (a, b)))
            bybit_path = data / STREAMS / "liquidations_bybit.db"
            bybit = {}
            if bybit_path.exists():
                with closing(_ro(bybit_path)) as conn:
                    bybit = ei.bybit_days(conn.execute(
                        "SELECT symbol, side, notional_usd, event_ts_ms FROM liquidation_events "
                        "WHERE event_ts_ms >= ? AND event_ts_ms < ?", (a, b)))
            with closing(_ro(stream_db)) as conn:
                taker = ei.taker_days(conn.execute(
                    "SELECT symbol, ts_s, bid, bid_qty, ask, ask_qty, buy_qty, sell_qty FROM stream_1s "
                    "WHERE ts_s >= ? AND ts_s < ?", (a // 1000, b // 1000)))
            rows = ei.day_rows(liq, bybit, taker, before=today.isoformat())
            db.executemany(f"INSERT OR REPLACE INTO daily ({', '.join(ei.COLUMNS)}) VALUES "
                           f"({', '.join('?' * len(ei.COLUMNS))})", [tuple(r[c] for c in ei.COLUMNS) for r in rows])
            db.commit()
            written += len(rows)
        n_days = db.execute("SELECT COUNT(DISTINCT day) FROM daily").fetchone()[0]
    print(json.dumps({"days_processed": [d.isoformat() for d in todo], "rows_written": written, "days_stored": n_days}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
