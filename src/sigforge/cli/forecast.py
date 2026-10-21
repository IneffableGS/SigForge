from __future__ import annotations

import argparse
import asyncio
import json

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

async def cmd_backtest(args) -> int:
    from sigforge.application.backtest_service import BacktestService
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

    app = analysis_app()
    try:
        snapshot = await tradeable_snapshot(app, args.symbol)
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


async def cmd_outcomes(args) -> int:
    from sigforge.layer7_evolution.signal_outcome import SignalOutcomeService

    app = analysis_app()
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


async def cmd_forecast_eval(args) -> int:
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer7_evolution.forecast_outcome import ForecastOutcomeService
    from sigforge.layer7_evolution.prediction_retrain import run_auto_retrain

    app = analysis_app()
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
            snapshot = await tradeable_snapshot(
                app,
                symbol,
                ohlcv_limit=getattr(args, "bars", 300) or 300,
            )
        except InsufficientMarketDataError:
            snapshot = None
        if snapshot and snapshot.ohlcv:
            pred = app.settings.forecast.prediction if app.settings else None
            artifact_dir = getattr(args, "artifact_dir", None) or (pred.artifact_dir if pred else "data/models")
            from sigforge.layer2_forecast.training.manifest import (
                config_fingerprint as manifest_config_fingerprint,
            )

            retrain_cfp = (
                manifest_config_fingerprint(app.settings) if app.settings else ""
            )
            retrain = run_auto_retrain(
                app.forecast_store,
                symbol,
                snapshot.ohlcv,
                artifact_dir=artifact_dir,
                config_fingerprint_value=retrain_cfp,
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


async def backtest_derivative_series(app, symbol: str, bars) -> tuple[list[float] | None, list[float] | None]:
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


async def cmd_forecast_walkforward(args) -> int:
    from sigforge.layer2_forecast.walkforward import ForecastWalkForward
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

    app = analysis_app()
    try:
        snapshot = await tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
    except InsufficientMarketDataError as exc:
        print(f"FAIL: {exc}")
        return 1

    funding_aligned, oi_aligned = await backtest_derivative_series(app, args.symbol, snapshot.ohlcv)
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


async def cmd_forecast_compare_heuristic(args) -> int:
    from sigforge.layer2_forecast.walkforward import ForecastWalkForward
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

    app = analysis_app()
    try:
        snapshot = await tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
    except InsufficientMarketDataError as exc:
        print(f"FAIL: {exc}")
        return 1

    funding_aligned, oi_aligned = await backtest_derivative_series(app, args.symbol, snapshot.ohlcv)
    wf = ForecastWalkForward(app.forecast_engine)
    result = await wf.run(
        args.symbol,
        snapshot.ohlcv,
        horizon=args.horizon,
        min_bars=args.min_bars,
        step=args.step,
        models=["heuristic", "ml-direction"],
        funding_aligned=funding_aligned,
        oi_aligned=oi_aligned,
    )
    heur = result.per_model.get("heuristic", {})
    ml = result.per_model.get("ml-direction", {})
    payload = {
        "symbol": result.symbol,
        "horizon": result.horizon,
        "evaluated": result.evaluated,
        "heuristic": heur,
        "ml_direction": ml,
        "baselines": result.baselines,
        "ml_status": "ready" if ml.get("evaluated") else "missing_artifact",
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"compare-heuristic {result.symbol} horizon={result.horizon} evaluated={result.evaluated}")
        for label, stats in (("heuristic", heur), ("ml-direction", ml)):
            acc = stats.get("direction_accuracy")
            acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
            print(f"  {label}: accuracy={acc_txt} mae={stats.get('mae_return_pct', 0):.2f}%")
        print(f"  ml_status={payload['ml_status']}")
    return 0


def cmd_forecast_train_bootstrap(args) -> int:
    """Train ml-direction artifacts from Hub OHLCV (or synthetic fallback)."""
    from sigforge.layer2_forecast.training.bootstrap import ensure_ml_artifacts, ml_artifacts_present

    app = analysis_app()
    pred = app.settings.forecast.prediction
    artifact_dir = pred.artifact_dir
    if ml_artifacts_present(artifact_dir) and not args.force:
        print(f"ml-direction artifacts already present in {artifact_dir}")
        return 0
    if args.synthetic_only:
        created = ensure_ml_artifacts(app.settings, symbols=[args.symbol])
        print(f"bootstrapped {len(created)} synthetic artifact(s)")
        return 0 if created else 1
    args.horizon = args.horizon
    args.min_bars = min(args.min_bars, 40)
    args.min_train_samples = min(args.min_train_samples, 40)
    args.bars = args.bars
    args.all_horizons = False
    args.joint = False
    return cmd_forecast_train(args)


def cmd_forecast_train(args) -> int:
    from sigforge.application.factory import _feature_store_for
    from sigforge.layer1_data.derivative_history import prepare_backtest_derivatives
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer2_forecast.training.trainer import DirectionTrainer, TrainConfig

    app = analysis_app()

    async def _run():
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        try:
            snapshot = await tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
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
    from sigforge.layer2_forecast.training.manifest import (
        config_fingerprint as manifest_config_fingerprint,
    )

    train_cfp = manifest_config_fingerprint(app.settings)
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
                    config_fingerprint=train_cfp,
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
            from sigforge.layer2_forecast.training.manifest import (
                build_run_manifest,
                save_run_manifest,
            )

            joint_manifest = build_run_manifest(
                symbol=args.symbol,
                horizon=int(horizons[0]),
                settings=app.settings,
                bars=snapshot.ohlcv,
                artifact_paths={"model": result.artifact_path},
                extra_data={"joint": True},
            )
            save_run_manifest(artifact_dir, joint_manifest)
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
                    config_fingerprint=train_cfp,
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

    # Sprint 6: write deterministic run manifests for reproducibility.
    from sigforge.layer2_forecast.training.manifest import write_manifests_for_results

    write_manifests_for_results(
        results,
        bars=snapshot.ohlcv,
        settings=app.settings,
        artifact_dir=artifact_dir,
    )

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


async def cmd_replay_backtest(args) -> int:
    from sigforge.application.replay_backtest import ReplayBacktestService
    from sigforge.application.full_replay_backtest import FullReplayBacktestService
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError
    from sigforge.layer3_scenario.engine import ScenarioEngine

    app = analysis_app()
    try:
        snapshot = await tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
    except InsufficientMarketDataError as exc:
        print(f"FAIL: {exc}")
        return 1

    funding_aligned, oi_aligned = await backtest_derivative_series(app, args.symbol, snapshot.ohlcv)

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


def cmd_forecast_retrain(args) -> int:
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer7_evolution.prediction_retrain import run_auto_retrain_all_horizons

    app = analysis_app()
    if app.forecast_store is None:
        print("forecast store not configured")
        return 1

    async def _bars():
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

        try:
            snapshot = await tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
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


async def cmd_forecast_retrain_scheduler(args) -> int:
    from sigforge.layer7_evolution.retrain_scheduler import run_retrain_scheduler, run_retrain_tick

    app = analysis_app()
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


async def cmd_pnl_backtest(args) -> int:
    from sigforge.application.pnl_backtest import PnlBacktestService
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError
    from sigforge.layer3_scenario.engine import ScenarioEngine

    with_execution = getattr(args, "with_execution", False)
    if not with_execution and args.step < args.horizon:
        # PnL compounding needs non-overlapping windows (see PnlBacktestService.run).
        print(f"FAIL: --step ({args.step}) must be >= --horizon ({args.horizon}); overlapping windows would compound the same bars twice")
        return 1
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
                snapshot = await tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
        except InsufficientMarketDataError as exc:
            print(f"FAIL: {exc}")
            return 1
        if not snapshot.ohlcv:
            print("no OHLCV data")
            return 1
        funding_aligned, oi_aligned = await backtest_derivative_series(app, args.symbol, snapshot.ohlcv)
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

    app = analysis_app()
    try:
        snapshot = await tradeable_snapshot(app, args.symbol, ohlcv_limit=args.bars)
    except InsufficientMarketDataError as exc:
        print(f"FAIL: {exc}")
        return 1

    funding_aligned, oi_aligned = await backtest_derivative_series(app, args.symbol, snapshot.ohlcv)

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


def cmd_forecast_retrain_check(args) -> int:
    from sigforge.layer7_evolution.prediction_retrain import check_retrain_needed

    app = analysis_app()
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
            print("hint: run `sf forecast-train BTC/USDT` to refresh ml-direction artifact")
    return 0


def register_parsers(sub: argparse._SubParsersAction) -> None:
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

    forecast_cmp = sub.add_parser(
        "forecast-compare-heuristic",
        help="[主] 同窗 walkforward 对比 heuristic vs ml-direction",
    )
    forecast_cmp.add_argument("symbol", default="BTC/USDT", nargs="?")
    forecast_cmp.add_argument("--horizon", type=int, default=12)
    forecast_cmp.add_argument("--min-bars", type=int, default=40)
    forecast_cmp.add_argument("--step", type=int, default=6)
    forecast_cmp.add_argument("--bars", type=int, default=200)
    forecast_cmp.add_argument("--json", action="store_true")

    forecast_boot = sub.add_parser(
        "forecast-train-bootstrap",
        help="[主] 从 Hub OHLCV 训练 ml-direction（无 artifact 时）",
    )
    forecast_boot.add_argument("symbol", default="BTC/USDT", nargs="?")
    forecast_boot.add_argument("--horizon", type=int, default=12)
    forecast_boot.add_argument("--min-bars", type=int, default=40)
    forecast_boot.add_argument("--min-train-samples", type=int, default=40)
    forecast_boot.add_argument("--bars", type=int, default=300)
    forecast_boot.add_argument("--force", action="store_true", help="Retrain even if artifacts exist")
    forecast_boot.add_argument("--synthetic-only", action="store_true", help="Use synthetic OHLCV only")
    forecast_boot.add_argument("--json", action="store_true")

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
    forecast_train.add_argument("--with-funding", action=argparse.BooleanOptionalAction, default=None, help="Fetch Binance funding + OI history for extended features")
    forecast_train.add_argument("--artifact-dir", default=None, help="Override forecast.prediction.artifact_dir")
    forecast_train.add_argument("--joint", action="store_true", help="Train a single joint multi-horizon artifact (horizon_norm feature)")
    forecast_train.add_argument("--all-horizons", action="store_true", help="Train artifacts for all configured multi_horizon horizons")
    forecast_train.add_argument("--paper", action="store_true")
    forecast_train.add_argument("--json", action="store_true")

    forecast_retrain = sub.add_parser("forecast-retrain", help="[主] 检查预测质量并在需要时自动重训 ml-direction")
    forecast_retrain.add_argument("symbol", default="BTC/USDT", nargs="?")
    forecast_retrain.add_argument("--bars", type=int, default=300)
    forecast_retrain.add_argument("--min-evaluated", type=int, default=50)
    forecast_retrain.add_argument("--accuracy-threshold", type=float, default=0.52)
    forecast_retrain.add_argument("--artifact-dir", default=None)
    forecast_retrain.add_argument("--paper", action="store_true")
    forecast_retrain.add_argument("--json", action="store_true")

    replay_bt = sub.add_parser("replay-backtest", help="[主] 历史 OHLCV 滚动回放 L2+L4（不执行 L5）")
    replay_bt.add_argument("symbol", default="BTC/USDT", nargs="?")
    replay_bt.add_argument("--horizon", type=int, default=6)
    replay_bt.add_argument("--min-bars", type=int, default=40)
    replay_bt.add_argument("--step", type=int, default=10)
    replay_bt.add_argument("--bars", type=int, default=200, help="OHLCV history length")
    replay_bt.add_argument("--paper", action="store_true")
    replay_bt.add_argument("--full", action="store_true", help="Include L3 research + L3.5 scenario")
    replay_bt.add_argument("--json", action="store_true")

    pnl_bt = sub.add_parser("pnl-backtest", help="[主] L2+L4 历史回放 PnL（含手续费/滑点）")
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

    wf_trust = sub.add_parser(
        "walk-forward",
        help="[P5] Walk-forward backtest reliability check",
    )
    wf_trust.add_argument("symbol", default="BTC/USDT", nargs="?")
    wf_trust.add_argument("--train", type=int, default=100)
    wf_trust.add_argument("--test", type=int, default=50)
    wf_trust.add_argument("--step", type=int, default=25)
    wf_trust.add_argument("--bars", type=int, default=400)
    wf_trust.add_argument("--json", action="store_true")


def dispatch(command: str, args) -> int | None:
    legacy_admin = {
        "backtest": lambda a: asyncio.run(cmd_backtest(a)),
        "outcomes": lambda a: asyncio.run(cmd_outcomes(a)),
        "forecast-eval": lambda a: asyncio.run(cmd_forecast_eval(a)),
        "forecast-retrain-check": cmd_forecast_retrain_check,
        "forecast-retrain-scheduler": lambda a: asyncio.run(cmd_forecast_retrain_scheduler(a)),
    }
    if command in legacy_admin:
        return legacy_admin[command](args)

    primary = {
        "forecast-walkforward": lambda a: asyncio.run(cmd_forecast_walkforward(a)),
        "forecast-compare-heuristic": lambda a: asyncio.run(cmd_forecast_compare_heuristic(a)),
        "forecast-train-bootstrap": cmd_forecast_train_bootstrap,
        "forecast-train": cmd_forecast_train,
        "forecast-retrain": cmd_forecast_retrain,
        "replay-backtest": lambda a: asyncio.run(cmd_replay_backtest(a)),
        "pnl-backtest": lambda a: asyncio.run(cmd_pnl_backtest(a)),
        "walk-forward": lambda a: asyncio.run(cmd_walk_forward(a)),
    }
    if command in primary:
        return primary[command](args)
    return None


async def cmd_walk_forward(args) -> int:
    import json as _json
    from sigforge.application.walk_forward import WalkForwardService
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

    app = analysis_app
    try:
        snap = await app.fetch_market_data(args.symbol, bars=getattr(args, "bars", 400))
    except InsufficientMarketDataError as e:
        print(f"ERROR: {e}")
        return 1
    bars = []
    for b in snap.ohlcv:
        bars.append(b.__dict__ if hasattr(b, "__dict__") else {"open": b.open, "high": b.high, "low": b.low, "close": b.close, "volume": b.volume})
    report = WalkForwardService().run(
        bars, symbol=args.symbol,
        train_size=getattr(args, "train", 100),
        test_size=getattr(args, "test", 50),
        step=getattr(args, "step", 25),
    )
    if getattr(args, "json", False):
        print(_json.dumps(report.to_report(), ensure_ascii=False, indent=2))
    else:
        r = report.to_report()
        print(f"Symbol:          {r['symbol']}")
        print(f"Windows:         {r['windows']}")
        print(f"Mean win rate:   {r['mean_win_rate']:.2%}")
        print(f"Std win rate:    {r['std_win_rate']:.4f}")
        print(f"Passed:          {r['passed']}")
    return 0
