"""SigForge admin ? freqtrade / execution-bridge admin commands (D021 behavior-neutral split)."""

from __future__ import annotations

import json


def analysis_app(*args, **kwargs):
    """Delegate to ``sigforge.cli.admin.analysis_app`` at call time (D021)."""
    from sigforge.cli import admin as _admin

    return _admin.analysis_app(*args, **kwargs)


async def cmd_fill_ingest(args) -> int:
    from pathlib import Path

    from sigforge.application.factory import _resolve_signal_bridge_path
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
    from sigforge.layer5_execution.bridge.store import SignalBridge
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    config_dir = getattr(args, "config_dir", "config/soak_demo")
    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    data_dir.mkdir(parents=True, exist_ok=True)
    # S1-A lightweight path: build only what ingest needs (settings + bridge +
    # evaluation ledger). No full App / Chroma / forecast / hub construction.
    settings = load_sigforge_settings(config_dir)
    bridge = SignalBridge(_resolve_signal_bridge_path(settings, data_dir))
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    svc = FillIngestService(
        bridge,
        ledger,
        bus=None,
        repository=None,
    )
    results = await svc.ingest_pending_async()
    if args.json:
        print(json.dumps({"ingested": len(results), "results": results}, ensure_ascii=False, indent=2))
    else:
        print(f"fill-ingest: processed={len(results)}")
        for row in results:
            print(
                f"  fill_id={row['fill_id']} trace={row['trace_id']} "
                f"status={row['status']} alpha_bps={row.get('alpha_bps')}"
            )
    return 0


def _freqtrade_health_ok(settings) -> bool | None:
    try:
        from sigforge.application.freqtrade_worker import bridge_health

        return bool(bridge_health(settings=settings).get("ok"))
    except Exception:
        return None


def cmd_freqtrade_backtest(args) -> int:
    from sigforge.application.freqtrade_worker import run_freqtrade_backtest

    return run_freqtrade_backtest(
        config=getattr(args, "config", None),
        timerange=getattr(args, "timerange", None),
    )


def cmd_freqtrade_health(args) -> int:
    from sigforge.application.freqtrade_worker import bridge_health
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings()
    report = bridge_health(settings=settings)
    print(f"bridge_path={report['bridge_path']}")
    print(f"bridge_exists={report['bridge_exists']}")
    print(f"pending_count={report['pending_count']}")
    if report.get("process_mode"):
        print(f"process_mode={report['process_mode']}")
    if report.get("external_process"):
        print("note: execution.freqtrade.process=external — manage Freqtrade process yourself")
    if error := report.get("error"):
        print(f"error={error}")
        return 1
    return 0 if report.get("ok") else 1


def cmd_freqtrade_start(args) -> int:
    from sigforge.application.freqtrade_worker import format_freqtrade_start_command
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings()
    testnet = getattr(args, "testnet", False)
    live = getattr(args, "live", False)
    if testnet and live:
        print("choose one of --testnet or --live")
        return 1
    mode = "testnet" if testnet else "live"
    cmd = format_freqtrade_start_command(settings, testnet=testnet)
    print(f"# Run from repo root ({mode}):")
    print(cmd)
    return 0


async def cmd_ft_sync_whitelist(args) -> int:
    from sigforge.application.whitelist_sync import sync_whitelist_from_profile

    app = analysis_app()
    snapshot = await sync_whitelist_from_profile(
        app,
        profile=args.profile,
        timeframe=getattr(args, "timeframe", None),
        top=args.top,
        with_daily=getattr(args, "with_daily", False),
        apply_config=getattr(args, "apply_config", False),
    )
    if args.json:
        print(json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"whitelist updated profile={snapshot.profile} count={len(snapshot.entries)}")
        for entry in snapshot.entries:
            score = entry.composite_score if entry.composite_score is not None else 0.0
            print(f"  {entry.symbol:16} {entry.pair:20} score={score:+.4f}")
    return 0


async def cmd_freqtrade_export(args) -> int:
    from sigforge.application.freqtrade_export import export_freqtrade_signals, write_freqtrade_export
    from sigforge.application.factory import AnalyzeService

    app = analysis_app()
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


async def cmd_finrl_experiment(args) -> int:
    from sigforge.layer7_evolution.rl.experiment import PositionSizingExperiment

    app = analysis_app()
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
