from __future__ import annotations

import argparse
import json

from sigforge.application.universe_helpers import universe_service_for
from sigforge.cli.analysis import analysis_app


def cmd_universe_list(args: argparse.Namespace) -> int:
    app = analysis_app()
    svc = universe_service_for(app)
    mode = args.mode or app.settings.universe.mode
    result = svc.list_symbols(
        search=args.search or "",
        limit=args.limit,
        offset=args.offset,
        mode=mode,
    )
    if args.json:
        print(json.dumps(result.model_dump(), ensure_ascii=False, indent=2))
    else:
        for sym in result.symbols:
            print(sym)
        if result.total > len(result.symbols):
            print(f"# showing {len(result.symbols)}/{result.total} (mode={result.mode})", file=__import__("sys").stderr)
    return 0


def cmd_universe_refresh(args: argparse.Namespace) -> int:
    app = analysis_app()
    svc = universe_service_for(app)
    if args.no_tickers:
        symbols = svc.refresh(fetch_tickers=False)
    else:
        symbols = svc.refresh()
    u = app.settings.universe
    print(f"refreshed {len(symbols)} symbols ({u.exchange} {u.market_type})")
    if args.json:
        print(json.dumps(symbols[: args.limit], ensure_ascii=False))
    return 0


def cmd_universe_stats(args: argparse.Namespace) -> int:
    app = analysis_app()
    svc = universe_service_for(app)
    stats = svc.stats()
    if args.json:
        print(json.dumps(stats.model_dump(), ensure_ascii=False, indent=2))
    else:
        print(f"exchange:      {stats.exchange}")
        print(f"market_type:   {stats.market_type}")
        print(f"quote:         {stats.quote}")
        print(f"mode:          {stats.mode}")
        print(f"markets raw:   {stats.total_markets}")
        print(f"after filters: {stats.after_filters}")
        print(f"volume range:  {stats.min_volume_24h_usdt:.0f} — {stats.max_volume_24h_usdt:.0f} USDT")
        print(f"cached_at:     {stats.cached_at or '—'}")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    uni = sub.add_parser("universe", help="交易所全币种 universe：list / refresh / stats")
    uni_sub = uni.add_subparsers(dest="universe_command", required=True)

    lst = uni_sub.add_parser("list", help="列出 universe / watchlist 币种")
    lst.add_argument("--search", default="", help="符号过滤")
    lst.add_argument("--limit", type=int, default=50)
    lst.add_argument("--offset", type=int, default=0)
    lst.add_argument("--mode", choices=["single", "universe", "watchlist"], default=None)
    lst.add_argument("--json", action="store_true")

    ref = uni_sub.add_parser("refresh", help="从交易所刷新 markets 并应用过滤器")
    ref.add_argument("--no-tickers", action="store_true", help="跳过 24h 成交量拉取")
    ref.add_argument("--limit", type=int, default=20, help="--json 时最多打印条数")
    ref.add_argument("--json", action="store_true")

    st = uni_sub.add_parser("stats", help="universe 统计")
    st.add_argument("--json", action="store_true")


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command != "universe":
        return None
    cmd = args.universe_command
    if cmd == "list":
        return cmd_universe_list(args)
    if cmd == "refresh":
        return cmd_universe_refresh(args)
    if cmd == "stats":
        return cmd_universe_stats(args)
    return 1
