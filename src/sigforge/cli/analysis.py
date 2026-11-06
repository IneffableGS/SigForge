from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from sigforge.contracts.exit_codes import ExitCode

from sigforge.cli.helpers import (
    analysis_app,
    console_safe,
    mode_from_args,
    parse_symbol_list,
    print_analyze_json,
    print_analyze_result,
    print_trade_result,
    symbol_registry,
    tradeable_snapshot,
)
from sigforge.cli.symbol_picker import interactive_pick_symbols

if TYPE_CHECKING:
    from sigforge.core.config.binance_env import BinanceEnvironment


def _resolve_analyze_symbol(args, app) -> str:
    if getattr(args, "symbol", None) and not getattr(args, "pick", False):
        return args.symbol
    picked = interactive_pick_symbols(app, mode="single")
    return picked[0]


def _resolve_watch_symbols(args, app) -> list[str]:
    if args.symbols.strip() and not getattr(args, "pick", False):
        return parse_symbol_list(args.symbols, app)
    return interactive_pick_symbols(app, mode="multi")


def _analyze_profile(args, app) -> str | None:
    """--profile, else analysis.analyze_default_profile (HG-AUDIT-1025-04)."""
    explicit = getattr(args, "profile", None)
    if explicit:
        return explicit
    settings = getattr(app, "settings", None)
    return settings.analysis.analyze_default_profile if settings is not None else None


async def cmd_analyze(args) -> int:
    from sigforge.application.factory import AnalyzeService
    from sigforge.application.watch_progress import make_progress
    from sigforge.layer4_decision.reports.renderer import ReportRenderer
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    symbol = _resolve_analyze_symbol(args, app)
    service = AnalyzeService(app)
    progress = None
    if args.json:
        import sys

        def progress(msg: str) -> None:
            print(msg, file=sys.stderr, flush=True)
    elif not args.brief and not getattr(args, "quiet", False):
        progress = make_progress(enabled=True)
    try:
        result = await service.analyze(
            symbol,
            timeframe=getattr(args, "timeframe", None),
            profile=_analyze_profile(args, app),
            progress=progress,
        )
    except Exception as exc:
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        if isinstance(exc, InsufficientMarketDataError):
            print(f"FAIL: {exc}")
            return 1
        raise

    mode = "paper"

    if args.json:
        print_analyze_json(result, mode)
    elif args.brief:
        if result.report:
            c = result.report.core_conclusion
            line = f"{result.symbol}: {c.bias} / {c.trend} ({c.confidence:.0%}) — {c.one_liner}"
            if result.report.provenance and result.report.provenance.lines:
                from sigforge.layer4_decision.reports.provenance import format_provenance_suffix

                line = f"{line}{format_provenance_suffix(result.report.provenance)}"
            print(line)
        else:
            print(f"{result.symbol}: no report")
    elif result.report:
        md = ReportRenderer.render_markdown(result.report)
        print(md)
    else:
        print_analyze_result(result, mode)

    if getattr(args, "show_tools", False) and result.report:
        printed = False
        for a in result.report.committee.agent_summaries:
            if not a.tool_trace_summary:
                continue
            if not printed:
                print("\n--- tool_trace ---")
                printed = True
            print(f"{a.agent_id}: {a.tool_trace_summary}")

    if args.push and result.report:
        notifier = FeishuNotifier()
        push = notifier.send_report(result.report, ReportRenderer.render_markdown(result.report))
        if not args.json and not args.brief:
            print(f"\n---\nFeishu push: {push}")
    return 0


async def cmd_ask(args) -> int:
    from sigforge.application.ask_service import AskService

    app = analysis_app()
    service = AskService(app)
    result = await service.ask(args.query, symbol=getattr(args, "symbol", None))
    print(console_safe(result.answer))
    return 0


async def cmd_watch(args) -> int:
    from sigforge.application.alerts.watch_service import (
        WatchService,
        format_watch_scan_report,
        resolve_watch_push,
        run_alert_watch_loop,
    )
    from sigforge.application.watch_progress import setup_watch_logging

    app = analysis_app()
    symbols = _resolve_watch_symbols(args, app)
    tf = args.timeframe or (app.settings.default_timeframe if app.settings else "1h")
    push = resolve_watch_push(app, push=args.push)
    verbose = not args.quiet
    trace = getattr(args, "trace", False)
    setup_watch_logging(verbose=verbose, trace=trace)
    interval = app.settings.alerts.poll_interval_sec if app.settings else 1800
    volume_ping_filter = True if getattr(args, "volume_ping_filter", False) else None
    if args.once:
        svc = WatchService(app)
        watch_profile = getattr(args, "profile", None)
        result = await svc.run_once(
            symbols=symbols,
            timeframe=tf,
            push=push,
            verbose=verbose,
            trace=trace,
            force=getattr(args, "force", False),
            profile=watch_profile,
            volume_ping_filter=volume_ping_filter,
        )
        if verbose:
            print(console_safe(format_watch_scan_report(result, timeframe=tf)))
        else:
            print(f"scanned={result.scanned} pushed={result.pushed} alerts={result.alerts}")
        return 0
    print(
        f"开仓提醒守护进程：每 {interval // 60} 分钟扫描 {len(symbols)} 个币种 "
        f"({tf})，飞书推送={'开' if push else '关'}，"
        f"扫描输出={'开' if verbose else '关'}，"
        f"逐步日志={'开 (--trace)' if trace else '关 (加 --trace 看分析管线逐步日志)'}，Ctrl+C 退出"
    )
    if verbose and not trace:
        print("提示：单币种完整分析约 1–3 分钟，首轮扫描结束前会显示预筛/结论；加 --trace 可看分析管线逐步日志。")
    await run_alert_watch_loop(
        app,
        symbols=symbols,
        timeframe=tf,
        push=push,
        verbose=verbose,
        trace=trace,
        force=getattr(args, "force", False),
        profile=getattr(args, "profile", None),
        volume_ping_filter=volume_ping_filter,
    )
    return 0


def cmd_symbols(args) -> int:
    app = analysis_app()
    reg = symbol_registry(app)
    if args.search:
        markets = reg.fetch_markets(search=args.search, limit=args.limit)
        print("\n".join(markets))
    else:
        print("\n".join(reg.list_symbols()))
    return 0


async def cmd_alert_test(args) -> int:
    from sigforge.application.alerts.card_builder import build_alert_markdown
    from sigforge.application.factory import AnalyzeService
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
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


def cmd_serve(args) -> int:
    from sigforge.runtime.single_instance import SingleInstanceLock, lock_summary

    lock = SingleInstanceLock(args.data_dir, runtime="serve")
    if not lock.acquire():
        print(
            f"FAIL: another 'serve' instance is already running on data dir "
            f"{args.data_dir!r} (holder: {lock_summary(lock.holder())}); "
            "refusing to start (single-instance protection)"
        )
        return 1
    try:
        return _serve_impl(args)
    finally:
        lock.release()


def _serve_impl(args) -> int:
    try:
        import uvicorn
    except ImportError:
        print("FAIL: pip install sigforge[api]")
        return 1
    from sigforge.api.app import create_app
    from sigforge.application.factory import build_app

    sf = build_app(
        "paper",
        config_dir=args.config_dir,
        data_dir=args.data_dir,
        with_execution=False,
    )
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


def _serve_trading_validate(config_dir: str, environment: str) -> str | None:
    """Return an error message when the profile cannot host a trading runtime.

    Serve-trading is the execution-enabled runtime for a trading
    profile only. Analysis/observation profiles are fail-closed.
    """

    from sigforge.core.config.settings import load_sigforge_settings

    try:
        settings = load_sigforge_settings(config_dir)
    except Exception as exc:  # noqa: BLE001
        return f"config load failed for {config_dir!r}: {exc}"
    if settings.profile_role != "trading":
        return (
            f"serve-trading requires a trading profile "
            f"(profile_role='trading'); got {settings.profile_role!r}; "
            "analysis/observation profiles are fail-closed for the trading runtime"
        )
    if environment not in {"mainnet", "demo", "testnet"}:
        return (
            f"serve-trading environment must be 'mainnet', 'demo', or 'testnet'; "
            f"got {environment!r}"
        )
    return None


def resolve_serve_trading_environment(
    *,
    env: str | None,
    mode: str | None,
) -> "BinanceEnvironment":
    """Resolve the serve-trading Binance environment (fail-closed).

    ``--env`` is the new first-class selector. ``--mode`` remains a legacy
    alias (live -> mainnet, testnet -> testnet). Both supplied must agree;
    neither supplied fails closed (no default, never defaults to mainnet).
    """

    from sigforge.core.config.binance_env import (
        BinanceEnvironment,
        DeprecatedTestnetError,
        EnvironmentValidationError,
        resolve_binance_environment,
    )

    legacy_mode = mode is not None and str(mode).strip().lower() in {"live", "testnet"}
    if env is not None:
        resolved_env = resolve_binance_environment(env)
    elif legacy_mode:
        resolved_env = resolve_binance_environment(mode, legacy_mode=True)
    else:
        raise EnvironmentValidationError(
            "serve-trading requires an explicit environment: "
            "--env mainnet | demo | testnet "
            "(legacy --mode live|testnet remains supported; no default environment)"
        )

    if legacy_mode and env is not None:
        alias_env = resolve_binance_environment(mode, legacy_mode=True)
        if alias_env is not resolved_env:
            raise EnvironmentValidationError(
                f"serve-trading environment conflict: --env={env!r} vs "
                f"--mode={mode!r} (must agree; use only one selector)"
            )
    if resolved_env is BinanceEnvironment.TESTNET:
        raise DeprecatedTestnetError(
            "classic Binance Futures Testnet (testnet.binancefuture.com) is "
            "retired and fail-closed; use --env demo as the test environment"
        )
    return resolved_env


def cmd_serve_trading(args) -> int:
    """Execution-enabled trading runtime.

    Contract: trading profile required; execution runtime explicitly enabled;
    NO automatic TradeIntent; NO strategy loop; trading only via explicit
    POST /trade / CLI through the existing Risk/Approval/Ledger/OMS chain.

    F-6 exit-code contract: fail-closed refusals exit SAFETY_BLOCK/CONFIG_ERROR
    (NSSM must NOT auto-restart), unexpected crashes exit UNEXPECTED_CRASH
    (NSSM auto-restarts), controlled shutdown exits OK.
    """

    try:
        environment = resolve_serve_trading_environment(
            env=getattr(args, "env", None),
            mode=getattr(args, "mode", None),
        )
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: {exc}")
        return int(ExitCode.CONFIG_ERROR)

    error = _serve_trading_validate(args.config_dir, environment.value)
    if error:
        print(f"FAIL: {error}")
        return int(ExitCode.CONFIG_ERROR)
    from sigforge.runtime.single_instance import SingleInstanceLock, lock_summary

    lock = SingleInstanceLock(
        args.data_dir,
        runtime=f"serve-trading:{environment.value}",
    )
    if not lock.acquire():
        print(
            f"FAIL: another serve-trading instance is already running on data dir "
            f"{args.data_dir!r} (holder: {lock_summary(lock.holder())}); "
            "refusing to start (single-instance protection)"
        )
        return int(ExitCode.SAFETY_BLOCK)
    if environment.value == "mainnet":
        # Production Hardening Phase 3: config-level live gate before any
        # execution app is constructed (fail-closed, never infers live).
        from sigforge.application.live_preflight import (
            render_preflight,
            run_live_preflight,
        )

        result = run_live_preflight(
            config_dir=args.config_dir,
            data_dir=args.data_dir,
            confirm_live=bool(getattr(args, "confirm_live", False)),
        )
        if not result.passed:
            print("FAIL: live preflight gate blocked startup (fail-closed)")
            for line in render_preflight(result):
                print(line)
            return int(ExitCode.SAFETY_BLOCK)
    try:
        return _serve_trading_impl(args, environment)
    except KeyboardInterrupt:
        print("serve-trading: interrupted (clean exit)")
        return int(ExitCode.OK)
    except Exception as exc:  # noqa: BLE001 - unexpected crash contract
        print(
            f"serve-trading: UNEXPECTED CRASH "
            f"(exit={int(ExitCode.UNEXPECTED_CRASH)}): {exc!r}",
            file=sys.stderr,
        )
        return int(ExitCode.UNEXPECTED_CRASH)
    finally:
        lock.release()


def _serve_trading_impl(args, environment) -> int:
    try:
        import uvicorn
    except ImportError:
        print("FAIL: pip install sigforge[api]")
        return int(ExitCode.CONFIG_ERROR)
    from sigforge.api.app import create_app
    from sigforge.application.factory import build_app

    build_mode = (
        "live"
        if environment.value == "mainnet"
        else "testnet"
    )
    try:
        sf = build_app(
            build_mode,
            config_dir=args.config_dir,
            data_dir=args.data_dir,
            with_execution=True,
            environment=environment,
            confirm_live=bool(getattr(args, "confirm_live", False)),
        )
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: serve-trading startup blocked (fail-closed): {exc}")
        return int(ExitCode.CONFIG_ERROR)
    # Pin the runtime mode so /trade cannot switch profiles on the
    # trading service, then run startup recovery (trading profiles only).
    sf._runtime_mode = environment.value
    if getattr(sf.settings, "profile_role", "") == "trading":
        from sigforge.application.trading_runtime import (
            run_trading_startup_recovery,
            write_startup_heartbeat,
        )

        # WP-08D F1: heartbeat must exist before recovery so the watchdog never
        # misclassifies the service as missing during the recovery window.
        write_startup_heartbeat(sf)
        recovery = run_trading_startup_recovery(sf)
        print(
            f"serve-trading startup recovery: phase={recovery['phase']} "
            f"reason={recovery.get('reason', '')}"
        )
        if recovery["phase"] == "blocked":
            print(
                "serve-trading: runtime BLOCKED (fail-closed); "
                "/trade and confirm rejected until recovery succeeds"
            )
    app = create_app(sf, watch_loop=args.watch)
    # operations pages read where the scheduled jobs write, not this runtime's own store (sigforge.api.workspace)
    app.state.workspace_data_dir = Path(getattr(args, "workspace_data_dir", "data"))
    print(f"SigForge Trading Runtime: http://{args.host}:{args.port}/ui/")
    print(
        "serve-trading: execution runtime ENABLED; "
        "NO automatic TradeIntent; NO strategy loop; "
        "trading only via explicit POST /trade / CLI"
    )
    uvicorn.run(app, host=args.host, port=args.port, log_level="info")
    return 0


def cmd_dashboard(args) -> int:
    try:
        from sigforge.tui.app import run_dashboard
    except ImportError:
        print("FAIL: pip install sigforge[dashboard]")
        return 1
    app = analysis_app()
    run_dashboard(app)
    return 0


async def cmd_brief(args) -> int:
    from sigforge.application.brief_service import BriefService

    app = analysis_app()
    text, ok_count = await BriefService(app).brief_with_stats(list(args.symbols))
    print(text)
    if args.push:
        from sigforge.notifications.feishu import FeishuNotifier

        push = FeishuNotifier().send_text(text)
        print(f"\nFeishu push: {push}")
    return 0 if ok_count > 0 else 1


def register_parsers(sub: argparse._SubParsersAction) -> None:
    analyze = sub.add_parser("analyze", help="[主] 分析管线仪表盘：数据→预测→研究→决策（不执行）")
    analyze.add_argument(
        "symbol",
        default=None,
        nargs="?",
        help="交易对；省略则交互选择 Binance 合约 Top10",
    )
    analyze.add_argument(
        "--pick",
        action="store_true",
        help="强制交互选币（忽略 positional symbol）",
    )
    analyze.add_argument("--paper", action="store_true", help="Paper execution profile (data always mainnet)")
    analyze.add_argument("--json", action="store_true", help="JSON output")
    analyze.add_argument("--brief", action="store_true", help="One-line conclusion only")
    analyze.add_argument(
        "--show-tools",
        action="store_true",
        help="Print JSON seat tool_trace summaries",
    )
    analyze.add_argument("--push", action="store_true", help="Push Markdown report to Feishu webhook")
    analyze.add_argument("--timeframe", "-t", default=None, help="K线周期: 1m,5m,15m,1h,4h,1d")
    analyze.add_argument(
        "--profile",
        default=None,
        help="analysis profile 名称；缺省用 analysis.analyze_default_profile（默认配置为 analyze_fast），深度分析用 single_deep / live_credible",
    )

    watch = sub.add_parser("watch", help="开仓提醒守护进程（长期轮询，默认 30 分钟）")
    watch.add_argument(
        "--symbols",
        default="",
        help="逗号分隔；省略则交互选择 Binance 合约 Top10",
    )
    watch.add_argument(
        "--pick",
        action="store_true",
        help="强制交互选币（忽略 --symbols）",
    )
    watch.add_argument("--timeframe", "-t", default=None, help="K线周期，默认 default_timeframe")
    watch.add_argument("--push", action=argparse.BooleanOptionalAction, default=None, help="推送飞书（默认随 alerts.push_channel）")
    watch.add_argument("--once", action="store_true", help="只扫描一轮后退出")
    watch.add_argument("--quiet", action="store_true", help="不输出每轮扫描明细，仅 summary")
    watch.add_argument(
        "--trace",
        action="store_true",
        help="输出分析管线逐步日志（含 fallback 警告）",
    )
    watch.add_argument(
        "--volume-ping-filter",
        action="store_true",
        help="仅分析 volume_ping 命中币种（覆盖 alerts.volume_ping_filter）",
    )
    watch.add_argument(
        "--force",
        action="store_true",
        help="忽略重复信号/冷却/置信度等门禁，仍尝试推送",
    )
    watch.add_argument(
        "--profile",
        default=None,
        help="分析 profile（默认 alerts.watch_profile，即 watch_fast）",
    )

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
    serve.add_argument(
        "--config-dir",
        default="config",
        help="配置目录（默认 config；trading 用 config/soak_demo）",
    )
    serve.add_argument(
        "--data-dir",
        default="data",
        help="数据目录（默认 data；trading 用 data/soak_testnet_v2）",
    )
    serve.add_argument("--no-watch", action="store_true", help="不启动后台开仓提醒轮询")

    serve_trading = sub.add_parser(
        "serve-trading",
        help="WP-08A 生产交易 runtime（启动执行环境，trading profile 专用）",
    )
    serve_trading.add_argument("--host", default="127.0.0.1")
    serve_trading.add_argument("--port", type=int, default=8000)
    serve_trading.add_argument(
        "--mode",
        default=None,
        help="legacy alias: live->mainnet, testnet->DEPRECATED/fail-closed "
        "(prefer --env demo|mainnet)",
    )
    serve_trading.add_argument(
        "--env",
        choices=["mainnet", "demo", "testnet"],
        default=None,
        help="Binance environment (testnet deprecated/fail-closed; "
        "required unless --mode given)",
    )
    serve_trading.add_argument(
        "--confirm-live",
        action="store_true",
        default=False,
        help="explicit live confirmation required for --env mainnet",
    )
    serve_trading.add_argument(
        "--config-dir",
        default="config/soak_demo",
        help="配置目录（必须是 trading profile）",
    )
    serve_trading.add_argument(
        "--data-dir",
        default="data/soak_testnet_v2",
        help="数据目录（默认 data/soak_testnet_v2）",
    )
    serve_trading.add_argument(
        "--workspace-data-dir",
        default="data",
        help="运营页面读取的工作区数据目录（定时任务写入处：实验交易、账户事件、通知、研究；默认 data）",
    )
    serve_trading.add_argument(
        "--watch",
        action="store_true",
        help="可选启动 alert watch 轮询（默认关闭；trading runtime 不默认运行分析轮询）",
    )

    dashboard = sub.add_parser("dashboard", help="终端 TUI 仪表盘 (需 pip install sigforge[dashboard])")
    dashboard.add_argument("--paper", action="store_true")

    brief = sub.add_parser("brief", help="Multi-symbol market brief (analysis only)")
    brief.add_argument("symbols", nargs="*", default=["BTC/USDT", "ETH/USDT"])
    brief.add_argument("--paper", action="store_true")
    brief.add_argument("--push", action="store_true", help="Push to Feishu webhook")

    ask = sub.add_parser(
        "ask",
        help="轻量只读问答（不跑完整分析管线，不交易）；深度分析请用 analyze",
    )
    ask.add_argument("query", help="自然语言问题，例如: BTC funding 怎样")
    ask.add_argument("--symbol", default=None, help="显式交易对，例如 BTC/USDT")

    news = sub.add_parser(
        "news",
        help="按币实时搜网（Gemini grounding）；不进入 analyze，与 RSS digest 分离",
    )
    news.add_argument("symbol", default="BTC/USDT", nargs="?", help="交易对，例如 BTC/USDT")
    news.add_argument("--push", action="store_true", help="推送到飞书文本")
    news.add_argument("--json", action="store_true", help="JSON 输出")


async def cmd_news(args) -> int:
    import json
    from pathlib import Path

    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.intelligence.gemini_grounding import NewsSearchError, search_symbol_news

    settings = load_sigforge_settings(Path("config"))
    ns = settings.news_search
    if not ns.enabled:
        print("FAIL: news_search.enabled=false")
        return 1
    if ns.provider != "gemini_grounding":
        print(f"FAIL: unsupported news_search.provider={ns.provider}")
        return 1
    try:
        result = await search_symbol_news(args.symbol, model_id=ns.model_id)
    except NewsSearchError as exc:
        print(f"FAIL: {exc}")
        return 1
    if args.json:
        print(
            json.dumps(
                {
                    "symbol": result.symbol,
                    "provider": result.provider,
                    "model_id": result.model_id,
                    "query": result.query,
                    "text": result.text,
                    "citations": result.citations,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(console_safe(f"## {result.symbol} 实时新闻（{result.provider} · {result.model_id}）"))
        print(console_safe(result.text))
        if result.citations:
            print("\n来源:")
            for c in result.citations:
                print(console_safe(f"- {c}"))
    if args.push:
        from sigforge.notifications.feishu import FeishuNotifier

        body = f"{result.symbol} 实时新闻\n\n{result.text}"
        push = FeishuNotifier().send_text(body[:3500])
        if not args.json:
            print(f"\nFeishu push: {push}")
    return 0


def dispatch(command: str, args) -> int | None:
    if command == "analyze":
        from sigforge.cli.exit_diagnostics import run_with_exit_diagnostics

        return run_with_exit_diagnostics(cmd_analyze(args))
    if command == "watch":
        return asyncio.run(cmd_watch(args))
    if command == "symbols":
        return cmd_symbols(args)
    if command == "alert-test":
        return asyncio.run(cmd_alert_test(args))
    if command == "serve":
        return cmd_serve(args)
    if command == "serve-trading":
        return cmd_serve_trading(args)
    if command == "dashboard":
        return cmd_dashboard(args)
    if command == "brief":
        return asyncio.run(cmd_brief(args))
    if command == "ask":
        return asyncio.run(cmd_ask(args))
    if command == "news":
        return asyncio.run(cmd_news(args))
    return None
