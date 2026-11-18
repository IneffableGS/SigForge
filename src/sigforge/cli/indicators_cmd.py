"""CLI subcommands for TradingView technical indicators and exploratory intraday backtests."""
from __future__ import annotations

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sigforge.indicators import DAY_MS, catalog_view, compute_bundle, resample_ohlcv
from sigforge.layer7_evolution.research.intraday_backtest import (
    AccountRiskConfig,
    InstrumentSpec,
    load_minute_klines_db,
    load_ohlcv_csv,
    run_backtest,
)
from sigforge.layer7_evolution.research.intraday_strategies import STRATEGY_METADATA, build_strategy


def _day_to_ms(day: str, end_of_day: bool = False) -> int:
    dt = datetime.fromisoformat(day).replace(tzinfo=timezone.utc)
    ms = int(dt.timestamp() * 1000)
    return ms + DAY_MS - 1 if end_of_day else ms


def cmd_indicators_list(args: argparse.Namespace) -> int:
    view = catalog_view()
    items = view["indicators"]
    if args.category:
        items = [it for it in items if it["category"] == args.category]
    if args.json:
        print(json.dumps({**view, "indicators": items, "count": len(items)}, ensure_ascii=False, indent=2))
        return 0
    for it in items:
        p_txt = ", ".join(f"{p['name']}={p['default']}" for p in it["params"])
        print(f"{it['id']:16s} | {it['category']:15s} | {it['tv_name']:28s} | {p_txt}")
    return 0


def cmd_indicators_compute(args: argparse.Namespace) -> int:
    params = json.loads(args.params) if args.params else {}
    if args.csv:
        series = load_ohlcv_csv(args.csv, timeframe_minutes=args.timeframe)
        sym = Path(args.csv).stem
    else:
        sym = str(args.symbol or "BTCUSDT").upper()
        raw = load_minute_klines_db(args.data_dir, sym)
        res = raw if args.timeframe == 1 else resample_ohlcv(raw, args.timeframe)
        series = res.slice(max(0, len(res) - args.limit), len(res))
    bundle = compute_bundle(series, [{"name": args.name, "params": params}])
    payload = {"symbol": sym, "timeframe_minutes": series.timeframe_minutes, "bars": len(series), **bundle[0]}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    print(f"[{sym} {series.timeframe_minutes}m, {len(series)} bars] {payload['id']} ({payload['tv_name']}):")
    print("latest:", json.dumps(payload["latest"], ensure_ascii=False))
    return 0


def cmd_intraday_backtest(args: argparse.Namespace) -> int:
    params: dict[str, Any] = json.loads(args.params) if args.params else {}
    params.setdefault("exec_timeframe_minutes", args.timeframe)
    if args.div_timeframe is not None:
        params["divergence_timeframe_minutes"] = args.div_timeframe
    if args.tp1_ratio is not None:
        params["tp1_position_ratio"] = args.tp1_ratio
    if args.trigger_mode:
        params["trigger_mode"] = args.trigger_mode
    if args.extreme_size:
        params["enable_extreme_signal_size"] = True

    if args.csv:
        raw = load_ohlcv_csv(args.csv, timeframe_minutes=1 if args.csv_1m else args.timeframe)
        sym = str(args.symbol or Path(args.csv).stem).upper()
    else:
        sym = str(args.symbol).upper()
        start_ts = _day_to_ms(args.start, False) if args.start else None
        end_ts = _day_to_ms(args.end, True) if args.end else None
        raw = load_minute_klines_db(args.data_dir, sym, start_ts=start_ts, end_ts=end_ts)

    series = raw if raw.timeframe_minutes == args.timeframe else resample_ohlcv(raw, args.timeframe)
    instrument = InstrumentSpec(
        symbol=sym,
        tick_size=args.tick_size,
        point_value=args.point_value,
        commission_bps=args.commission_bps,
        commission_per_unit=args.commission_per_unit,
        slippage_ticks=args.slippage_ticks,
        session_open_utc_minutes=args.session_open,
        session_close_utc_minutes=args.session_close,
        opening_avoidance_minutes=args.opening_avoid,
    )
    risk = AccountRiskConfig(
        initial_equity=args.equity,
        risk_per_trade=args.risk,
        max_daily_loss=args.max_daily_loss,
        daily_profit_target=args.daily_target if args.daily_target > 0 else None,
        max_trades_per_day=args.max_trades_per_day,
        max_total_position=args.max_position,
    )
    strat = build_strategy(args.strategy, params)
    report = run_backtest(series, strat, instrument=instrument, risk_config=risk)
    out = {
        "stat_kind": "EXPLORATORY",
        "strategy_id": report.strategy_id,
        "symbol": report.symbol,
        "timeframe_minutes": report.timeframe_minutes,
        "bars": report.bars,
        "summary": report.summary,
        "trades_preview": [t.to_dict() for t in report.trades[:20]],
    }
    if args.json:
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return 0
    s = report.summary
    print(
        f"[{report.strategy_id} | {sym} {args.timeframe}m | {report.bars} bars] "
        f"trades={s['trades']} win_rate={s['win_rate']:.2%} mean_R={s['mean_r']} "
        f"net_pnl={s['total_net_pnl']} max_dd={s['max_drawdown_pct']}%"
    )
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
    ind = sub.add_parser("indicators", help="TradingView market technical indicators (ta.*)")
    ind_sub = ind.add_subparsers(dest="indicators_command", required=True)

    ind_list = ind_sub.add_parser("list", help="List supported technical indicators")
    ind_list.add_argument("--category", default=None, help="Filter category")
    ind_list.add_argument("--json", action="store_true", help="Emit JSON")

    ind_comp = ind_sub.add_parser("compute", help="Evaluate one indicator on OHLCV series")
    ind_comp.add_argument("--name", required=True, help="Indicator id (e.g. macd, sma, rsi, bb, atr)")
    ind_comp.add_argument("--symbol", default="BTCUSDT")
    ind_comp.add_argument("--timeframe", type=int, default=5)
    ind_comp.add_argument("--limit", type=int, default=300)
    ind_comp.add_argument("--csv", default=None, help="Optional local OHLCV CSV path")
    ind_comp.add_argument("--params", default=None, help="JSON dict of indicator parameters")
    ind_comp.add_argument("--data-dir", default="data")
    ind_comp.add_argument("--json", action="store_true")

    bt = sub.add_parser("intraday-backtest", help="Run exploratory multi-timeframe intraday backtest (read-only)")
    bt.add_argument("--symbol", default="BTCUSDT")
    bt.add_argument("--strategy", default="divergence_reversal", choices=sorted(STRATEGY_METADATA))
    bt.add_argument("--timeframe", type=int, default=5)
    bt.add_argument("--div-timeframe", type=int, default=None)
    bt.add_argument("--start", default=None, help="Start date YYYY-MM-DD")
    bt.add_argument("--end", default=None, help="End date YYYY-MM-DD")
    bt.add_argument("--csv", default=None, help="Optional OHLCV CSV path instead of minute_klines.db")
    bt.add_argument("--csv-1m", action="store_true", help="Treat CSV as 1m bars and resample to --timeframe")
    bt.add_argument("--tick-size", type=float, default=0.01)
    bt.add_argument("--point-value", type=float, default=1.0)
    bt.add_argument("--commission-bps", type=float, default=4.0)
    bt.add_argument("--commission-per-unit", type=float, default=0.0)
    bt.add_argument("--slippage-ticks", type=float, default=1.0)
    bt.add_argument("--session-open", type=int, default=None, help="Regular open in UTC minutes (e.g. 870)")
    bt.add_argument("--session-close", type=int, default=None, help="Regular close in UTC minutes (e.g. 1260)")
    bt.add_argument("--opening-avoid", type=int, default=0, help="Opening avoidance blackout minutes")
    bt.add_argument("--equity", type=float, default=100_000.0)
    bt.add_argument("--risk", type=float, default=500.0)
    bt.add_argument("--max-daily-loss", type=float, default=1_500.0)
    bt.add_argument("--daily-target", type=float, default=0.0)
    bt.add_argument("--max-trades-per-day", type=int, default=5)
    bt.add_argument("--max-position", type=float, default=25.0)
    bt.add_argument("--tp1-ratio", type=float, default=None)
    bt.add_argument("--trigger-mode", choices=("trade", "close"), default=None)
    bt.add_argument("--extreme-size", action="store_true")
    bt.add_argument("--params", default=None, help="JSON dict of strategy parameter overrides")
    bt.add_argument("--data-dir", default="data")
    bt.add_argument("--json", action="store_true")


def dispatch(command: str, args: argparse.Namespace) -> int | None:
    if command == "indicators":
        if args.indicators_command == "list":
            return cmd_indicators_list(args)
        if args.indicators_command == "compute":
            return cmd_indicators_compute(args)
        return 1
    if command == "intraday-backtest":
        return cmd_intraday_backtest(args)
    return None
