from __future__ import annotations

import argparse
import asyncio
import json
import sys


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="sig-forge",
        description="SigForge Analysis OS — analyze · forecast-walkforward · trade (+ admin tools)",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    analyze = sub.add_parser("analyze", help="[主] L1→L4 分析仪表盘（不执行）")
    analyze.add_argument("symbol", default="BTC/USDT", nargs="?", help="Trading pair")
    analyze.add_argument("--paper", action="store_true", help="Paper execution profile (data always mainnet)")
    analyze.add_argument("--json", action="store_true", help="JSON output")
    analyze.add_argument("--brief", action="store_true", help="One-line conclusion only")
    analyze.add_argument("--push", action="store_true", help="Push Markdown report to Feishu webhook")

    trade = sub.add_parser("trade", help="[主] L1→L4 后提交 TradeIntent 到 L5")
    trade.add_argument("symbol", default="BTC/USDT", nargs="?", help="Trading pair")
    trade.add_argument("--paper", action="store_true", help="Paper mode (default)")
    trade.add_argument("--testnet", action="store_true", help="Execute on Binance testnet (analysis data stays mainnet)")
    trade.add_argument("--confirm", action="store_true", help="Auto-confirm pending approval")
    trade.add_argument("--dry-run", action="store_true", help="Risk pre-check only; no orders or approvals")
    trade.add_argument("--json", action="store_true", help="JSON output")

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
    replay_bt.add_argument("--json", action="store_true")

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
    if args.command == "trade":
        return asyncio.run(_cmd_trade(args))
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
    if args.command == "replay-backtest":
        return asyncio.run(_cmd_replay_backtest(args))
    if args.command == "leaderboard":
        return asyncio.run(_cmd_leaderboard(args))
    if args.command == "doctor":
        return asyncio.run(_cmd_doctor(args))
    return 1


def _register_admin_parsers(parent, *, legacy: bool = False) -> None:
    prefix = "(legacy) use `sig-forge admin ...` — " if legacy else ""
    backtest = parent.add_parser(
        "backtest",
        help=f"{prefix}Trend-rule backtest on OHLCV",
    )
    backtest.add_argument("symbol", default="BTC/USDT", nargs="?")
    backtest.add_argument("--json", action="store_true")

    outcomes = parent.add_parser("outcomes", help=f"{prefix}Evaluate pending signal outcomes")
    outcomes.add_argument("--paper", action="store_true")
    outcomes.add_argument("--json", action="store_true")

    forecast_eval = parent.add_parser("forecast-eval", help=f"{prefix}Evaluate pending L2 forecasts")
    forecast_eval.add_argument("--paper", action="store_true")
    forecast_eval.add_argument("--json", action="store_true")

    leaderboard = parent.add_parser("leaderboard", help=f"{prefix}Agent win-rate leaderboard")
    leaderboard.add_argument("--regime", default=None)
    leaderboard.add_argument("--paper", action="store_true")

    doctor = parent.add_parser("doctor", help=f"{prefix}Testnet API & data connectivity")
    doctor.add_argument("--testnet", action="store_true", default=True)
    doctor.add_argument("symbol", default="BTC/USDT", nargs="?")
    doctor.add_argument("--json", action="store_true")

    freqtrade = parent.add_parser("freqtrade-export", help=f"{prefix}Export analyze signal as Freqtrade JSON")
    freqtrade.add_argument("symbol", default="BTC/USDT", nargs="?")
    freqtrade.add_argument("--paper", action="store_true")
    freqtrade.add_argument("--out", default="data/freqtrade_signal.json")

    finrl = parent.add_parser("finrl-experiment", help=f"{prefix}Gated FinRL position-sizing experiment")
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
    return "testnet" if getattr(args, "testnet", False) else "paper"


def _analysis_app():
    """Analysis commands always use mainnet market data (Option A)."""
    from sigforge.application.factory import build_app

    return build_app("paper", with_execution=False)


async def _cmd_analyze(args) -> int:
    from sigforge.application.factory import AnalyzeService
    from sigforge.layer4_decision.reports.renderer import ReportRenderer
    from sigforge.notifications.feishu import FeishuNotifier

    app = _analysis_app()
    service = AnalyzeService(app)
    result = await service.analyze(args.symbol)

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


async def _cmd_trade(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.application.trade_service import TradeService

    mode = _mode_from_args(args)
    app = build_app(mode, with_execution=True)
    service = TradeService(app)
    result = await service.trade(
        args.symbol,
        auto_confirm=args.confirm,
        dry_run=args.dry_run,
    )
    _print_trade_result(result, args.json, mode)
    return 0


async def _cmd_brief(args) -> int:
    from sigforge.application.brief_service import BriefService
    from sigforge.notifications.feishu import FeishuNotifier

    app = _analysis_app()
    text = await BriefService(app).brief(list(args.symbols))
    print(text)
    if args.push:
        push = FeishuNotifier().send_text(text)
        print(f"\nFeishu push: {push}")
    return 0


async def _cmd_backtest(args) -> int:
    from sigforge.application.backtest_service import BacktestService

    app = _analysis_app()
    snapshot = await app.hub.get_snapshot(
        __import__("sigforge.layer1_data.models", fromlist=["SnapshotQuery"]).SnapshotQuery(
            symbol=args.symbol,
        ),
        publish=False,
    )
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
    if args.json:
        print(json.dumps({"results": results, "summary": summary}, ensure_ascii=False, indent=2))
    else:
        acc = summary.get("direction_accuracy")
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        print(f"evaluated {len(results)} pending forecasts")
        print(
            f"direction accuracy: {acc_txt} "
            f"({summary.get('total_evaluated', 0)} evaluated / {summary.get('total_recorded', 0)} recorded)"
        )
    return 0


async def _cmd_forecast_walkforward(args) -> int:
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer2_forecast.walkforward import ForecastWalkForward

    app = _analysis_app()
    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol=args.symbol, ohlcv_limit=args.bars),
        publish=False,
    )
    if not snapshot.ohlcv:
        print("no OHLCV data")
        return 1

    wf = ForecastWalkForward(app.forecast_engine)
    result = await wf.run(
        args.symbol,
        snapshot.ohlcv,
        horizon=args.horizon,
        min_bars=args.min_bars,
        step=args.step,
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


async def _cmd_replay_backtest(args) -> int:
    from sigforge.application.replay_backtest import ReplayBacktestService
    from sigforge.layer1_data.models import SnapshotQuery

    app = _analysis_app()
    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol=args.symbol, ohlcv_limit=args.bars),
        publish=False,
    )
    if not snapshot.ohlcv:
        print("no OHLCV data")
        return 1

    svc = ReplayBacktestService(app.forecast_engine, app.decision)
    result = await svc.run(
        args.symbol,
        snapshot.ohlcv,
        horizon=args.horizon,
        min_bars=args.min_bars,
        step=args.step,
    )
    if args.json:
        payload = {
            "symbol": result.symbol,
            "horizon": result.horizon,
            "evaluated": result.evaluated,
            "aligned": result.aligned,
            "alignment_rate": result.alignment_rate,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        rate = result.alignment_rate
        rate_txt = f"{rate:.1%}" if rate is not None else "n/a"
        print(
            f"replay-backtest {result.symbol} horizon={result.horizon} "
            f"evaluated={result.evaluated} alignment_rate={rate_txt}"
        )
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


async def _cmd_doctor(args) -> int:
    from sigforge.application.connectivity import probe_testnet_connectivity

    report = await probe_testnet_connectivity(symbol=args.symbol)
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if report.get("ok"):
            print(f"OK testnet connectivity symbol={report['symbol']}")
            print(f"  ohlcv_bars={report['ohlcv_bars']} last_close={report['last_close']}")
            print(f"  funding={report['funding_rate']} oi={report['open_interest']} fgi={report['fear_greed_index']}")
        else:
            print(f"FAIL: {report.get('error')}")
            return 1
    return 0 if report.get("ok") else 1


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
    exp = PositionSizingExperiment(app.forecast_store, min_forecasts=min_n)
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
