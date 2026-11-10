"""Account event stream (成交事件流; HG-EXEC-INFRA-1105 step 1a), read-only.

Subcommands (``--env demo``, or ``--env mainnet --confirm-live``):

- ``run``       long-running: user data stream -> journal; every (re)connect first backfills the gap
                from REST. Single instance per environment (scheduled every 5 minutes + at logon).
- ``backfill``  one REST backfill of [``--since``, now].
- ``check``     reconcile the journal with REST fills over [``--since``, now]; prints the result and
                exits 1 when they differ.
- ``fees``      the account's maker / taker commission rates for ``--symbols`` (decision 5), written to
                ``commission_rates.json``.
- ``markouts``  the real-fill markout diagnostic of the journal's fills since ``--since`` (step 1c,
                ``application/fill_markout.py``) on the mainnet per-second quotes, written to ``markouts.json``.
                Demo fills are reported as ``REFERENCE_VENUE_MISMATCH``: Demo Trading has its own book.
                Offline: no venue call.

Watched symbols: the crypto 20 index members in force (perpetual symbols), the symbols already in
the journal and ``--symbols``. Places no order; the only non-GET calls are the listen-key session.

State: ``<data>/account_events/<env>/`` (``account_events.db``, ``status.json``, ``commission_rates.json``).
"""
from __future__ import annotations

import argparse
import asyncio
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from sigforge.application import account_event_stream as aes
from sigforge.application.binance_funding_income import BinanceCredentials, BinanceIncomeError

DEFAULT_FEE_SYMBOLS = ("BTCUSDT", "ETHUSDT", "SOLUSDT", "BTCUSDC", "ETHUSDC", "SOLUSDC")
DEFAULT_LOOKBACK = timedelta(days=7)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def state_dir(data: Path, env: str) -> Path:
    return data / "account_events" / env


def journal_for(data: Path, env: str) -> aes.AccountEventJournal:
    return aes.AccountEventJournal(state_dir(data, env) / "account_events.db")


def make_client(env: str, *, confirm_live: bool) -> aes.AccountEventClient:
    from sigforge.core.config.binance_env import (
        BinanceEnvironment,
        BinanceEnvironmentProfile,
        validate_environment_consistency,
    )
    from sigforge.core.secrets.provider import BinanceCredentialProvider

    environment = BinanceEnvironment(env)
    profile = BinanceEnvironmentProfile.for_environment(environment)
    cred = BinanceCredentialProvider().get_credentials(environment)
    validate_environment_consistency(environment, endpoint=profile.endpoint, credential_source=cred.source,
                                     confirm_live=confirm_live)
    return aes.AccountEventClient(
        credentials=BinanceCredentials(api_key=cred.api_key, api_secret=cred.api_secret, environment=env,
                                       source=cred.source),
        base_url=profile.endpoint)


def watch_symbols(data: Path, journal: aes.AccountEventJournal, extra: list[str]) -> set[str]:
    from sigforge.layer0_universe.crypto_index import IndexContractError, current_symbols

    try:
        index = set(current_symbols(data, part="members", perp=True, now=utcnow()))
    except IndexContractError:
        index = set()  # without the contract the journal's own symbols are still watched
    return index | journal.symbols() | set(extra)


def _ms(dt: datetime) -> int:
    return int(dt.timestamp() * 1000)


def _since(args) -> datetime:
    if not args.since:
        return utcnow() - DEFAULT_LOOKBACK
    since = datetime.fromisoformat(args.since)
    return since if since.tzinfo else since.replace(tzinfo=timezone.utc)


def cmd_backfill(args, data: Path) -> int:
    client = make_client(args.env, confirm_live=args.confirm_live)
    journal = journal_for(data, args.env)
    now = utcnow()
    result = aes.backfill(client, journal, watch_symbols(data, journal, args.symbols), start_ms=_ms(_since(args)),
                          end_ms=_ms(now), received_at=now.isoformat())
    print(json.dumps(result | {"fills_by_source": journal.fill_counts_by_source()}))
    return 0


def cmd_check(args, data: Path) -> int:
    client = make_client(args.env, confirm_live=args.confirm_live)
    journal = journal_for(data, args.env)
    start, end = _ms(_since(args)), _ms(utcnow())
    fills, windows = aes.venue_fills(client, watch_symbols(data, journal, args.symbols), start_ms=start, end_ms=end)
    result = aes.reconcile(journal, fills, start_ms=start, end_ms=end)
    print(json.dumps({**result, "windows": windows, "start_ms": start, "end_ms": end}))
    return 0 if not result["missing"] and not result["unexpected"] else 1


def cmd_fees(args, data: Path) -> int:
    client = make_client(args.env, confirm_live=args.confirm_live)
    rates: list[dict[str, Any]] = []
    for symbol in args.symbols or DEFAULT_FEE_SYMBOLS:
        try:
            row = client.fetch_commission_rate(symbol)
            rates.append({"symbol": symbol, "makerCommissionRate": row["makerCommissionRate"],
                          "takerCommissionRate": row["takerCommissionRate"]})
        except BinanceIncomeError as exc:  # e.g. a symbol the venue does not list: recorded, not guessed
            rates.append({"symbol": symbol, "error": str(exc)})
    credentials = getattr(client, "_credentials", None)
    body = {"at": utcnow().isoformat(), "env": args.env,
            "api_key_fingerprint": credentials.fingerprint if credentials else None, "rates": rates}
    sd = state_dir(data, args.env)
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "commission_rates.json").write_text(json.dumps(body, indent=2), encoding="utf-8")
    print(json.dumps(body, indent=2))
    return 0 if all("error" not in r for r in rates) else 1


def cmd_markouts(args, data: Path) -> int:
    from sigforge.application import fill_markout as fm
    from sigforge.application.quote_paper_account import stream_store_quotes
    from sigforge.layer1_data.stream_accumulation import MarketStreamStore

    stream_db = data / "market_streams" / "stream_1s.db"
    if not stream_db.exists():
        # The per-second quote collector was retired on 2026-11-10 (CHG-2026-11-061): without its store there is
        # no arrival quote, so no markout is measured (and opening the store would create an empty one).
        print(f"MARKOUT_QUOTES_UNAVAILABLE: no per-second quote store at {stream_db}")
        return 3
    quotes = stream_store_quotes(MarketStreamStore(stream_db))
    since_ms = _ms(_since(args))
    fills = [f for f in journal_for(data, args.env).fills() if f.trade_ms >= since_ms]
    rows = [fm.measure_fill(f, quotes, fill_venue=args.env) for f in fills]
    report = {"at": utcnow().isoformat(), "fill_venue": args.env,
              "reference": {"venue": fm.REFERENCE_VENUE, "source": "market_streams/stream_1s.db",
                            "max_quote_age_s": fm.MAX_QUOTE_AGE_S, "horizons_s": list(fm.HORIZONS_S)},
              "summary": fm.summarize(rows), "fills": rows}
    sd = state_dir(data, args.env)
    sd.mkdir(parents=True, exist_ok=True)
    (sd / "markouts.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))
    return 0


def cmd_run(args, data: Path) -> int:
    from sigforge.runtime.single_instance import SingleInstanceLock

    sd = state_dir(data, args.env)
    sd.mkdir(parents=True, exist_ok=True)
    lock = SingleInstanceLock(sd, runtime=f"account_events_{args.env}")
    if not lock.acquire():
        print(f"account event stream ({args.env}) already running")
        return 0
    try:
        client = make_client(args.env, confirm_live=args.confirm_live)
        journal = journal_for(data, args.env)
        stream = aes.AccountEventStream(client=client, journal=journal, environment=args.env,
                                        symbols=lambda: watch_symbols(data, journal, args.symbols), state_dir=sd,
                                        start_ms=_ms(_since(args)))
        asyncio.run(stream.run())
        return 0
    finally:
        lock.release()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("command", choices=["run", "backfill", "check", "fees", "markouts"])
    parser.add_argument("--env", required=True, choices=["demo", "mainnet"])
    parser.add_argument("--confirm-live", action="store_true")
    parser.add_argument("--since", help="ISO date or time (UTC); default 7 days ago")
    parser.add_argument("--symbols", nargs="*", default=[])
    parser.add_argument("--data-dir", default="data")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    data = Path(args.data_dir)
    commands = {"run": cmd_run, "backfill": cmd_backfill, "check": cmd_check, "fees": cmd_fees,
                "markouts": cmd_markouts}
    return commands[args.command](args, data)


if __name__ == "__main__":
    raise SystemExit(main())
