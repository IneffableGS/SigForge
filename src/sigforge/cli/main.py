from __future__ import annotations

import argparse
import asyncio
import json
import sys


def _console_safe(text: str) -> str:
    return text.encode("ascii", errors="replace").decode("ascii")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sig-forge",
        description="SigForge Analysis OS — analyze · forecast-train · forecast-walkforward · trade (+ admin tools)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze", help="[主] L1→L4 分析仪表盘（不执行）")
    analyze.add_argument("symbol", default="BTC/USDT", nargs="?", help="Trading pair")
    analyze.add_argument("--paper", action="store_true", help="Paper execution profile (data always mainnet)")
    analyze.add_argument("--json", action="store_true", help="JSON output")
    analyze.add_argument("--brief", action="store_true", help="One-line conclusion only")
    analyze.add_argument("--push", action="store_true", help="Push Markdown report to Feishu webhook")
    analyze.add_argument(
        "--timeframe",
        "-t",
        default=None,
        help="K线周期: 1m,5m,15m,1h,4h,1d",
    )

    watch = sub.add_parser("watch", help="开仓提醒守护进程（长期轮询，默认 30 分钟）")
    watch.add_argument("--symbols", default="", help="逗号分隔，默认 sigforge.yaml symbols")
    watch.add_argument("--timeframe", "-t", default=None, help="K线周期，默认 default_timeframe")
    watch.add_argument(
        "--push",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="推送飞书（默认随 alerts.push_channel）",
    )
    watch.add_argument("--once", action="store_true", help="只扫描一轮后退出")

    symbols_cmd = sub.add_parser("symbols", help="列出 watchlist / 搜索交易所币种")
    symbols_cmd.add_argument("--search", default="", help="过滤 markets 列表")
    symbols_cmd.add_argument("--limit", type=int, default=20)

    alert_test = sub.add_parser("alert-test", help="测试飞书开仓提醒卡片格式")
    alert_test.add_argument("symbol", default="BTC/USDT", nargs="?")
    alert_test.add_argument("--timeframe", "-t", default="1h")
    alert_test.add_argument("--push", action="store_true")
    alert_test.add_argument("--action", choices=["open_long", "open_short"], default="open_long")

    serve = sub.add_parser("serve", help="启动 Web API + 仪表盘；默认后台长期运行开仓提醒")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--no-watch", action="store_true", help="不启动后台开仓提醒轮询")

    dashboard = sub.add_parser("dashboard", help="终端 TUI 仪表盘 (需 pip install sigforge[dashboard])")
    dashboard.add_argument("--paper", action="store_true")

    trade = sub.add_parser("trade", help="[主] L1→L4 后提交 TradeIntent 到 L5")
    trade.add_argument("symbol", default="BTC/USDT", nargs="?", help="Trading pair")
    trade.add_argument("--paper", action="store_true", help="Paper mode (default)")
    trade.add_argument("--testnet", action="store_true", help="Execute on Binance testnet (analysis data stays mainnet)")
    trade.add_argument("--live", action="store_true", help="Execute on Binance mainnet (requires API keys)")
    trade.add_argument("--confirm", action="store_true", help="Auto-confirm pending approval")
    trade.add_argument("--dry-run", action="store_true", help="Risk pre-check only; no orders or approvals")
    trade.add_argument("--json", action="store_true", help="JSON output")

    trade_confirm = sub.add_parser("trade-confirm", help="确认待审批交易信号")
    trade_confirm.add_argument("approval_id", help="待确认 approval_id")
    trade_confirm.add_argument("--testnet", action="store_true")
    trade_confirm.add_argument("--live", action="store_true")
    trade_confirm.add_argument("--json", action="store_true")

    positions_cmd = sub.add_parser("positions", help="列出当前持仓与待确认信号")
    positions_cmd.add_argument("--json", action="store_true")

    brief = sub.add_parser("brief", help="Multi-symbol market brief (analysis only)")
    brief.add_argument("symbols", nargs="*", default=["BTC/USDT", "ETH/USDT"])
    brief.add_argument("--paper", action="store_true")
    brief.add_argument("--push", action="store_true", help="Push to Feishu webhook")

    forecast_wf = sub.add_parser(
        "forecast-walkforward",
        help="[主] 历史 OHLCV 滚动评估 L2 预测准确率",
    )
    forecast_wf.add_argument("symbol", default="BTC/USDT", nargs="?")
    forecast_wf.add_argument("--horizon", type=int, default=12)
    forecast_wf.add_argument("--min-bars", type=int, default=40)
    forecast_wf.add_argument("--step", type=int, default=6)
    forecast_wf.add_argument("--bars", type=int, default=200, help="OHLCV history length")
    forecast_wf.add_argument("--paper", action="store_true")
    forecast_wf.add_argument("--json", action="store_true")

    forecast_train = sub.add_parser(
        "forecast-train",
        help="[主] L2 方向分类 walk-forward 训练 + calibration artifact",
    )
    forecast_train.add_argument("symbol", default="BTC/USDT", nargs="?")
    forecast_train.add_argument("--horizon", type=int, default=12)
    forecast_train.add_argument("--min-bars", type=int, default=40)
    forecast_train.add_argument("--min-train-samples", type=int, default=60)
    forecast_train.add_argument("--step", type=int, default=6)
    forecast_train.add_argument("--bars", type=int, default=300, help="OHLCV history length")
    forecast_train.add_argument("--backend", choices=["sklearn", "lightgbm"], default=None)
    forecast_train.add_argument("--feature-set", choices=["ohlcv", "extended"], default=None)
    forecast_train.add_argument("--calibrate", action=argparse.BooleanOptionalAction, default=None)
    forecast_train.add_argument("--tune", action="store_true", help="LightGBM hyperparameter grid search")
    forecast_train.add_argument(
        "--with-funding",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Fetch Binance funding + OI history for extended features",
    )
    forecast_train.add_argument("--artifact-dir", default=None, help="Override forecast.prediction.artifact_dir")
    forecast_train.add_argument(
        "--joint",
        action="store_true",
        help="Train a single joint multi-horizon artifact (horizon_norm feature)",
    )
    forecast_train.add_argument(
        "--all-horizons",
        action="store_true",
        help="Train artifacts for all configured multi_horizon horizons",
    )
    forecast_train.add_argument("--paper", action="store_true")
    forecast_train.add_argument("--json", action="store_true")

    forecast_retrain = sub.add_parser(
        "forecast-retrain",
        help="[主] 检查预测质量并在需要时自动重训 ml-direction",
    )
    forecast_retrain.add_argument("symbol", default="BTC/USDT", nargs="?")
    forecast_retrain.add_argument("--bars", type=int, default=300)
    forecast_retrain.add_argument("--min-evaluated", type=int, default=50)
    forecast_retrain.add_argument("--accuracy-threshold", type=float, default=0.52)
    forecast_retrain.add_argument("--artifact-dir", default=None)
    forecast_retrain.add_argument("--paper", action="store_true")
    forecast_retrain.add_argument("--json", action="store_true")

    replay_bt = sub.add_parser(
        "replay-backtest",
        help="[主] 历史 OHLCV 滚动回放 L2+L4（不执行 L5）",
    )
    replay_bt.add_argument("symbol", default="BTC/USDT", nargs="?")
    replay_bt.add_argument("--horizon", type=int, default=6)
    replay_bt.add_argument("--min-bars", type=int, default=40)
    replay_bt.add_argument("--step", type=int, default=10)
    replay_bt.add_argument("--bars", type=int, default=200, help="OHLCV history length")
    replay_bt.add_argument("--paper", action="store_true")
    replay_bt.add_argument("--full", action="store_true", help="Include L3 research + L3.5 scenario")
    replay_bt.add_argument("--json", action="store_true")

    pnl_bt = sub.add_parser(
        "pnl-backtest",
        help="[主] L2+L4 历史回放 PnL（含手续费/滑点）",
    )
    pnl_bt.add_argument("symbol", default="BTC/USDT", nargs="?")
    pnl_bt.add_argument("--horizon", type=int, default=6)
    pnl_bt.add_argument("--min-bars", type=int, default=40)
    pnl_bt.add_argument("--step", type=int, default=10)
    pnl_bt.add_argument("--bars", type=int, default=200)
    pnl_bt.add_argument("--fee-bps", type=float, default=4.0)
    pnl_bt.add_argument("--slippage-bps", type=float, default=2.0)
    pnl_bt.add_argument("--capital", type=float, default=10000.0)
    pnl_bt.add_argument("--full", action="store_true", help="Include L3 research + L3.5 scenario")
    pnl_bt.add_argument("--with-execution", action="store_true", help="Route intents through L5 risk + FakeExchange")
    pnl_bt.add_argument("--paper", action="store_true")
    pnl_bt.add_argument("--json", action="store_true")

    admin = sub.add_parser("admin", help="运维：backtest / outcomes / forecast-eval / leaderboard / doctor")
    admin_sub = admin.add_subparsers(dest="admin_command", required=True)
    _register_admin_parsers(admin_sub)

    # 向后兼容顶层别名
    _register_admin_parsers(sub, legacy=True)

    args = parser.parse_args(argv)
    if args.command == "admin":
        return _dispatch_admin(args)
    if args.command == "analyze":
        return asyncio.run(_cmd_analyze(args))
    if args.command == "watch":
        return asyncio.run(_cmd_watch(args))
    if args.command == "symbols":
        return _cmd_symbols(args)
    if args.command == "alert-test":
        return asyncio.run(_cmd_alert_test(args))
    if args.command == "serve":
        return _cmd_serve(args)
    if args.command == "dashboard":
        return _cmd_dashboard(args)
    if args.command == "trade":
        return asyncio.run(_cmd_trade(args))
    if args.command == "trade-confirm":
        return _cmd_trade_confirm(args)
    if args.command == "positions":
        return _cmd_positions(args)
    if args.command == "brief":
        return asyncio.run(_cmd_brief(args))
    if args.command == "backtest":
        return asyncio.run(_cmd_backtest(args))
    if args.command == "outcomes":
        return asyncio.run(_cmd_outcomes(args))
    if args.command == "forecast-eval":
        return asyncio.run(_cmd_forecast_eval(args))
    if args.command == "forecast-walkforward":
        return asyncio.run(_cmd_forecast_walkforward(args))
    if args.command == "forecast-train":
        return _cmd_forecast_train(args)
    if args.command == "forecast-retrain":
        return _cmd_forecast_retrain(args)
    if args.command == "replay-backtest":
        return asyncio.run(_cmd_replay_backtest(args))
    if args.command == "pnl-backtest":
        return asyncio.run(_cmd_pnl_backtest(args))
    if args.command == "forecast-retrain-check":
        return _cmd_forecast_retrain_check(args)
    if args.command == "leaderboard":
        return asyncio.run(_cmd_leaderboard(args))
    if args.command == "doctor":
        return asyncio.run(_cmd_doctor(args))
    return 1


def _register_admin_parsers(parent, *, legacy: bool = False) -> None:
    prefix = "(legacy) use `sig-forge admin ...` — " if legacy else ""
    existing = set(parent.choices or ()) if legacy else set()

    def _add(name: str, **kwargs):
        if name in existing:
            return None
        return parent.add_parser(name, **kwargs)

    backtest = _add("backtest", help=f"{prefix}Trend-rule backtest on OHLCV")
    backtest.add_argument("symbol", default="BTC/USDT", nargs="?")
    backtest.add_argument("--json", action="store_true")

    outcomes = _add("outcomes", help=f"{prefix}Evaluate pending signal outcomes")
    outcomes.add_argument("--paper", action="store_true")
    outcomes.add_argument("--json", action="store_true")

    forecast_eval = _add("forecast-eval", help=f"{prefix}Evaluate pending L2 forecasts")
    forecast_eval.add_argument("--paper", action="store_true")
    forecast_eval.add_argument("--auto-retrain", action="store_true", help="Retrain ml-direction if quality is low")
    forecast_eval.add_argument("--json", action="store_true")

    retrain_check = _add(
        "forecast-retrain-check",
        help=f"{prefix}Check if ml-direction model should be retrained",
    )
    retrain_check.add_argument("--paper", action="store_true")
    retrain_check.add_argument("--min-evaluated", type=int, default=50)
    retrain_check.add_argument("--accuracy-threshold", type=float, default=0.52)
    retrain_check.add_argument("--json", action="store_true")

    forecast_retrain_admin = _add(
        "forecast-retrain",
        help=f"{prefix}Check quality and auto-retrain ml-direction if needed",
    )
    if forecast_retrain_admin is not None:
        forecast_retrain_admin.add_argument("symbol", default="BTC/USDT", nargs="?")
        forecast_retrain_admin.add_argument("--bars", type=int, default=300)
        forecast_retrain_admin.add_argument("--min-evaluated", type=int, default=50)
        forecast_retrain_admin.add_argument("--accuracy-threshold", type=float, default=0.52)
        forecast_retrain_admin.add_argument("--artifact-dir", default=None)
        forecast_retrain_admin.add_argument("--paper", action="store_true")
        forecast_retrain_admin.add_argument("--json", action="store_true")

    leaderboard = _add("leaderboard", help=f"{prefix}Agent win-rate leaderboard")
    leaderboard.add_argument("--regime", default=None)
    leaderboard.add_argument("--paper", action="store_true")

    doctor = _add("doctor", help=f"{prefix}Testnet API & data connectivity")
    doctor.add_argument("--testnet", action="store_true", default=True)
    doctor.add_argument("symbol", default="BTC/USDT", nargs="?")
    doctor.add_argument("--model-health", action="store_true", help="L2 registry / providers / memory config (no model load)")
    doctor.add_argument(
        "--model-health-runtime",
        action="store_true",
        help="L2 dry-run probes (loads Kronos/TimesFM; run separately to avoid OOM)",
    )
    doctor.add_argument(
        "--model-health-embedding",
        action="store_true",
        help="Load local/OpenAI embedding and run encode smoke test",
    )
    doctor.add_argument(
        "--news-feeds",
        action="store_true",
        help="Probe configured RSS news_feeds (pip install sigforge[news])",
    )
    doctor.add_argument(
        "--market-data",
        action="store_true",
        help="Probe mainnet OHLCV for analyze path (min_ohlcv_bars guard)",
    )
    doctor.add_argument(
        "--secrets",
        action="store_true",
        help="List API keys / secrets fill status (never prints values)",
    )
    doctor.add_argument("--json", action="store_true")

    retrain_sched = _add(
        "forecast-retrain-scheduler",
        help=f"{prefix}Run periodic auto-retrain checks (blocking loop)",
    )
    retrain_sched.add_argument("symbol", default="BTC/USDT", nargs="?")
    retrain_sched.add_argument("--interval-hours", type=float, default=None)
    retrain_sched.add_argument("--once", action="store_true", help="Run a single tick and exit")
    retrain_sched.add_argument("--paper", action="store_true")
    retrain_sched.add_argument("--json", action="store_true")

    freqtrade = _add("freqtrade-export", help=f"{prefix}Export analyze signal as Freqtrade JSON")
    freqtrade.add_argument("symbol", default="BTC/USDT", nargs="?")
    freqtrade.add_argument("--paper", action="store_true")
    freqtrade.add_argument("--out", default="data/freqtrade_signal.json")

    finrl = _add("finrl-experiment", help=f"{prefix}Gated FinRL position-sizing experiment")
    finrl.add_argument("--paper", action="store_true")
    finrl.add_argument("--json", action="store_true")


def _dispatch_admin(args) -> int:
    cmd = args.admin_command
    if cmd == "backtest":
        return asyncio.run(_cmd_backtest(args))
    if cmd == "outcomes":
        return asyncio.run(_cmd_outcomes(args))
    if cmd == "forecast-eval":
        return asyncio.run(_cmd_forecast_eval(args))
    if cmd == "forecast-retrain-check":
        return _cmd_forecast_retrain_check(args)
    if cmd == "forecast-retrain":
        return _cmd_forecast_retrain(args)
    if cmd == "forecast-retrain-scheduler":
        return asyncio.run(_cmd_forecast_retrain_scheduler(args))
    if cmd == "leaderboard":
        return asyncio.run(_cmd_leaderboard(args))
    if cmd == "doctor":
        return asyncio.run(_cmd_doctor(args))
    if cmd == "freqtrade-export":
        return asyncio.run(_cmd_freqtrade_export(args))
    if cmd == "finrl-experiment":
        return asyncio.run(_cmd_finrl_experiment(args))
    return 1


def _mode_from_args(args) -> str:
    if getattr(args, "live", False):
        return "live"
    return "testnet" if getattr(args, "testnet", False) else "paper"


def _analysis_app():
    """Analysis commands always use mainnet market data (Option A)."""
    from sigforge.application.factory import build_app

    return build_app("paper", with_execution=False)


def _min_ohlcv_bars(app) -> int:
    from sigforge.layer1_data.snapshot_guard import resolve_min_ohlcv_bars

    return resolve_min_ohlcv_bars(app.settings)


async def _tradeable_snapshot(app, symbol: str, **query_kwargs):
    from sigforge.layer1_data.models import SnapshotQuery

    return await app.hub.get_snapshot(
        SnapshotQuery(symbol=symbol, **query_kwargs),
        publish=False,
        require_min_bars=_min_ohlcv_bars(app),
    )


async def _cmd_analyze(args) -> int:
    from sigforge.application.factory import AnalyzeService
    from sigforge.layer4_decision.reports.renderer import ReportRenderer
    from sigforge.notifications.feishu import FeishuNotifier

    app = _analysis_app()
    service = AnalyzeService(app)
    try:
        result = await service.analyze(
            args.symbol,
            timeframe=getattr(args, "timeframe", None),
        )
    except Exception as exc:
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        if isinstance(exc, InsufficientMarketDataError):
            print(f"FAIL: {exc}")
            return 1
        raise

    mode = "paper"

    if args.json:
        _print_analyze_json(result, mode)
    elif args.brief:
        if result.report:
            c = result.report.core_conclusion
            print(f"{result.symbol}: {c.bias} / {c.trend} ({c.confidence:.0%}) — {c.one_liner}")
        else:
            print(f"{result.symbol}: no report")
    elif result.report:
        md = ReportRenderer.render_markdown(result.report)
        print(md)
    else:
        _print_analyze_result(result, mode)

    if args.push and result.report:
        notifier = FeishuNotifier()
        push = notifier.send_report(result.report, ReportRenderer.render_markdown(result.report))
        if not args.json and not args.brief:
            print(f"\n---\nFeishu push: {push}")
    return 0


def _symbol_registry(app):
    from sigforge.application.symbols.registry import SymbolRegistry

    settings = app.settings
    return SymbolRegistry(
        watchlist=list(settings.symbols) if settings else ["BTC/USDT"],
        favorites_path=app.data_dir / "watchlist.json",
        markets_cache_path=app.data_dir / "markets_cache.json",
    )


def _parse_symbol_list(raw: str, app) -> list[str]:
    if raw.strip():
        return [s.strip() for s in raw.split(",") if s.strip()]
    return _symbol_registry(app).list_symbols()


async def _cmd_watch(args) -> int:
    from sigforge.application.alerts.watch_service import (
        WatchService,
        resolve_watch_push,
        run_alert_watch_loop,
    )

    app = _analysis_app()
    symbols = _parse_symbol_list(args.symbols, app)
    tf = args.timeframe or (app.settings.default_timeframe if app.settings else "1h")
    push = resolve_watch_push(app, push=args.push)
    interval = app.settings.alerts.poll_interval_sec if app.settings else 1800
    if args.once:
        svc = WatchService(app)
        result = await svc.run_once(
            symbols=symbols,
            timeframe=tf,
            push=push,
        )
        print(f"scanned={result.scanned} pushed={result.pushed} alerts={result.alerts}")
        return 0
    print(
        f"开仓提醒守护进程：每 {interval // 60} 分钟扫描 {len(symbols)} 个币种 "
        f"({tf})，飞书推送={'开' if push else '关'}，Ctrl+C 退出"
    )
    await run_alert_watch_loop(app, symbols=symbols, timeframe=tf, push=push)
    return 0


def _cmd_symbols(args) -> int:
    app = _analysis_app()
    reg = _symbol_registry(app)
    if args.search:
        markets = reg.fetch_markets(search=args.search, limit=args.limit)
        print("\n".join(markets))
    else:
        print("\n".join(reg.list_symbols()))
    return 0


async def _cmd_alert_test(args) -> int:
    from sigforge.application.alerts.card_builder import build_alert_markdown
    from sigforge.application.factory import AnalyzeService
    from sigforge.notifications.feishu import FeishuNotifier

    app = _analysis_app()
    result = await AnalyzeService(app).analyze(args.symbol, timeframe=args.timeframe)
    if result.report is None:
        print("FAIL: no report")
        return 1
    md = build_alert_markdown(result.report, action=args.action, timeframe=args.timeframe)
    print(md)
    if args.push:
        push = FeishuNotifier().send_alert(md, symbol=args.symbol, action=args.action)
        print(f"\nFeishu push: {push}")
    return 0


def _cmd_serve(args) -> int:
    try:
        import uvicorn
    except ImportError:
        print("FAIL: pip install sigforge[api]")
        return 1
    from sigforge.api.app import create_app
    from sigforge.application.factory import build_app

    sf = build_app("paper", with_execution=False)
    watch_loop = not args.no_watch
    app = create_app(sf, watch_loop=watch_loop)
    print(f"SigForge UI: http://{args.host}:{args.port}/ui/")
    if watch_loop and sf.settings.alerts.enabled and sf.settings.alerts.run_on_serve:
        mins = sf.settings.alerts.poll_interval_sec // 60
        print(
            f"开仓提醒：后台运行，每 {mins} 分钟扫描 watchlist"
            f"（飞书 push_channel={sf.settings.alerts.push_channel}）"
        )
    elif args.no_watch:
        print("开仓提醒：已禁用 (--no-watch)")
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


def _cmd_dashboard(args) -> int:
    try:
        from sigforge.tui.app import run_dashboard
    except ImportError:
        print("FAIL: pip install sigforge[dashboard]")
        return 1
    app = _analysis_app()
    run_dashboard(app)
    return 0


async def _cmd_trade(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.application.trade_service import TradeService

    mode = _mode_from_args(args)
    app = build_app(mode, with_execution=True)
    service = TradeService(app)
    try:
        result = await service.trade(
            args.symbol,
            auto_confirm=args.confirm,
            dry_run=args.dry_run,
        )
    except Exception as exc:
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        if isinstance(exc, InsufficientMarketDataError):
            print(f"FAIL: {exc}")
            return 1
        raise
    _print_trade_result(result, args.json, mode)
    return 0


def _cmd_trade_confirm(args) -> int:
    from sigforge.application.factory import build_app

    mode = _mode_from_args(args)
    app = build_app(mode, with_execution=True)
    if app.pipeline is None:
        print("FAIL: execution pipeline not configured")
        return 1
    try:
        order = app.pipeline.confirm_and_execute(args.approval_id)
    except (KeyError, ValueError) as exc:
        print(f"FAIL: {exc}")
        return 1
    if args.json:
        import json

        print(json.dumps({"success": order.success, "message": order.message, "order_id": order.order_id}, ensure_ascii=False))
    else:
        print(f"{'OK' if order.success else 'FAIL'}: {order.message}")
    return 0 if order.success else 1


def _cmd_positions(args) -> int:
    from sigforge.application.factory import build_app

    app = build_app("paper", with_execution=True)
    if app.pipeline is None:
        print("FAIL: execution pipeline not configured")
        return 1
    positions = app.pipeline.repo.list_open_positions()
    pending = app.pipeline.list_pending()
    if args.json:
        import json

        payload = {
            "positions": [
                {
                    "position_id": p.position_id,
                    "symbol": p.symbol,
                    "side": p.side,
                    "size": str(p.size),
                    "entry_price": str(p.entry_price),
                }
                for p in positions
            ],
            "pending": [
                {
                    "approval_id": a.approval_id,
                    "symbol": a.intent.symbol,
                    "intent_type": a.intent.intent_type.value,
                    "status": a.status,
                }
                for a in pending
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("=== 持仓 ===")
        if not positions:
            print("(无)")
        for p in positions:
            print(f"  {p.symbol} {p.side} size={p.size} entry={p.entry_price}")
        print("=== 待确认 ===")
        if not pending:
            print("(无)")
        for a in pending:
            print(f"  {a.approval_id} {a.intent.symbol} {a.intent.intent_type.value}")
    return 0


async def _cmd_brief(args) -> int:
    from sigforge.application.brief_service import BriefService

    app = _analysis_app()
    text, ok_count = await BriefService(app).brief_with_stats(list(args.symbols))
    print(text)
    if args.push:
        from sigforge.notifications.feishu import FeishuNotifier

        push = FeishuNotifier().send_text(text)
        print(f"\nFeishu push: {push}")
    return 0 if ok_count > 0 else 1


async def _cmd_backtest(args) -> int:
    from sigforge.application.backtest_service import BacktestService
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

    app = _analysis_app()
    try:
        snapshot = await _tradeable_snapshot(app, args.symbol)
    except InsufficientMarketDataError as exc:
        print(f"FAIL: {exc}")
        return 1
    result = BacktestService().run(snapshot.ohlcv, symbol=args.symbol)
    if args.json:
        print(json.dumps(result.__dict__, ensure_ascii=False, indent=2))
    else:
        print(
            f"backtest {result.symbol}: signals={result.signals} win_rate={result.win_rate:.1%} "
            f"avg_return={result.avg_return_pct:+.2f}% — {result.notes}"
        )
    return 0


async def _cmd_outcomes(args) -> int:
    from sigforge.layer7_evolution.signal_outcome import SignalOutcomeService

    app = _analysis_app()
    if app.signal_store is None:
        print("signal store not configured")
        return 1
    svc = SignalOutcomeService(app.signal_store)
    results = await svc.evaluate_pending(app.hub)
    summary = app.signal_store.accuracy_summary()
    if args.json:
        print(json.dumps({"results": results, "summary": summary}, ensure_ascii=False, indent=2))
    else:
        print(f"evaluated {len(results)} pending signals")
        print(f"overall accuracy: {summary['accuracy']:.1%} ({summary['correct']}/{summary['total_evaluated']})")
    return 0


async def _cmd_forecast_eval(args) -> int:
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer7_evolution.forecast_outcome import ForecastOutcomeService
    from sigforge.layer7_evolution.prediction_retrain import run_auto_retrain

    app = _analysis_app()
    if app.forecast_store is None:
        print("forecast store not configured")
        return 1
    svc = ForecastOutcomeService(app.forecast_store)
    pending = app.forecast_store.pending()
    results = []
    for rec in pending:
        snapshot = await app.hub.get_snapshot(
            SnapshotQuery(symbol=rec.symbol),
            publish=False,
        )
        if not snapshot.ohlcv:
            continue
        ok = svc.evaluate_record(rec, snapshot.ohlcv[-1].close)
        results.append({"trace_id": rec.trace_id, "symbol": rec.symbol, "correct": ok})
    summary = app.forecast_store.accuracy_summary()
    pred = app.settings.forecast.prediction if app.settings else None
    retrain_cfg = pred.retrain if pred else None
    from sigforge.layer7_evolution.quality_monitor import observe_model_quality

    observe_model_quality(
        app.forecast_store,
        app.metrics,
        min_evaluated=retrain_cfg.min_evaluated if retrain_cfg else 50,
        accuracy_threshold=retrain_cfg.accuracy_threshold if retrain_cfg else 0.52,
        brier_threshold=retrain_cfg.brier_threshold if retrain_cfg else 0.26,
    )

    if app.evaluation_ledger is not None:
        from sigforge.layer7_evolution.ledger_sync import LedgerSyncService

        LedgerSyncService(app.evaluation_ledger, app.forecast_store).sync_evaluated_forecasts()

    retrain_payload = None
    auto_retrain = getattr(args, "auto_retrain", False) or (
        app.settings and app.settings.forecast.prediction.auto_retrain_after_eval
    )
    if auto_retrain and app.forecast_store is not None:
        symbol = results[0]["symbol"] if results else (app.settings.symbols[0] if app.settings else "BTC/USDT")
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        try:
            snapshot = await _tradeable_snapshot(
                app,
                symbol,
                ohlcv_limit=getattr(args, "bars", 300) or 300,
            )
        except InsufficientMarketDataError:
            snapshot = None
        if snapshot and snapshot.ohlcv:
            pred = app.settings.forecast.prediction if app.settings else None
            artifact_dir = getattr(args, "artifact_dir", None) or (pred.artifact_dir if pred else "data/models")
            retrain = run_auto_retrain(
                app.forecast_store,
                symbol,
                snapshot.ohlcv,
                artifact_dir=artifact_dir,
                min_evaluated=retrain_cfg.min_evaluated if retrain_cfg else getattr(args, "min_evaluated", 50),
                accuracy_threshold=retrain_cfg.accuracy_threshold if retrain_cfg else getattr(args, "accuracy_threshold", 0.52),
                brier_threshold=retrain_cfg.brier_threshold if retrain_cfg else 0.26,
            )
            retrain_payload = {
                "trained": retrain.trained,
                "reason": retrain.reason,
                "artifact_path": retrain.artifact_path,
            }

    if args.json:
        payload = {"results": results, "summary": summary}
        if retrain_payload:
            payload["auto_retrain"] = retrain_payload
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        acc = summary.get("direction_accuracy")
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        print(f"evaluated {len(results)} pending forecasts")
        print(
            f"direction accuracy: {acc_txt} "
            f"({summary.get('total_evaluated', 0)} evaluated / {summary.get('total_recorded', 0)} recorded)"
        )
        if retrain_payload:
            print(f"auto-retrain trained={retrain_payload['trained']} reason={retrain_payload['reason']}")
    return 0


async def _backtest_derivative_series(app, symbol: str, bars) -> tuple[list[float] | None, list[float] | None]:
    from sigforge.application.factory import _feature_store_for
    from sigforge.layer1_data.derivative_history import prepare_backtest_derivatives

    pred = app.settings.forecast.prediction if app.settings else None
    if not pred or pred.feature_set != "extended" or not pred.fetch_funding_history:
        return None, None
    timeframe = app.settings.default_timeframe if app.settings else "1h"
    feature_store = _feature_store_for(app.settings, app.data_dir) if app.settings else None
    return await prepare_backtest_derivatives(
        symbol,
        bars,
        timeframe=timeframe,
        fetch=True,
        feature_store=feature_store,
    )


async def _cmd_forecast_walkforward(args) -> int:
    from sigforge.layer2_forecast.walkforward import ForecastWalkForward
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

    app = _analysis_app()
    try:
        snapshot = await _tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
    except InsufficientMarketDataError as exc:
        print(f"FAIL: {exc}")
        return 1

    funding_aligned, oi_aligned = await _backtest_derivative_series(app, args.symbol, snapshot.ohlcv)
    wf = ForecastWalkForward(app.forecast_engine)
    result = await wf.run(
        args.symbol,
        snapshot.ohlcv,
        horizon=args.horizon,
        min_bars=args.min_bars,
        step=args.step,
        funding_aligned=funding_aligned,
        oi_aligned=oi_aligned,
    )
    if args.json:
        payload = {
            "symbol": result.symbol,
            "horizon": result.horizon,
            "evaluated": result.evaluated,
            "direction_correct": result.direction_correct,
            "direction_accuracy": result.direction_accuracy,
            "mae_return_pct": result.mae_return_pct,
            "per_model": result.per_model,
            "baselines": result.baselines,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        acc = result.direction_accuracy
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        print(
            f"walkforward {result.symbol} horizon={result.horizon} "
            f"evaluated={result.evaluated} direction_accuracy={acc_txt} "
            f"mae={result.mae_return_pct:.2f}%"
        )
        for mid, stats in result.per_model.items():
            macc = stats.get("direction_accuracy")
            mtxt = f"{macc:.1%}" if macc is not None else "n/a"
            print(f"  {mid}: accuracy={mtxt} mae={stats.get('mae_return_pct', 0):.2f}%")
        for name, stats in result.baselines.items():
            bacc = stats.get("direction_accuracy")
            btxt = f"{bacc:.1%}" if bacc is not None else "n/a"
            print(f"  baseline {name}: accuracy={btxt}")
    return 0


def _cmd_forecast_train(args) -> int:
    from sigforge.application.factory import _feature_store_for
    from sigforge.layer1_data.derivative_history import prepare_backtest_derivatives
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

    app = _analysis_app()

    async def _run():
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        try:
            snapshot = await _tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
        except InsufficientMarketDataError as exc:
            raise RuntimeError(str(exc)) from exc
        pred = app.settings.forecast.prediction
        with_funding = args.with_funding if args.with_funding is not None else pred.fetch_funding_history
        feature_set = args.feature_set or pred.feature_set
        funding_rates = None
        open_interest = None
        if with_funding and feature_set == "extended" and snapshot.ohlcv:
            feature_store = _feature_store_for(app.settings, app.data_dir)
            funding_rates, open_interest = await prepare_backtest_derivatives(
                args.symbol,
                snapshot.ohlcv,
                timeframe=app.settings.default_timeframe,
                fetch=True,
                feature_store=feature_store,
            )
            if funding_rates is None and open_interest is None:
                print("funding history fetch failed, using OHLCV-only features")
                feature_set = "ohlcv"
        return snapshot, funding_rates, open_interest, feature_set

    try:
        snapshot, funding_rates, open_interest, feature_set = asyncio.run(_run())
    except RuntimeError as exc:
        print(f"FAIL: {exc}")
        return 1

    pred = app.settings.forecast.prediction
    artifact_dir = args.artifact_dir or pred.artifact_dir
    horizons = (
        app.settings.forecast.multi_horizon.horizons
        if getattr(args, "all_horizons", False)
        else [args.horizon]
    )

    if getattr(args, "joint", False):
        from sigforge.layer2_forecast.training.multi_horizon_trainer import JointDirectionTrainer

        trainer = JointDirectionTrainer()
        try:
            result = trainer.train_joint(
                args.symbol,
                snapshot.ohlcv,
                horizons,
                TrainConfig(
                    horizon=horizons[0],
                    min_bars=args.min_bars,
                    min_train_samples=args.min_train_samples,
                    step=args.step,
                    backend=args.backend or pred.backend,
                    feature_set=feature_set,
                    calibrate=args.calibrate if args.calibrate is not None else pred.calibrate,
                    tune=args.tune or pred.tune,
                ),
                artifact_dir=artifact_dir,
                funding_rates=funding_rates,
                open_interest=open_interest,
            )
        except (ImportError, ValueError) as exc:
            print(str(exc))
            return 1
        if args.json:
            print(
                json.dumps(
                    {
                        "mode": "joint",
                        "symbol": result.symbol,
                        "horizons": result.horizons,
                        "artifact_path": result.artifact_path,
                        "direction_accuracy": result.direction_accuracy,
                        "brier_score": result.brier_score,
                        "per_horizon_metrics": result.per_horizon_metrics,
                    },
                    ensure_ascii=False,
                    indent=2,
                )
            )
        else:
            acc = result.direction_accuracy
            acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
            print(
                f"forecast-train joint {result.symbol} horizons={result.horizons} "
                f"direction_accuracy={acc_txt} brier={result.brier_score}"
            )
            print(f"artifact: {result.artifact_path}")
        return 0

    trainer = DirectionTrainer()
    results = []
    try:
        for horizon in horizons:
            result = trainer.train_walkforward(
                args.symbol,
                snapshot.ohlcv,
                TrainConfig(
                    horizon=horizon,
                    min_bars=args.min_bars,
                    min_train_samples=args.min_train_samples,
                    step=args.step,
                    backend=args.backend or pred.backend,
                    feature_set=feature_set,
                    calibrate=args.calibrate if args.calibrate is not None else pred.calibrate,
                    tune=args.tune or pred.tune,
                ),
                artifact_dir=artifact_dir,
                funding_rates=funding_rates,
                open_interest=open_interest,
            )
            results.append(result)
    except ImportError as exc:
        print(str(exc))
        return 1
    except ValueError as exc:
        print(str(exc))
        return 1

    if args.json:
        payload = {
            "symbol": args.symbol,
            "horizons": horizons,
            "results": [
                {
                    "horizon": r.horizon,
                    "train_samples": r.train_samples,
                    "oos_samples": r.oos_samples,
                    "direction_accuracy": r.direction_accuracy,
                    "brier_score": r.brier_score,
                    "artifact_path": r.artifact_path,
                }
                for r in results
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    for result in results:
        acc = result.direction_accuracy
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        brier = result.brier_score
        brier_txt = f"{brier:.4f}" if brier is not None else "n/a"
        raw_brier = result.brier_score_raw
        raw_txt = f"{raw_brier:.4f}" if raw_brier is not None else "n/a"
        print(
            f"forecast-train {result.symbol} horizon={result.horizon} "
            f"train={result.train_samples} oos={result.oos_samples} "
            f"direction_accuracy={acc_txt} brier={brier_txt} raw_brier={raw_txt} "
            f"calibrated={result.calibrated}"
        )
        print(f"artifact: {result.artifact_path}")
        for regime, stats in result.regime_metrics.items():
            racc = stats.get("direction_accuracy")
            rtxt = f"{racc:.1%}" if racc is not None else "n/a"
            print(f"  regime {regime}: n={stats.get('samples')} accuracy={rtxt}")
        for row in result.calibration_bins[:5]:
            print(
                f"  bin [{row['bin_low']:.1f},{row['bin_high']:.1f}): "
                f"n={row['count']} pred={row['mean_predicted']:.2f} actual={row['actual_rate']:.2f}"
            )
    return 0


async def _cmd_replay_backtest(args) -> int:
    from sigforge.application.replay_backtest import ReplayBacktestService
    from sigforge.application.full_replay_backtest import FullReplayBacktestService
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError
    from sigforge.layer3_scenario.engine import ScenarioEngine

    app = _analysis_app()
    try:
        snapshot = await _tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
    except InsufficientMarketDataError as exc:
        print(f"FAIL: {exc}")
        return 1

    funding_aligned, oi_aligned = await _backtest_derivative_series(app, args.symbol, snapshot.ohlcv)

    if getattr(args, "full", False):
        scenario = None
        if app.settings and app.settings.scenario.enabled:
            scenario = ScenarioEngine(
                max_agents=app.settings.scenario.max_agents,
                simulation_rounds=app.settings.scenario.simulation_rounds,
                run_only_when_news=False,
                llm_model=app.settings.scenario.llm_model,
                extract_entities=app.settings.scenario.extract_entities,
            )
        svc = FullReplayBacktestService(
            app.forecast_engine,
            app.decision,
            app.research_engine,
            scenario_engine=scenario,
        )
    else:
        svc = ReplayBacktestService(app.forecast_engine, app.decision)
    result = await svc.run(
        args.symbol,
        snapshot.ohlcv,
        horizon=args.horizon,
        min_bars=args.min_bars,
        step=args.step,
        funding_aligned=funding_aligned,
        oi_aligned=oi_aligned,
    )
    if args.json:
        payload = {
            "symbol": result.symbol,
            "horizon": result.horizon,
            "evaluated": result.evaluated,
            "aligned": result.aligned,
            "alignment_rate": result.alignment_rate,
            "l3_enabled": getattr(result, "l3_enabled", False),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        rate = result.alignment_rate
        rate_txt = f"{rate:.1%}" if rate is not None else "n/a"
        l3 = getattr(result, "l3_enabled", False)
        print(
            f"replay-backtest {result.symbol} horizon={result.horizon} "
            f"evaluated={result.evaluated} alignment_rate={rate_txt} l3={l3}"
        )
    return 0


def _cmd_forecast_retrain(args) -> int:
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer7_evolution.prediction_retrain import run_auto_retrain_all_horizons

    app = _analysis_app()
    if app.forecast_store is None:
        print("forecast store not configured")
        return 1

    async def _bars():
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        try:
            snapshot = await _tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
        except InsufficientMarketDataError as exc:
            raise RuntimeError(str(exc)) from exc
        return snapshot.ohlcv or []

    try:
        bars = asyncio.run(_bars())
    except RuntimeError as exc:
        print(f"FAIL: {exc}")
        return 1

    pred = app.settings.forecast.prediction if app.settings else None
    retrain_cfg = pred.retrain if pred else None
    artifact_dir = args.artifact_dir or (pred.artifact_dir if pred else "data/models")
    horizons = (
        retrain_cfg.horizons
        if retrain_cfg and retrain_cfg.horizons
        else (app.settings.forecast.multi_horizon.horizons if app.settings else [12])
    )
    result = run_auto_retrain_all_horizons(
        app.forecast_store,
        args.symbol,
        bars,
        horizons=horizons,
        artifact_dir=artifact_dir,
        min_evaluated=retrain_cfg.min_evaluated if retrain_cfg else args.min_evaluated,
        accuracy_threshold=retrain_cfg.accuracy_threshold if retrain_cfg else args.accuracy_threshold,
        brier_threshold=retrain_cfg.brier_threshold if retrain_cfg else 0.26,
    )
    if args.json:
        print(
            json.dumps(
                {
                    "should_retrain": result.checked.should_retrain,
                    "trained": result.trained,
                    "reason": result.reason,
                    "artifact_path": result.artifact_path,
                    "horizons": horizons,
                    "artifacts": [r.artifact_path for r in result.train_results],
                    "direction_accuracy": result.checked.direction_accuracy,
                    "brier_score": result.checked.brier_score,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"forecast-retrain checked: {result.checked.reason}")
        print(f"trained={result.trained} horizons={horizons}")
        for tr in result.train_results:
            print(f"artifact h{tr.horizon}: {tr.artifact_path}")
    return 0 if result.trained or not result.checked.should_retrain else 1


async def _cmd_forecast_retrain_scheduler(args) -> int:
    from sigforge.layer7_evolution.retrain_scheduler import run_retrain_scheduler, run_retrain_tick

    app = _analysis_app()
    pred = app.settings.forecast.prediction if app.settings else None
    retrain_cfg = pred.retrain if pred else None
    interval = args.interval_hours
    if interval is None:
        interval = retrain_cfg.interval_hours if retrain_cfg else 24.0

    if args.once:
        tick = await run_retrain_tick(app, args.symbol)
        payload = {
            "symbol": tick.symbol,
            "trained": tick.trained,
            "reason": tick.reason,
            "horizons": tick.horizons,
        }
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"scheduler tick symbol={tick.symbol} trained={tick.trained} reason={tick.reason}")
        return 0

    symbols = [args.symbol] if args.symbol else (app.settings.symbols if app.settings else ["BTC/USDT"])
    await run_retrain_scheduler(app, interval_hours=interval, symbols=symbols)
    return 0


async def _cmd_pnl_backtest(args) -> int:
    from sigforge.application.pnl_backtest import PnlBacktestService
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError
    from sigforge.layer3_scenario.engine import ScenarioEngine

    with_execution = getattr(args, "with_execution", False)
    if with_execution:
        from sigforge.application.execution_backtest import ExecutionBacktestService
        from sigforge.application.factory import build_paper_app

        app = build_paper_app(with_execution=True, static_data=getattr(args, "paper", False))
        if app.pipeline is None:
            print("execution pipeline not configured")
            return 1
        try:
            if getattr(args, "paper", False):
                from sigforge.layer1_data.models import SnapshotQuery

                snapshot = await app.hub.get_snapshot(
                    SnapshotQuery(symbol=args.symbol, ohlcv_limit=args.bars),
                    publish=False,
                )
            else:
                snapshot = await _tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
        except InsufficientMarketDataError as exc:
            print(f"FAIL: {exc}")
            return 1
        if not snapshot.ohlcv:
            print("no OHLCV data")
            return 1
        funding_aligned, oi_aligned = await _backtest_derivative_series(app, args.symbol, snapshot.ohlcv)
        svc = ExecutionBacktestService(app.forecast_engine, app.decision, app.pipeline)
        result = await svc.run(
            args.symbol,
            snapshot.ohlcv,
            horizon=args.horizon,
            min_bars=args.min_bars,
            step=args.step,
            funding_aligned=funding_aligned,
            oi_aligned=oi_aligned,
        )
        if args.json:
            payload = {
                "symbol": result.symbol,
                "horizon": result.horizon,
                "evaluated": result.evaluated,
                "alignment_rate": result.alignment_rate,
                "intents": result.intents,
                "risk_approved": result.risk_approved,
                "risk_rejected": result.risk_rejected,
                "executed": result.executed,
                "initial_balance": result.initial_balance,
                "final_balance": result.final_balance,
            }
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            rate = result.alignment_rate
            rate_txt = f"{rate:.1%}" if rate is not None else "n/a"
            print(
                f"execution-backtest {result.symbol} horizon={result.horizon} "
                f"evaluated={result.evaluated} alignment={rate_txt} "
                f"intents={result.intents} executed={result.executed} "
                f"risk_ok={result.risk_approved} risk_reject={result.risk_rejected}"
            )
        return 0

    app = _analysis_app()
    try:
        snapshot = await _tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
    except InsufficientMarketDataError as exc:
        print(f"FAIL: {exc}")
        return 1

    funding_aligned, oi_aligned = await _backtest_derivative_series(app, args.symbol, snapshot.ohlcv)

    scenario = None
    full = getattr(args, "full", False)
    if full and app.settings and app.settings.scenario.enabled:
        scenario = ScenarioEngine(
            max_agents=app.settings.scenario.max_agents,
            simulation_rounds=app.settings.scenario.simulation_rounds,
            run_only_when_news=False,
            llm_model=app.settings.scenario.llm_model,
            extract_entities=app.settings.scenario.extract_entities,
        )

    svc = PnlBacktestService(app.forecast_engine, app.decision)
    result = await svc.run(
        args.symbol,
        snapshot.ohlcv,
        horizon=args.horizon,
        min_bars=args.min_bars,
        step=args.step,
        fee_bps=args.fee_bps,
        slippage_bps=args.slippage_bps,
        initial_capital=args.capital,
        full_pipeline=full,
        research_engine=app.research_engine if full else None,
        scenario_engine=scenario,
        funding_aligned=funding_aligned,
        oi_aligned=oi_aligned,
    )
    if args.json:
        payload = {
            "symbol": result.symbol,
            "horizon": result.horizon,
            "trades": result.trades,
            "wins": result.wins,
            "win_rate": result.win_rate,
            "initial_capital": result.initial_capital,
            "final_capital": result.final_capital,
            "total_return_pct": result.total_return_pct,
            "max_drawdown_pct": result.max_drawdown_pct,
            "sharpe_ratio": result.sharpe_ratio,
            "alignment_rate": result.alignment_rate,
            "fee_bps": result.fee_bps,
            "slippage_bps": result.slippage_bps,
            "l3_enabled": result.l3_enabled,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        sharpe = result.sharpe_ratio
        sharpe_txt = f"{sharpe:.2f}" if sharpe is not None else "n/a"
        align = result.alignment_rate
        align_txt = f"{align:.1%}" if align is not None else "n/a"
        print(
            f"pnl-backtest {result.symbol} horizon={result.horizon} "
            f"trades={result.trades} win_rate={result.win_rate:.1%} "
            f"return={result.total_return_pct:.2f}% max_dd={result.max_drawdown_pct:.2f}% "
            f"sharpe={sharpe_txt} alignment={align_txt} l3={result.l3_enabled}"
        )
        print(
            f"capital {result.initial_capital:.0f} -> {result.final_capital:.2f} "
            f"(fee={result.fee_bps}bps slip={result.slippage_bps}bps)"
        )
    return 0


def _cmd_forecast_retrain_check(args) -> int:
    from sigforge.layer7_evolution.prediction_retrain import check_retrain_needed

    app = _analysis_app()
    if app.forecast_store is None:
        print("forecast store not configured")
        return 1
    rec = check_retrain_needed(
        app.forecast_store,
        min_evaluated=args.min_evaluated,
        accuracy_threshold=args.accuracy_threshold,
    )
    if args.json:
        print(
            json.dumps(
                {
                    "should_retrain": rec.should_retrain,
                    "reason": rec.reason,
                    "evaluated": rec.evaluated,
                    "direction_accuracy": rec.direction_accuracy,
                    "brier_score": rec.brier_score,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        acc = rec.direction_accuracy
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        print(
            f"forecast-retrain-check evaluated={rec.evaluated} accuracy={acc_txt} "
            f"should_retrain={rec.should_retrain}"
        )
        print(f"reason: {rec.reason}")
        if rec.should_retrain:
            print("hint: run `sig-forge forecast-train BTC/USDT` to refresh ml-direction artifact")
    return 0


async def _cmd_leaderboard(args) -> int:
    from sigforge.layer7_evolution.leaderboard import AgentLeaderboard

    app = _analysis_app()
    if app.signal_store is None:
        print("signal store not configured")
        return 1
    lb = AgentLeaderboard(app.signal_store.db_path)
    print(lb.render_markdown(args.regime))
    return 0


def _memory_embedding_warning(app) -> str | None:
    mode = getattr(app.memory, "_embedding_mode", "")
    if mode in {"fake", "fake_no_key", "fake_no_local"}:
        return (
            "L6 memory 未启用语义检索：运行 `pip install -e \".[memory]\"`，"
            "配置 OPENAI_API_KEY 或 embedding_backend: local，"
            "再执行 `sig-forge admin doctor --model-health-embedding` 验证"
        )
    return None


def _print_secrets_block(secrets_report: dict) -> None:
    exists = secrets_report.get("env_file_exists")
    path = secrets_report.get("env_file_path", ".env")
    print(f"env_file={'found' if exists else 'missing'} path={path}")
    for row in secrets_report.get("secrets", []):
        status = row.get("status", "?")
        paid = row.get("paid", "")
        gate = row.get("config_gate")
        active = row.get("active")
        suffix = f" paid={paid}"
        if gate is not None:
            suffix += f" gate={gate} active={active}"
        if note := row.get("note"):
            suffix += f" ({note})"
        print(f"  {row['env_var']}: {status}{suffix}")
        print(f"    {row.get('purpose')}")
        print(f"    {row.get('website')}")
    if comp := secrets_report.get("composites"):
        print("composites:")
        for key, val in sorted(comp.items()):
            print(f"  {key}={val}")


def _print_model_health_block(mh: dict) -> None:
    if reg := mh.get("forecast_registry"):
        missing = reg.get("missing") or []
        registered = reg.get("registered") or []
        print(f"L2 models registered={registered}")
        if missing:
            print(f"  missing/not-ready: {missing}")
            ml = reg.get("ml_direction") or {}
            if ml.get("enabled") and not ml.get("registered"):
                print(
                    f"  hint: ml-direction needs artifacts in {ml.get('artifact_dir')} "
                    "(run `sig-forge forecast-train BTC/USDT`)"
                )
    if runtime := mh.get("forecast_runtime"):
        for model_id, info in sorted(runtime.items()):
            status = info.get("status", "?")
            engine = info.get("engine", "")
            suffix = f" engine={engine}" if engine else ""
            if status == "fallback":
                err = info.get("load_error")
                if err:
                    suffix += f" load_error={err!r}"
            print(f"  L2 runtime {model_id}: {status}{suffix}")
    if fb := mh.get("forecast_fallback_models"):
        if fb:
            print(f"  L2 fallback active: {fb}")
    if dp := mh.get("data_providers"):
        for name, row in dp.items():
            print(f"  provider {name}: {row.get('status')}")
    if mem := mh.get("memory"):
        print(f"  memory backend={mem.get('backend')} embedding={mem.get('mode')}")
        if mem.get("model"):
            print(f"  embedding_model={mem.get('model')}")
        if mem.get("warning"):
            print(f"  memory warning: {mem['warning']}")
    if ep := mh.get("embedding_probe"):
        status = ep.get("status", "?")
        extra = ""
        if ep.get("dim"):
            extra = f" dim={ep['dim']} sample={ep.get('sample')}"
        if ep.get("error"):
            extra = f" error={ep['error']!r}"
        print(f"  embedding_probe: {status}{extra}")
    if mq := mh.get("ml_quality"):
        acc = mq.get("direction_accuracy")
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        print(
            f"  ml-quality evaluated={mq['evaluated']} accuracy={acc_txt} "
            f"retrain={mq['should_retrain']} ({mq['reason']})"
        )


async def _cmd_doctor(args) -> int:
    from sigforge.application.connectivity import probe_mainnet_market_data, probe_testnet_connectivity
    from sigforge.application.secrets_status import build_secrets_report
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer1_data.news_feed_check import probe_news_feeds
    from sigforge.layer7_evolution.quality_monitor import quality_report

    settings = load_sigforge_settings()
    report: dict = {}
    ok = True
    market_data = getattr(args, "market_data", False)
    news_feeds = getattr(args, "news_feeds", False)
    secrets_only = getattr(args, "secrets", False) and not market_data and not news_feeds
    model_health_only = (
        getattr(args, "model_health", False)
        or getattr(args, "model_health_runtime", False)
        or getattr(args, "model_health_embedding", False)
    ) and not market_data and not news_feeds and not secrets_only
    run_testnet = not market_data and not news_feeds and not model_health_only and not secrets_only

    if run_testnet:
        report = await probe_testnet_connectivity(symbol=args.symbol, settings=settings)
        ok = bool(report.get("ok"))
    else:
        if market_data:
            md = await probe_mainnet_market_data(symbol=args.symbol, settings=settings)
            report["market_data"] = md
            ok = ok and bool(md.get("ok"))
        if news_feeds:
            news_report = probe_news_feeds(settings.news_feeds)
            report["news_feeds"] = news_report
            ok = ok and bool(news_report.get("ok"))

    if getattr(args, "model_health", False) or getattr(args, "model_health_runtime", False) or getattr(
        args, "model_health_embedding", False
    ):
        import os
        from pathlib import Path

        from sigforge.layer1_data.sources.registry import data_providers_status
        from sigforge.layer2_forecast.evaluation import ForecastStore
        from sigforge.layer2_forecast.registry_report import (
            build_forecast_engine_for_doctor,
            build_model_health_runtime,
            forecast_registry_status,
        )
        from sigforge.layer6_memory.embedding import peek_embedding_backend, probe_embedding_smoke

        data_dir = Path("data")
        api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        mh: dict = {}
        engine = None

        if getattr(args, "model_health", False):
            mh["data_providers"] = data_providers_status(settings)
            mh["memory"] = peek_embedding_backend(settings.memory, openai_api_key=api_key)
            engine = build_forecast_engine_for_doctor(settings, data_dir)
            mh["forecast_registry"] = forecast_registry_status(settings.forecast, engine)
            forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
            pred = settings.forecast.prediction
            rec = quality_report(
                forecast_store,
                min_evaluated=pred.retrain.min_evaluated,
                accuracy_threshold=pred.retrain.accuracy_threshold,
                brier_threshold=pred.retrain.brier_threshold,
            )
            mh["ml_quality"] = {
                "evaluated": rec.evaluated,
                "direction_accuracy": rec.direction_accuracy,
                "brier_score": rec.brier_score,
                "should_retrain": rec.should_retrain,
                "reason": rec.reason,
            }

        if getattr(args, "model_health_embedding", False):
            if "memory" not in mh:
                mh["memory"] = peek_embedding_backend(settings.memory, openai_api_key=api_key)
            mh["embedding_probe"] = await probe_embedding_smoke(
                settings.memory,
                openai_api_key=api_key,
            )

        if getattr(args, "model_health_runtime", False):
            if engine is None:
                engine = build_forecast_engine_for_doctor(settings, data_dir)
            runtime_block = await build_model_health_runtime(engine)
            mh["forecast_runtime"] = runtime_block["runtime"]
            mh["forecast_fallback_models"] = runtime_block["fallback_models"]

        report["model_health"] = mh

    if getattr(args, "secrets", False):
        report["secrets"] = build_secrets_report(settings=settings)

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if run_testnet:
            if report.get("ok"):
                print(f"OK testnet connectivity symbol={report['symbol']}")
                print(f"  ohlcv_bars={report['ohlcv_bars']} last_close={report['last_close']}")
                print(f"  funding={report['funding_rate']} oi={report['open_interest']} fgi={report['fear_greed_index']}")
                if mh := report.get("model_health"):
                    _print_model_health_block(mh)
                if sec := report.get("secrets"):
                    _print_secrets_block(sec)
            else:
                print(f"FAIL: {report.get('error')}")
                if sec := report.get("secrets"):
                    _print_secrets_block(sec)
                return 1
        else:
            if market_data:
                md = report.get("market_data", {})
                if md.get("ok"):
                    print(
                        f"OK mainnet market data symbol={md['symbol']} "
                        f"mode={md.get('data_market_mode')}"
                    )
                    print(
                        f"  ohlcv_bars={md['ohlcv_bars']} (min={md['min_bars']}) "
                        f"last_close={md['last_close']}"
                    )
                    print(
                        f"  source={md.get('ohlcv_source')} funding={md.get('funding_rate')} "
                        f"oi={md.get('open_interest')} fgi={md.get('fear_greed_index')}"
                    )
                    if md.get("fallback_errors"):
                        print(f"  fallback_errors={md['fallback_errors']}")
                else:
                    print(f"FAIL market data: {md.get('error')}")
                    print(
                        f"  ohlcv_bars={md.get('ohlcv_bars')} min={md.get('min_bars')} "
                        f"mode={md.get('data_market_mode')}"
                    )
                    if md.get("fallback_errors"):
                        print(f"  fallback_errors={md['fallback_errors']}")
            if news_feeds:
                nf = report.get("news_feeds", {})
                if nf.get("ok"):
                    print(
                        f"OK news feeds configured={nf['configured']} "
                        f"ok={nf['ok_count']} fail={nf['fail_count']}"
                    )
                    for item in nf.get("feeds", []):
                        if item.get("ok"):
                            title = _console_safe(item.get("sample_title") or "-")
                            print(f"  [OK] {item['url']} entries={item['entries']} sample={title!r}")
                        else:
                            print(f"  [FAIL] {item['url']} error={item.get('error')}")
                else:
                    print(f"FAIL news feeds: {nf.get('error')}")
                    if not nf.get("feedparser_installed"):
                        print("  提示: pip install sigforge[news]")
                    for item in nf.get("feeds", []):
                        if not item.get("ok"):
                            print(f"  [FAIL] {item['url']} error={item.get('error')}")
            if mh := report.get("model_health"):
                _print_model_health_block(mh)
            if sec := report.get("secrets"):
                _print_secrets_block(sec)
    return 0 if ok else 1


async def _cmd_freqtrade_export(args) -> int:
    from sigforge.application.freqtrade_export import export_freqtrade_signals, write_freqtrade_export
    from sigforge.application.factory import AnalyzeService

    app = _analysis_app()
    result = await AnalyzeService(app).analyze(args.symbol)
    payload = export_freqtrade_signals(
        symbol=result.symbol,
        trace_id=result.trace_id,
        intent=result.intent,
        decision_action=result.decision.action if result.decision else "hold",
        regime=result.regime,
        forecast_trend=result.forecast.trend if result.forecast else None,
        direction_prob=result.forecast.direction_prob if result.forecast else None,
    )
    path = write_freqtrade_export(args.out, payload)
    print(f"exported {path}")
    return 0


async def _cmd_finrl_experiment(args) -> int:
    from sigforge.layer7_evolution.rl.experiment import PositionSizingExperiment

    app = _analysis_app()
    if app.forecast_store is None:
        print("forecast store not configured")
        return 1
    min_n = app.settings.evolution.finrl_min_forecasts if app.settings else 100
    finrl_cfg = app.settings.evolution.finrl if app.settings else None
    exp = PositionSizingExperiment(
        app.forecast_store,
        min_forecasts=min_n,
        timesteps=finrl_cfg.timesteps if finrl_cfg else 10_000,
        device=finrl_cfg.device if finrl_cfg else "auto",
    )
    result = await exp.run()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"finrl experiment: {result.get('status')} — {result.get('reason', result.get('experiment', ''))}")
    return 0


def _print_analyze_json(result, mode: str) -> None:
    payload = {
        "mode": mode,
        "trace_id": result.trace_id,
        "symbol": result.symbol,
        "regime": result.regime,
        "decision_action": result.decision.action if result.decision else None,
        "intent_type": result.intent.intent_type.value if result.intent else None,
        "event_count": result.event_count,
        "reasoning_steps": result.reasoning_steps,
    }
    if result.report:
        payload["report"] = result.report.model_dump(mode="json")
    print(json.dumps(payload, ensure_ascii=False, indent=2))


def _print_analyze_result(result, mode: str) -> None:
    print(f"mode={mode} trace_id={result.trace_id}")
    print(f"regime={result.regime} events={result.event_count} steps={result.reasoning_steps}")
    if result.decision:
        print(f"decision={result.decision.action} confidence={result.decision.confidence:.2f}")
    if result.intent:
        print(f"intent={result.intent.intent_type.value} (analysis only — use `sig-forge trade` to execute)")


def _print_trade_result(result, as_json: bool, mode: str) -> None:
    if as_json:
        payload = {
            "mode": mode,
            "trace_id": result.trace_id,
            "symbol": result.symbol,
            "regime": result.regime,
            "decision_action": result.decision.action if result.decision else None,
            "intent_type": result.intent.intent_type.value if result.intent else None,
            "message": result.message,
            "event_count": result.event_count,
            "reasoning_steps": result.reasoning_steps,
            "order_success": result.order.success if result.order else None,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        _print_analyze_result(result, mode)
        if result.message:
            print(f"execution: {result.message}")
        if result.order:
            print(f"order success={result.order.success} amount={result.order.amount}")


if __name__ == "__main__":
    sys.exit(main())
