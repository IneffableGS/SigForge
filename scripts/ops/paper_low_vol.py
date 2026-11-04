"""Run the H-LOWVOL-1W book on the paper account once a day (route A, paper; owner 2026-11-04).

Paper evidence only: fills are simulated on the recorded USD-M per-second quotes
(``application.quote_paper_account``); nothing reaches a venue. Each run:

1. settles orders still open (fills use the quotes recorded right after each decision);
2. on a Monday (UTC), or when no book exists, re-forms the book: ``low_vol_book.target_legs``
   from the daily closes before today, sized by ``book_notionals`` (120 USDT, gross 2x, no BTC,
   exchange minimums), and submits market orders for the differences of at least 5 USDT
   (a position leaving the book is closed in full);
3. marks the account to the latest quotes and writes ``status.json`` (read by the daily report)
   and one line of ``equity.ndjson``.

Usage:
    python scripts/ops/paper_low_vol.py [--data-dir data] [--force-rebalance]
"""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from sigforge.application.low_vol_book import BOOK, book_notionals, target_legs
from sigforge.application.quote_paper_account import QuotePaperAccount, stream_store_quotes

STATE = Path("research") / "paper_low_vol"
MIN_ORDER_USDT = 5.0
QUOTE_LOOKBACK_S = 300


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def members_and_perp(data_dir: Path, now: datetime) -> tuple[list[str], dict[str, str]]:
    from sigforge.layer0_universe.crypto_index import CONTRACT_RELPATH, load_index_contract, month_view

    contract = load_index_contract(data_dir / CONTRACT_RELPATH)
    members = list(month_view(contract, now).members)
    return members, {s: contract.perp_symbols.get(s, s) for s in members}


def load_closes(data_dir: Path) -> dict[str, dict[str, float]]:
    out: dict[str, dict[str, float]] = {}
    db = data_dir / "research" / "crypto_index" / "daily_bars.db"
    with sqlite3.connect(f"file:{db.as_posix()}?mode=ro", uri=True) as conn:
        for sym, day, close in conn.execute("SELECT symbol, day, close FROM daily_bars"):
            if close:
                out.setdefault(sym, {})[f"{day}T00:00:00+00:00"] = float(close)
    return out


def fetch_min_notional() -> dict[str, float]:
    try:
        with urllib.request.urlopen("https://fapi.binance.com/fapi/v1/exchangeInfo", timeout=20) as resp:
            info = json.loads(resp.read())
    except Exception:  # noqa: BLE001 - the default minimum then applies
        return {}
    return {s["symbol"]: float(f.get("notional", 0)) for s in info.get("symbols", [])
            for f in s.get("filters", []) if f.get("filterType") == "MIN_NOTIONAL"}


def latest_mid(quotes: Callable, symbol: str, now_s: int) -> float | None:
    rows = quotes(symbol, now_s - QUOTE_LOOKBACK_S, now_s)
    if not rows:
        return None
    q = rows[-1]
    return (q.bid + q.ask) / 2 if q.bid and q.ask else None


def run(data_dir: Path, *, now: datetime, quotes: Callable, members: list[str], perp: dict[str, str],
        closes: dict[str, dict[str, float]], min_notional: dict[str, float], force: bool = False) -> dict[str, Any]:
    state = data_dir / STATE
    state.mkdir(parents=True, exist_ok=True)
    now_s = int(now.timestamp())
    account = QuotePaperAccount(state / "paper.db", quotes)
    settled = account.settle(now_s)
    book_path = state / "book.json"
    book = json.loads(book_path.read_text(encoding="utf-8")) if book_path.exists() else None
    today = now.date().isoformat()
    missing: list[str] = []
    orders: list[dict[str, Any]] = []
    if force or book is None or (now.weekday() == 0 and book.get("formed_on") != today):
        legs = target_legs(members, closes, now.date())
        targets = {perp.get(s, s): n for s, n in book_notionals(legs, BOOK, min_notional={
            s: min_notional.get(perp.get(s, s), BOOK.default_min_notional_usdt) for s in members}).items()}
        positions = account.positions()
        for sym in sorted(set(targets) | {s for s, p in positions.items() if abs(p.qty) > 0}):
            mid = latest_mid(quotes, sym, now_s)
            if mid is None:
                missing.append(sym)
                continue
            current = positions[sym].qty if sym in positions else 0.0
            target_qty = targets.get(sym, 0.0) / mid
            delta = target_qty - current
            closing = sym not in targets
            if abs(delta) * mid < MIN_ORDER_USDT and not (closing and abs(current) > 0):
                continue
            side = "buy" if delta > 0 else "sell"
            order_id = account.submit_market(sym, side, abs(delta), decision_ts_s=now_s, client_ref=f"lowvol:{today}")
            orders.append({"order_id": order_id, "symbol": sym, "side": side, "qty": abs(delta),
                           "notional_usdt": abs(delta) * mid})
        book = {"formed_on": today, "formed_at": now.isoformat(), "targets_usdt": targets, "missing_quotes": missing,
                "spec": {"equity_usdt": BOOK.equity_usdt, "gross_leverage": BOOK.gross_leverage,
                         "excluded": list(BOOK.excluded)}}
        book_path.write_text(json.dumps(book, indent=2), encoding="utf-8")
    pnl, rows = 0.0, []
    for sym, p in account.positions().items():
        mid = latest_mid(quotes, sym, now_s)
        unrealized = p.qty * (mid - p.avg_entry) if (mid is not None and p.avg_entry is not None) else 0.0
        pnl += p.realized_pnl - p.fees + unrealized
        if abs(p.qty) > 0:
            rows.append({"symbol": sym, "qty": p.qty, "side": "long" if p.qty > 0 else "short",
                         "notional_usdt": abs(p.qty) * (mid or p.avg_entry or 0.0)})
    status = {"at": now.isoformat(), "rule": "H-LOWVOL-1W", "start_equity_usdt": BOOK.equity_usdt,
              "equity_usdt": BOOK.equity_usdt + pnl, "pnl_usdt": pnl, "positions": rows,
              "last_rebalance": book.get("formed_on") if book else None, "orders_submitted": orders,
              "fills_settled": len(settled), "missing_quotes": missing,
              "authority": "PAPER_EVIDENCE_ONLY"}
    (state / "status.json").write_text(json.dumps(status, indent=2), encoding="utf-8")
    with (state / "equity.ndjson").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"at": status["at"], "equity_usdt": status["equity_usdt"]}) + "\n")
    return status


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", default="data")
    parser.add_argument("--force-rebalance", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    from sigforge.layer1_data.stream_accumulation import MarketStreamStore

    data, now = Path(args.data_dir), utcnow()
    members, perp = members_and_perp(data, now)
    quotes = stream_store_quotes(MarketStreamStore(data / "market_streams" / "stream_1s.db"))
    status = run(data, now=now, quotes=quotes, members=members, perp=perp, closes=load_closes(data),
                 min_notional=fetch_min_notional(), force=args.force_rebalance)
    print(json.dumps({k: status[k] for k in ("at", "equity_usdt", "pnl_usdt", "last_rebalance", "missing_quotes")}
                     | {"positions": len(status["positions"]), "orders": len(status["orders_submitted"])},
                     ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
