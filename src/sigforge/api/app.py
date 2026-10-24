from __future__ import annotations

import asyncio
import inspect
import logging
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, PlainTextResponse, Response
from pydantic import BaseModel, Field

from sigforge.application.backtest_service import BacktestService
from sigforge.api.frontend_bridge import mount_frontend
from sigforge.application.brief_service import BriefService
from sigforge.application.factory import AnalyzeService, SigForgeApp, build_app
from sigforge.application.trade_service import TradeService
from sigforge.application.production_evidence import build_production_evidence_provider
from sigforge.application.notebook_export import build_notebook_payload
from sigforge.layer0_universe.service import UniverseService
from sigforge.application.universe_helpers import symbol_registry_for, universe_service_for
from sigforge import __version__
from sigforge.api.auth import install_api_auth
from sigforge.layer4_decision.reports.renderer import ReportRenderer
from sigforge.layer7_evolution.leaderboard import AgentLeaderboard
from sigforge.layer7_evolution.signal_outcome import SignalOutcomeService
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.notifications.feishu import FeishuNotifier

logger = logging.getLogger(__name__)


def should_run_serve_fill_ingest(settings: Any, evaluation_ledger: Any) -> bool:
    """Serve background fill-ingest only for the freqtrade execution backend
    with an evaluation ledger (Sprint 2A isolation gate)."""
    if settings is None or evaluation_ledger is None:
        return False
    return getattr(settings.execution, "backend", None) == "freqtrade"


def _market_data_http_error(exc: Exception) -> None:
    from sigforge.application.layer_health import LayerHealthError
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

    if isinstance(exc, InsufficientMarketDataError):
        raise HTTPException(
            status_code=503,
            detail={
                "error": str(exc),
                "symbol": exc.symbol,
                "ohlcv_bars": exc.ohlcv_bars,
                "min_bars": exc.min_bars,
            },
        ) from exc
    if isinstance(exc, LayerHealthError):
        raise HTTPException(
            status_code=503,
            detail={
                "error": str(exc),
                "layer": exc.layer,
                "layer_health": exc.report.model_dump(mode="json"),
            },
        ) from exc
    raise exc


class AnalyzeRequest(BaseModel):
    symbol: str = "BTC/USDT"
    timeframe: str = "1h"
    mode: str = Field(default="paper", pattern="^(paper|testnet)$")
    horizon: int = Field(default=6, ge=1, le=48)
    format: str = Field(default="json", pattern="^(json|markdown)$")
    push_feishu: bool = False
    push_alert: bool = False
    profile: str | None = None


class WatchRequest(BaseModel):
    symbols: list[str] = Field(default_factory=list)
    timeframe: str = "1h"
    push: bool = False
    force: bool = False


class FavoriteRequest(BaseModel):
    symbol: str
    add: bool = True


class TradeRequest(BaseModel):
    symbol: str = "BTC/USDT"
    mode: str = Field(default="paper", pattern="^(paper|testnet|live|demo)$")
    auto_confirm: bool = False
    dry_run: bool = False
    horizon: int = Field(default=6, ge=1, le=48)
    strategy_decision_id: str | None = None


class TradeConfirmRequest(BaseModel):
    approval_id: str


class TradeRejectRequest(BaseModel):
    approval_id: str
    reason: str = "用户拒绝"


class BriefRequest(BaseModel):
    symbols: list[str] = Field(default_factory=lambda: ["BTC/USDT", "ETH/USDT"])
    mode: str = Field(default="paper", pattern="^(paper|testnet)$")
    push_feishu: bool = False


class ScanRequest(BaseModel):
    profile: str | None = None
    timeframe: str = "1h"
    dry_run: bool = True
    top: int | None = None
    with_daily: bool = True
    sync_whitelist: bool = False
    apply_ft_config: bool = False


class ForecastTrainRequest(BaseModel):
    symbol: str = "BTC/USDT"
    horizon: int = Field(default=12, ge=1, le=48)
    bars: int = Field(default=300, ge=50, le=1000)
    joint: bool = False
    all_horizons: bool = False


class ForecastWalkforwardRequest(BaseModel):
    symbol: str = "BTC/USDT"
    horizon: int = Field(default=12, ge=1, le=48)
    bars: int = Field(default=200, ge=50, le=1000)


def create_app(
    app_state: SigForgeApp | None = None,
    *,
    mode: str = "paper",
    watch_loop: bool = False,
    api_key: str | None = None,
) -> FastAPI:
    sf = app_state or build_app(mode, with_execution=False)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        watch_task: asyncio.Task | None = None
        fill_task: asyncio.Task | None = None
        heartbeat_task: asyncio.Task | None = None
        ledger_task: asyncio.Task | None = None
        heal_task: asyncio.Task | None = None
        fill_recovery_task: asyncio.Task | None = None
        risk_task: asyncio.Task | None = None
        # T3-B R1: minimal task lifecycle observability (no scheduler).
        from sigforge.application.task_registry import TaskRegistry

        registry = TaskRegistry()

        def _observe(name: str, task: asyncio.Task) -> None:
            if task.cancelled():
                registry.stop(name)
            elif task.exception() is not None:
                registry.fail(name, task.exception())
            else:
                # T3-C: a normal completion while the task was expected to keep
                # running is silent death (loop exited unexpectedly).
                registry.dead(name)

        def _launch(name: str, owner: str, cadence_sec: int, coro) -> asyncio.Task:
            try:
                task = asyncio.create_task(coro)
            except Exception as exc:  # noqa: BLE001 - creation failure observed
                registry.register(name, owner=owner, cadence_sec=cadence_sec)
                registry.fail_start(name, exc)
                raise
            registry.register(name, owner=owner, cadence_sec=cadence_sec)
            task.add_done_callback(lambda t, n=name: _observe(n, t))
            return task

        alerts = sf.settings.alerts if sf.settings else None
        if watch_loop and alerts and alerts.enabled and alerts.run_on_serve:
            from sigforge.application.alerts.watch_service import run_alert_watch_loop

            watch_task = _launch(
                "alert_watch", "watch_service",
                int(alerts.poll_interval_sec or 300),
                run_alert_watch_loop(sf),
            )
            logger.info(
                "serve: background alert watch enabled (every %s min)",
                alerts.poll_interval_sec // 60,
            )
        if should_run_serve_fill_ingest(sf.settings, sf.evaluation_ledger):
            from sigforge.application.factory import build_fill_ingest_service

            async def run_fill_ingest_loop() -> None:
                svc = build_fill_ingest_service(sf)
                if svc is None:
                    return
                interval = sf.settings.execution.freqtrade.heartbeat_sec
                while True:
                    try:
                        results = await svc.ingest_pending_async()
                        if results:
                            logger.info("serve: fill-ingest processed %s fills", len(results))
                    except Exception:
                        logger.exception("serve: fill-ingest tick failed")
                    await asyncio.sleep(interval)

            fill_task = _launch(
                "fill_ingest", "fill_ingest_service",
                int(sf.settings.execution.freqtrade.heartbeat_sec or 30),
                run_fill_ingest_loop(),
            )
            logger.info(
                "serve: background fill ingest enabled (every %ss)",
                sf.settings.execution.freqtrade.heartbeat_sec,
            )
        from sigforge.application.runtime_health import build_heartbeat_payload, write_heartbeat

        data_dir = getattr(sf, "data_dir", None)
        if data_dir is not None:
            heartbeat_path = data_dir / "health" / "sigforge_heartbeat.json"

            async def _heartbeat_loop() -> None:
                while True:
                    try:
                        write_heartbeat(build_heartbeat_payload(sf), heartbeat_path)
                    except Exception:  # noqa: BLE001
                        logger.exception("serve: heartbeat write failed")
                        registry.exception("heartbeat")
                    else:
                        registry.tick("heartbeat")
                    await asyncio.sleep(10)

            heartbeat_task = _launch(
                "heartbeat", "runtime_health", 10, _heartbeat_loop()
            )
            logger.info("serve: heartbeat enabled -> %s", heartbeat_path)
        from sigforge.application.trading_runtime import (
            run_periodic_ledger_reconciliation,
            run_periodic_fill_recovery,
            should_run_fill_recovery,
            should_run_ledger_reconciliation,
        )

        if should_run_ledger_reconciliation(sf):
            interval = max(
                10,
                int(sf.settings.execution.ledger_reconcile_interval_sec),
            )
            ledger_task = _launch(
                "periodic_ledger_reconciliation", "trading_runtime", interval,
                run_periodic_ledger_reconciliation(
                    sf, interval_sec=interval, registry=registry,
                    task_name="periodic_ledger_reconciliation",
                ),
            )
            logger.info(
                "serve-trading: periodic ledger reconciliation enabled (every %ss)",
                interval,
            )
        if should_run_fill_recovery(sf):
            # T3-B R2: fill recovery cadence is independent of the ledger
            # reconciliation interval (no shared local scope).
            fill_interval = max(60, 300)
            fill_recovery_task = _launch(
                "periodic_fill_recovery", "trading_runtime", fill_interval,
                run_periodic_fill_recovery(
                    sf, interval_sec=fill_interval, registry=registry,
                    task_name="periodic_fill_recovery",
                ),
            )
            logger.info(
                "serve-trading: periodic fill recovery enabled (every %ss)",
                interval,
            )
        from sigforge.application.trading_runtime import (
            run_periodic_truth_healing,
            should_run_truth_healing,
        )

        if should_run_truth_healing(sf):
            heal_task = _launch(
                "periodic_truth_healing", "trading_runtime", 300,
                run_periodic_truth_healing(
                    sf, registry=registry, task_name="periodic_truth_healing"
                ),
            )
            logger.info(
                "serve-trading: truth healing enabled "
                "(every %ss, max %s/hour)",
                300,
                3,
            )
        from sigforge.application.trading_runtime import (
            run_periodic_risk_halting,
            should_run_risk_halting,
        )

        if should_run_risk_halting(sf):
            risk_interval = max(
                10,
                int(sf.settings.execution.risk_check_interval_sec),
            )
            risk_task = _launch(
                "periodic_risk_halting", "trading_runtime", risk_interval,
                run_periodic_risk_halting(
                    sf, interval_sec=risk_interval, registry=registry,
                    task_name="periodic_risk_halting",
                ),
            )
            logger.info(
                "serve-trading: periodic risk halting enabled (every %ss)",
                risk_interval,
            )
        yield
        # T3-B shutdown evidence: mark stopping BEFORE cancelling tasks.
        try:
            if data_dir is not None:
                write_heartbeat(
                    build_heartbeat_payload(sf, process_status="stopping"),
                    data_dir / "health" / "sigforge_heartbeat.json",
                )
        except Exception:  # noqa: BLE001 - shutdown evidence must never break exit
            logger.exception("serve: stopping heartbeat write failed")
        for name in (
            "alert_watch", "fill_ingest", "heartbeat",
            "periodic_ledger_reconciliation", "periodic_truth_healing",
            "periodic_fill_recovery", "periodic_risk_halting",
        ):
            registry.stop(name)
        for task in (
            watch_task,
            fill_task,
            heartbeat_task,
            ledger_task,
            heal_task,
            fill_recovery_task,
            risk_task,
        ):
            if task is not None:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

    app = FastAPI(title="SigForge API", version=__version__, lifespan=lifespan)
    app.state.sf = sf

    def _symbol_registry() -> Any:
        return symbol_registry_for(app.state.sf)

    def _universe_service() -> Any:
        return universe_service_for(app.state.sf)

    def _rebuild(mode_name: str, *, execution: bool) -> None:
        if app.state.sf.mode != mode_name or (
            execution and app.state.sf.intent_handler is None
        ):
            app.state.sf = build_app(mode_name, with_execution=execution)

    @app.get("/health")
    async def health() -> dict:
        # Phase 4: enrich with execution-plane ops signals; NEVER 500 (fall back).
        base = {"status": "ok", "service": "sigforge", "mode": app.state.sf.mode}
        try:
            sf = app.state.sf
            repo = getattr(sf, "repository", None)
            from sigforge.application.runtime_health import (
                build_heartbeat_payload,
                compute_health_status,
                heartbeat_age_sec,
            )

            payload = build_heartbeat_payload(sf)
            health_status = compute_health_status(payload)
            base["health_status"] = health_status
            base["process"] = {
                "pid": payload.pid,
                "uptime_sec": payload.uptime_sec,
                "heartbeat_age_sec": round(heartbeat_age_sec(payload), 1),
                "service_instance_id": payload.service_instance_id,
            }
            base["profile"] = {"profile_role": payload.profile_role}
            base["runtime"] = {
                "mode": payload.runtime_mode,
                "git_revision": payload.git_revision,
                "started_at": payload.started_at,
            }
            base["runtime"]["environment"] = payload.binance_environment
            from sigforge.application.trading_runtime import (
                evaluate_trading_runtime_state,
            )

            if payload.profile_role == "trading" and repo is not None:
                runtime_state = evaluate_trading_runtime_state(repo)
                base["runtime"]["phase"] = runtime_state.phase
                if runtime_state.phase == "blocked":
                    base["runtime"]["recovery_error"] = runtime_state.recovery_error
            else:
                base["runtime"]["phase"] = "analysis"
            base["safety"] = {
                "safety_state": payload.safety_state,
                "truth_status": payload.truth_status,
            }
            base["approval"] = {"pending_count": payload.pending_approval_count}
            base["binance"] = {
                "environment": payload.binance_environment,
                "endpoint": payload.binance_endpoint,
                "credential_source": payload.credential_source,
                "credential_fingerprint": payload.credential_fingerprint,
            }
            if repo is not None:
                truth = repo.load_execution_truth_state()
                if truth is not None:
                    base["truth_verified"] = bool(truth.get("truth_verified"))
                try:
                    from sigforge.layer5_execution.safety.machine import (
                        SafetyStateMachine,
                    )

                    base["safety_state"] = str(SafetyStateMachine(repo).state.value)
                except Exception:  # noqa: BLE001
                    pass
                ops_raw = repo.get_state("ops_health", "")
                if ops_raw:
                    import json as _json

                    try:
                        ops = _json.loads(ops_raw)
                        base["ops_score"] = ops.get("score")
                        base["block_open"] = bool(ops.get("block_open"))
                    except (ValueError, TypeError):
                        pass
        except Exception:  # noqa: BLE001
            return {"status": "ok", "service": "sigforge", "mode": app.state.sf.mode}
        return base

    @app.get("/metrics")
    async def metrics() -> Response:
        from sigforge.api.metrics import render_metrics_prometheus

        body = render_metrics_prometheus(app.state.sf)
        return PlainTextResponse(
            body.decode("utf-8"),
            media_type="text/plain; version=0.0.4",
        )

    @app.post("/analyze")
    async def analyze(body: AnalyzeRequest) -> Any:
        _rebuild(body.mode, execution=False)
        service = AnalyzeService(app.state.sf)
        try:
            result = await service.analyze(
                body.symbol,
                horizon=body.horizon,
                timeframe=body.timeframe,
                profile=body.profile,
            )
        except Exception as exc:
            _market_data_http_error(exc)
        if body.format == "markdown" and result.report:
            md = ReportRenderer.render_markdown(result.report)
            if body.push_feishu and result.report:
                FeishuNotifier().send_report(result.report, md)
            return PlainTextResponse(md, media_type="text/markdown")
        payload = {
            "mode": app.state.sf.mode,
            "trace_id": result.trace_id,
            "symbol": result.symbol,
            "regime": result.regime,
            "decision_action": result.decision.action if result.decision else None,
            "intent_type": result.intent.intent_type.value if result.intent else None,
            "event_count": result.event_count,
            "reasoning_steps": result.reasoning_steps,
            "report": result.report.model_dump(mode="json") if result.report else None,
            "layer_health": (
                result.layer_health.model_dump(mode="json") if result.layer_health else None
            ),
        }
        if body.push_feishu and result.report:
            FeishuNotifier().send_report(result.report, ReportRenderer.render_markdown(result.report))
        if body.push_alert and result.report and result.decision:
            from sigforge.application.alerts.card_builder import build_alert_markdown

            action = result.decision.action
            if action in {"open_long", "open_short"}:
                md = build_alert_markdown(result.report, action=action, timeframe=body.timeframe)
                FeishuNotifier().send_alert(md, symbol=body.symbol, action=action)
        return payload

    @app.get("/ohlcv")
    async def ohlcv(symbol: str, timeframe: str = "1h", limit: int = 100) -> dict[str, Any]:
        from sigforge.layer1_data.snapshot_guard import resolve_min_ohlcv_bars

        snap = await app.state.sf.hub.get_snapshot(
            SnapshotQuery(symbol=symbol, timeframe=timeframe, ohlcv_limit=limit),
            publish=False,
            require_min_bars=min(10, resolve_min_ohlcv_bars(app.state.sf.settings)),
        )
        return {
            "symbol": symbol,
            "timeframe": timeframe,
            "bars": [b.model_dump(mode="json") for b in snap.ohlcv],
        }

    @app.get("/symbols")
    async def symbols_list() -> dict[str, Any]:
        reg = _symbol_registry()
        return {"watchlist": reg.list_symbols(), "favorites": reg.favorites()}

    @app.get("/markets")
    async def markets_list(
        search: str = "",
        limit: int = 50,
        offset: int = 0,
        mode: str | None = None,
    ) -> dict[str, Any]:
        svc = _universe_service()
        result = svc.list_symbols(search=search, limit=limit, offset=offset, mode=mode)
        return result.model_dump()

    @app.get("/universe/exchanges")
    async def universe_exchanges() -> dict[str, Any]:
        return UniverseService.exchanges_payload()

    @app.get("/universe/symbols")
    async def universe_symbols(
        search: str = "",
        limit: int = 50,
        offset: int = 0,
        mode: str | None = None,
    ) -> dict[str, Any]:
        svc = _universe_service()
        return svc.list_symbols(search=search, limit=limit, offset=offset, mode=mode).model_dump()

    @app.post("/universe/refresh")
    async def universe_refresh() -> dict[str, Any]:
        svc = _universe_service()
        symbols = svc.refresh()
        return {"count": len(symbols), "symbols": symbols[:50]}

    @app.get("/universe/stats")
    async def universe_stats() -> dict[str, Any]:
        svc = _universe_service()
        return svc.stats().model_dump()

    @app.get("/universe/config")
    async def universe_config() -> dict[str, Any]:
        u = app.state.sf.settings.universe
        return u.model_dump()

    @app.post("/scan")
    async def scan_market(body: ScanRequest) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.application.whitelist_sync import get_whitelist_syncer

        engine = FactorEngine(app.state.sf)
        result = await engine.scan(
            profile=body.profile,
            timeframe=body.timeframe,
            dry_run=body.dry_run,
            top=body.top,
            with_daily=body.with_daily,
            sync_whitelist=body.sync_whitelist,
            apply_ft_config=body.apply_ft_config,
            whitelist_sync=get_whitelist_syncer() if body.sync_whitelist else None,
        )
        return result.model_dump()

    @app.get("/factor/registry")
    async def factor_registry_api() -> dict[str, Any]:
        from sigforge.layer2_factor.catalog import catalog_rows

        return {"factors": catalog_rows(), "source": "layer2_factor.catalog"}

    @app.get("/factor/rank")
    async def factor_rank_api(
        profile: str | None = None,
        timeframe: str | None = None,
        top: int = 30,
        limit: int | None = None,
        with_daily: bool = False,
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.profiles import resolve_profile

        engine = FactorEngine(app.state.sf)
        prof = resolve_profile(app.state.sf.settings, profile)
        symbols = engine._resolve_symbols(prof)  # noqa: SLF001
        if limit:
            symbols = symbols[:limit]
        tf = timeframe or app.state.sf.settings.factor_lab.default_timeframe
        tier = "all" if with_daily and any(s in prof.factor_sets for s in ("onchain", "news")) else "fast"
        ts, panel = await engine.compute(symbols, profile=prof, timeframe=tf, tier=tier)
        ranked = engine.rank(
            panel,
            profile_name=profile or app.state.sf.settings.analysis.default_profile,
            profile=prof,
            ts=ts,
            timeframe=tf,
            top=top,
        )
        return ranked.model_dump()

    @app.get("/factor/ic")
    async def factor_ic_api(
        factor_id: str | None = None,
        horizon: str = "4h",
        window: str = "30d",
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.ic import compute_ic_from_store

        window_days = max(1, int(window.rstrip("dD")))
        engine = FactorEngine(app.state.sf)
        fid = factor_id or "return_7d"
        res = compute_ic_from_store(
            engine.store,
            exchange=app.state.sf.settings.universe.exchange,
            factor_id=fid,
            horizon=horizon,
            window_days=window_days,
        )
        return res.model_dump()

    @app.get("/factor/ic/summary")
    async def factor_ic_summary(
        profile: str | None = None,
        horizon: str = "4h",
        window: str = "30d",
        limit: int = 12,
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.ic import compute_ic_from_store
        from sigforge.layer2_factor.profiles import resolve_profile
        from sigforge.layer2_factor.registry import factor_ids_for_sets

        window_days = max(1, int(window.rstrip("dD")))
        engine = FactorEngine(app.state.sf)
        prof = resolve_profile(app.state.sf.settings, profile)
        factor_ids = factor_ids_for_sets(prof.factor_sets)[:limit]
        rows = []
        for fid in factor_ids:
            res = compute_ic_from_store(
                engine.store,
                exchange=app.state.sf.settings.universe.exchange,
                factor_id=fid,
                horizon=horizon,
                window_days=window_days,
            )
            rows.append(res.model_dump())
        return {
            "profile": profile or app.state.sf.settings.analysis.default_profile,
            "horizon": horizon,
            "window_days": window_days,
            "factors": rows,
        }

    @app.get("/factor/report")
    async def factor_report_api(
        factor_id: str = "return_7d",
        horizon: str = "4h",
        window: str = "30d",
        ic_series: bool = False,
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.research import build_factor_report

        window_days = max(1, int(window.rstrip("dD")))
        engine = FactorEngine(app.state.sf)
        report = build_factor_report(
            engine.store,
            exchange=app.state.sf.settings.universe.exchange,
            factor_id=factor_id,
            horizon=horizon,
            window_days=window_days,
            include_ic_series=ic_series,
            decay_horizons=app.state.sf.settings.factor_lab.forward_horizons,
            include_value_distribution=True,
        )
        return report.model_dump()

    @app.get("/factor/correlate")
    async def factor_correlate_api(
        profile: str | None = None,
        factors: str | None = None,
        window: str = "30d",
        threshold: float = 0.7,
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.profiles import resolve_profile
        from sigforge.layer2_factor.registry import factor_ids_for_sets
        from sigforge.layer2_factor.research import factor_correlation_matrix

        window_days = max(1, int(window.rstrip("dD")))
        engine = FactorEngine(app.state.sf)
        if factors:
            factor_ids = [f.strip() for f in factors.split(",") if f.strip()]
        else:
            prof = resolve_profile(app.state.sf.settings, profile)
            factor_ids = factor_ids_for_sets(prof.factor_sets)
        result = factor_correlation_matrix(
            engine.store,
            exchange=app.state.sf.settings.universe.exchange,
            factor_ids=factor_ids,
            window_days=window_days,
            threshold=threshold,
        )
        return result.model_dump()

    @app.get("/factor/leaderboard")
    async def factor_leaderboard_api(
        profile: str | None = None,
        horizon: str = "4h",
        window: str = "30d",
        top: int | None = None,
        sort: str = "ic_ir",
        threshold: float = 0.7,
        save: bool = False,
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.leaderboard import load_leaderboard, save_leaderboard
        from sigforge.layer2_factor.profiles import resolve_profile
        from sigforge.layer2_factor.registry import factor_ids_for_sets
        from sigforge.layer2_factor.research import build_leaderboard

        window_days = max(1, int(window.rstrip("dD")))
        engine = FactorEngine(app.state.sf)
        profile_name = profile or app.state.sf.settings.analysis.default_profile
        prof = resolve_profile(app.state.sf.settings, profile_name)
        board = build_leaderboard(
            engine.store,
            exchange=app.state.sf.settings.universe.exchange,
            profile=profile_name,
            factor_ids=factor_ids_for_sets(prof.factor_sets),
            horizon=horizon,
            window_days=window_days,
            top=top,
            sort=sort if sort in ("ic_ir", "spread") else "ic_ir",
            correlate_threshold=threshold,
        )
        if save:
            save_leaderboard(app.state.sf, board)
        cached = load_leaderboard(app.state.sf)
        payload = board.model_dump()
        if cached and not save:
            payload["cached_at"] = cached.computed_at
        return payload

    @app.get("/factor/portfolio-backtest")
    async def factor_portfolio_backtest_api(
        profile: str | None = None,
        horizon: str = "4h",
        window: str = "30d",
        top: int | None = None,
        turnover_bps: float = 5.0,
        timeframe: str | None = None,
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.portfolio_backtest import run_portfolio_backtest
        from sigforge.layer2_factor.profiles import resolve_profile

        window_days = max(1, int(window.rstrip("dD")))
        engine = FactorEngine(app.state.sf)
        profile_name = profile or app.state.sf.settings.analysis.default_profile
        prof = resolve_profile(app.state.sf.settings, profile_name)
        result = run_portfolio_backtest(
            engine.store,
            exchange=app.state.sf.settings.universe.exchange,
            profile=prof,
            profile_name=profile_name,
            horizon=horizon,
            window_days=window_days,
            top_k=top or prof.top_k,
            turnover_cost_bps=turnover_bps,
            timeframe=timeframe or app.state.sf.settings.factor_lab.default_timeframe,
        )
        return result.model_dump()

    @app.get("/factor/quintile-series")
    async def factor_quintile_series_api(
        factor_id: str = "return_7d",
        horizon: str = "4h",
        window: str = "30d",
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.research import build_quintile_series

        window_days = max(1, int(window.rstrip("dD")))
        engine = FactorEngine(app.state.sf)
        series = build_quintile_series(
            engine.store,
            exchange=app.state.sf.settings.universe.exchange,
            factor_id=factor_id,
            horizon=horizon,
            window_days=window_days,
        )
        return {
            "factor_id": factor_id,
            "horizon": horizon,
            "window_days": window_days,
            "points": [p.model_dump() for p in series],
        }

    @app.get("/factor/ic/heatmap")
    async def factor_ic_heatmap_api(
        profile: str | None = None,
        horizon: str = "4h",
        window: str = "30d",
        limit: int = 12,
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.profiles import resolve_profile
        from sigforge.layer2_factor.registry import factor_ids_for_sets
        from sigforge.layer2_factor.research import build_ic_heatmap

        window_days = max(1, int(window.rstrip("dD")))
        engine = FactorEngine(app.state.sf)
        profile_name = profile or app.state.sf.settings.analysis.default_profile
        prof = resolve_profile(app.state.sf.settings, profile_name)
        factor_ids = factor_ids_for_sets(prof.factor_sets)[:limit]
        heatmap = build_ic_heatmap(
            engine.store,
            exchange=app.state.sf.settings.universe.exchange,
            factor_ids=factor_ids,
            horizon=horizon,
            window_days=window_days,
            profile=profile_name,
        )
        return heatmap.model_dump()

    @app.post("/factor/daily")
    async def factor_daily_api(
        profile: str | None = None,
        limit: int | None = None,
        timeframe: str | None = None,
    ) -> dict[str, Any]:
        from sigforge.layer2_factor.engine import FactorEngine
        from sigforge.layer2_factor.profiles import resolve_profile

        engine = FactorEngine(app.state.sf)
        prof = resolve_profile(app.state.sf.settings, profile)
        symbols = engine._resolve_symbols(prof)  # noqa: SLF001
        if limit:
            symbols = symbols[:limit]
        tf = timeframe or app.state.sf.settings.factor_lab.default_timeframe
        ts, panel = await engine.compute_daily(symbols, timeframe=tf)
        return {"ts": ts, "count": len(panel), "symbols": list(panel.keys())[:50]}

    @app.get("/analysis/profiles")
    async def analysis_profiles() -> dict[str, Any]:
        a = app.state.sf.settings.analysis
        return {
            "default_profile": a.default_profile,
            "profiles": {name: p.model_dump() for name, p in a.profiles.items()},
        }

    @app.get("/execution/whitelist")
    async def execution_whitelist() -> dict[str, Any]:
        from sigforge.layer5_execution.bridge.whitelist import load_app_whitelist

        snapshot = load_app_whitelist(app.state.sf)
        if snapshot is None:
            return {"enabled": False, "symbols": []}
        payload = snapshot.to_dict()
        payload["enabled"] = app.state.sf.settings.execution.freqtrade.whitelist_enabled
        return payload

    @app.post("/execution/whitelist/sync")
    async def execution_whitelist_sync(
        profile: str | None = None,
        top: int | None = None,
        timeframe: str | None = None,
        with_daily: bool = False,
        apply_config: bool = False,
    ) -> dict[str, Any]:
        from sigforge.application.whitelist_sync import sync_whitelist_from_profile

        snapshot = await sync_whitelist_from_profile(
            app.state.sf,
            profile=profile,
            timeframe=timeframe,
            top=top,
            with_daily=with_daily,
            apply_config=apply_config,
        )
        return snapshot.to_dict()

    @app.post("/symbols/favorite")
    async def symbols_favorite(body: FavoriteRequest) -> dict[str, Any]:
        reg = _symbol_registry()
        if body.add:
            syms = reg.add_favorite(body.symbol)
        else:
            syms = reg.remove_favorite(body.symbol)
        return {"symbols": syms}

    @app.post("/watch/once")
    async def watch_once(body: WatchRequest) -> dict[str, Any]:
        from sigforge.application.alerts.watch_service import WatchService

        _rebuild("paper", execution=False)
        symbols = body.symbols or universe_service_for(app.state.sf).resolve_symbols()
        result = await WatchService(app.state.sf).run_once(
            symbols=symbols,
            timeframe=body.timeframe,
            push=body.push,
            force=body.force,
        )
        return {
            "scanned": result.scanned,
            "pushed": result.pushed,
            "alerts": result.alerts,
        }

    @app.get("/alerts/history")
    async def alerts_history(limit: int = 50) -> dict[str, Any]:
        from sigforge.application.alerts.engine import AlertStateStore

        store = AlertStateStore(sf.data_dir / "alert_state.json")
        return {"history": store.list_history(limit=limit)}

    @app.get("/signals/summary")
    async def signals_summary(symbol: str | None = None) -> dict[str, Any]:
        store = app.state.sf.signal_store
        if store is None:
            return {"error": "no signal store"}
        if symbol:
            return store.symbol_accuracy_summary(symbol)
        return store.accuracy_summary()

    @app.post("/trade")
    async def trade(body: TradeRequest) -> dict[str, Any]:
        runtime_mode = getattr(app.state.sf, "_runtime_mode", None)
        if runtime_mode is not None and body.mode != runtime_mode:
            raise HTTPException(
                status_code=400,
                detail={
                    "error": "runtime mode mismatch",
                    "runtime_mode": runtime_mode,
                    "requested_mode": body.mode,
                },
            )
        # demo is the WP-08F soak environment selector; it maps onto the
        # existing testnet-mode execution pipeline (environment=DEMO is bound
        # at serve-trading build time). Never rebuilds as paper/mainnet.
        execution_mode = "testnet" if body.mode == "demo" else body.mode
        _rebuild(execution_mode, execution=True)
        from sigforge.application.trading_runtime import runtime_blocked_reason

        blocked = runtime_blocked_reason(app.state.sf)
        if blocked:
            raise HTTPException(
                status_code=503,
                detail={"error": "runtime blocked", "reason": blocked},
            )
        service = TradeService(app.state.sf)
        try:
            result = await service.trade(
                body.symbol,
                auto_confirm=body.auto_confirm,
                dry_run=body.dry_run,
                horizon=body.horizon,
                strategy_decision_id=body.strategy_decision_id,
                evidence_provider=build_production_evidence_provider(
                    app.state.sf, horizon=body.horizon
                ),
            )
        except Exception as exc:
            _market_data_http_error(exc)
        return {
            "mode": app.state.sf.mode,
            "trace_id": result.trace_id,
            "symbol": result.symbol,
            "regime": result.regime,
            "decision_action": result.decision.action if result.decision else None,
            "intent_type": result.intent.intent_type.value if result.intent else None,
            "message": result.message,
            "event_count": result.event_count,
            "reasoning_steps": result.reasoning_steps,
            "order_success": result.order.success if result.order else None,
            "approval_id": (
                result.proposal.approval.approval_id
                if result.proposal and result.proposal.approval
                else None
            ),
            "layer_health": (
                result.layer_health.model_dump(mode="json") if result.layer_health else None
            ),
        }

    @app.get("/positions")
    async def positions_list() -> dict[str, Any]:
        sf = app.state.sf
        if sf.pipeline is None:
            return {"positions": []}
        rows = sf.pipeline.repo.list_open_positions()
        return {
            "positions": [
                {
                    "position_id": p.position_id,
                    "symbol": p.symbol,
                    "side": p.side,
                    "size": str(p.size),
                    "entry_price": str(p.entry_price),
                    "leverage": p.leverage,
                    "stop_loss_price": str(p.stop_loss_price) if p.stop_loss_price else None,
                    "take_profit_price": str(p.take_profit_price) if p.take_profit_price else None,
                }
                for p in rows
            ]
        }

    @app.get("/trade/pending")
    async def trade_pending() -> dict[str, Any]:
        sf = app.state.sf
        if sf.pipeline is None:
            return {"pending": []}
        pending = sf.pipeline.list_pending()
        return {
            "pending": [
                {
                    "approval_id": a.approval_id,
                    "symbol": a.intent.symbol,
                    "intent_type": a.intent.intent_type.value,
                    "created_at": a.created_at.isoformat(),
                    "status": a.status,
                }
                for a in pending
            ]
        }

    @app.post("/trade/confirm")
    async def trade_confirm(body: TradeConfirmRequest) -> dict[str, Any]:
        from sigforge.application.confirm_outcome import confirm_and_ensure_outcome
        from sigforge.application.trading_runtime import runtime_blocked_reason

        sf = app.state.sf
        if sf.pipeline is None:
            raise HTTPException(status_code=503, detail="execution pipeline not configured")
        blocked = runtime_blocked_reason(sf)
        if blocked:
            raise HTTPException(
                status_code=503,
                detail={"error": "runtime blocked", "reason": blocked},
            )
        try:
            order = await confirm_and_ensure_outcome(sf, body.approval_id)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"success": order.success, "message": order.message, "order_id": order.order_id}

    @app.post("/trade/reject")
    async def trade_reject(body: TradeRejectRequest) -> dict[str, Any]:
        sf = app.state.sf
        if sf.pipeline is None:
            raise HTTPException(status_code=503, detail="execution pipeline not configured")
        try:
            sf.pipeline.reject(body.approval_id, reason=body.reason)
        except (KeyError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"ok": True}

    @app.post("/feishu/callback")
    async def feishu_callback(request: Request) -> JSONResponse:
        """Inbound Feishu webhook: URL verification / approval confirm-reject.

        Chain: signature + token verification (fail-closed) -> schema ->
        replay idempotency -> ApprovalAction -> existing confirm/reject chain.
        The Feishu callback NEVER holds execution rights: it can only invoke
        the same confirm/reject path as ``/trade/confirm`` / ``/trade/reject``,
        which still passes RiskGuard -> Approval atomicity -> OMS.
        """

        from sigforge.notifications.feishu_callback import (
            CallbackResult,
            FeishuCallbackAdapter,
            FeishuCallbackConfig,
        )

        sf = app.state.sf
        repo = getattr(sf, "repository", None)

        def _record_event(
            event_key: str, approval_id: str, action: str, actor: str | None
        ) -> bool:
            if repo is None:
                logger.error("feishu callback: no repository (fail-closed)")
                raise RuntimeError("repository_not_configured")
            return repo.record_approval_event(event_key, approval_id, action, actor=actor)

        async def _confirm(approval_id: str, actor: str | None = None) -> dict[str, Any]:
            from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

            order = await confirm_and_ensure_outcome(sf, approval_id)
            if not order.success:
                logger.warning("feishu confirm rejected by pipeline: %s", order.message)
            return {
                "success": order.success,
                "message": order.message,
                "order_id": order.order_id,
            }

        def _reject(
            approval_id: str,
            actor: str | None = None,
            reason: str = "feishu",
        ) -> dict[str, Any]:
            if sf.pipeline is None:
                return {"ok": False, "error": "execution pipeline not configured"}
            sf.pipeline.reject(approval_id, reason=reason)
            return {"ok": True, "approval_id": approval_id}

        adapter = FeishuCallbackAdapter(
            FeishuCallbackConfig.from_env(),
            confirm_action=_confirm,
            reject_action=_reject,
            idempotency_record=_record_event,
        )
        raw = await request.body()
        headers = {key.lower(): value for key, value in request.headers.items()}
        result = adapter.handle_raw(raw, headers)

        response = result.response
        if inspect.isawaitable(response):
            try:
                response = await response
            except Exception as exc:  # noqa: BLE001
                # Unknown/expired approvals surface here (KeyError/ValueError
                # from the existing chain). Respond as a permanent rejection so
                # Feishu stops retrying; the failure is logged for ops.
                logger.warning("feishu callback action failed: %s", exc)
                result = CallbackResult(
                    status="rejected",
                    reason=f"action_failed:{exc}",
                    event_key=result.event_key,
                )
                response = None

        if result.status == "ok":
            if response is not None:
                return JSONResponse(response)
            return JSONResponse({"code": 0, "status": "ok"})
        if result.status == "ignored":
            return JSONResponse({"code": 0, "status": "ignored"})
        # Rejections are already logged by the adapter; 200 prevents Feishu
        # retry storms for permanently-rejected events while keeping the
        # failure visible in application logs (observability layer can alert).
        return JSONResponse(
            {"code": 1, "status": "rejected", "reason": result.reason},
            status_code=200,
        )

    @app.get("/pnl/summary")
    async def pnl_summary() -> dict[str, Any]:
        sf = app.state.sf
        if sf.pipeline is None:
            return {"error": "execution pipeline not configured"}
        summary = sf.pipeline.repo.pnl_summary()
        try:
            summary["balance_usdt"] = str(sf.pipeline.exchange.fetch_balance_usdt())
        except Exception:  # noqa: BLE001
            summary["balance_usdt"] = None
        return summary

    @app.post("/brief")
    async def brief(body: BriefRequest) -> PlainTextResponse:
        _rebuild(body.mode, execution=False)
        try:
            text = await BriefService(app.state.sf).brief(body.symbols)
        except Exception as exc:
            from sigforge.application.brief_service import BriefAllSymbolsUnavailableError
            from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError

            if isinstance(exc, BriefAllSymbolsUnavailableError):
                raise HTTPException(
                    status_code=503,
                    detail={"error": str(exc), "brief": exc.markdown},
                ) from exc
            if isinstance(exc, InsufficientMarketDataError):
                raise HTTPException(
                    status_code=503,
                    detail={
                        "error": str(exc),
                        "symbol": exc.symbol,
                        "ohlcv_bars": exc.ohlcv_bars,
                        "min_bars": exc.min_bars,
                    },
                ) from exc
            raise
        if body.push_feishu:
            FeishuNotifier().send_text(text)
        return PlainTextResponse(text, media_type="text/markdown")

    @app.post("/backtest")
    async def backtest(symbol: str = "BTC/USDT") -> dict[str, Any]:
        from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError, resolve_min_ohlcv_bars

        try:
            snap = await app.state.sf.hub.get_snapshot(
                SnapshotQuery(symbol=symbol),
                publish=False,
                require_min_bars=resolve_min_ohlcv_bars(app.state.sf.settings),
            )
        except InsufficientMarketDataError as exc:
            raise HTTPException(
                status_code=503,
                detail={
                    "error": str(exc),
                    "symbol": exc.symbol,
                    "ohlcv_bars": exc.ohlcv_bars,
                    "min_bars": exc.min_bars,
                },
            ) from exc
        r = BacktestService().run(snap.ohlcv, symbol=symbol)
        return r.__dict__

    @app.post("/outcomes/evaluate")
    async def evaluate_outcomes() -> dict[str, Any]:
        store = app.state.sf.signal_store
        if store is None:
            return {"error": "no signal store"}
        svc = SignalOutcomeService(store)
        results = await svc.evaluate_pending(app.state.sf.hub)
        return {"results": results, "summary": store.accuracy_summary()}

    @app.get("/leaderboard")
    async def agent_leaderboard(regime: str | None = None) -> dict[str, Any]:
        store = app.state.sf.signal_store
        if store is None:
            return {"entries": []}
        lb = AgentLeaderboard(store.db_path)
        return {"entries": [e.model_dump() for e in lb.compute(regime)]}

    @app.get("/trace/{trace_id}/replay")
    async def trace_replay(trace_id: str) -> dict[str, Any]:
        events = await app.state.sf.bus.replay(trace_id)
        ledger = []
        if app.state.sf.evaluation_ledger:
            ledger = app.state.sf.evaluation_ledger.by_trace(trace_id)
        return {
            "trace_id": trace_id,
            "event_count": len(events),
            "events": [e.model_dump(mode="json") for e in events],
            "ledger": ledger,
        }

    @app.post("/forecast/train")
    async def forecast_train(body: ForecastTrainRequest) -> dict[str, Any]:
        from sigforge.application.forecast_api import train_forecast

        horizons = None
        if body.all_horizons and app.state.sf.settings:
            horizons = app.state.sf.settings.forecast.multi_horizon.horizons
        try:
            return await train_forecast(
                app.state.sf,
                body.symbol,
                horizon=body.horizon,
                horizons=horizons,
                bars_limit=body.bars,
                joint=body.joint,
            )
        except Exception as exc:
            _market_data_http_error(exc)

    @app.post("/forecast/walkforward")
    async def forecast_walkforward(body: ForecastWalkforwardRequest) -> dict[str, Any]:
        from sigforge.application.forecast_api import walkforward_forecast

        try:
            return await walkforward_forecast(
                app.state.sf,
                body.symbol,
                horizon=body.horizon,
                bars_limit=body.bars,
            )
        except Exception as exc:
            _market_data_http_error(exc)

    @app.get("/forecast/quality")
    async def forecast_quality(symbol: str = "all") -> dict[str, Any]:
        from sigforge.application.forecast_api import forecast_quality as fq

        return fq(app.state.sf, symbol=symbol)

    @app.post("/forecast/retrain")
    async def forecast_retrain(symbol: str = "BTC/USDT", bars: int = 300) -> dict[str, Any]:
        from sigforge.application.forecast_api import retrain_forecast

        try:
            return await retrain_forecast(app.state.sf, symbol, bars_limit=bars)
        except Exception as exc:
            _market_data_http_error(exc)

    @app.post("/ledger/sync")
    async def ledger_sync(limit: int = 500) -> dict[str, Any]:
        sf = app.state.sf
        if sf.evaluation_ledger is None or sf.forecast_store is None:
            return {"error": "ledger or forecast store not configured"}
        from sigforge.layer7_evolution.ledger_sync import LedgerSyncService

        svc = LedgerSyncService(sf.evaluation_ledger, sf.forecast_store)
        synced = svc.sync_evaluated_forecasts(limit=limit)
        fill_ingested = 0
        fill_results: list[dict] = []
        from sigforge.application.factory import build_fill_ingest_service

        fill_svc = build_fill_ingest_service(sf)
        if fill_svc is not None:
            fill_results = await fill_svc.ingest_pending_async()
            fill_ingested = len(fill_results)
        return {
            "synced": synced,
            "fill_ingested": fill_ingested,
            "fill_results": fill_results,
            "ledger_count": sf.evaluation_ledger.count(),
        }

    @app.post("/analyze/export/notebook")
    async def export_notebook(body: AnalyzeRequest) -> dict[str, Any]:
        _rebuild(body.mode, execution=False)
        service = AnalyzeService(app.state.sf)
        result = await service.analyze(body.symbol, horizon=body.horizon)
        md = ReportRenderer.render_markdown(result.report) if result.report else ""
        scenario = None
        if result.state and result.state.get("scenario"):
            scenario = result.state["scenario"].model_dump(mode="json")
        forecast = result.forecast.model_dump(mode="json") if result.forecast else None
        return build_notebook_payload(
            trace_id=result.trace_id,
            symbol=result.symbol,
            regime=result.regime,
            report_markdown=md,
            forecast=forecast,
            scenario=scenario,
        )

    @app.get("/dashboard", response_class=PlainTextResponse)
    async def dashboard() -> str:
        sf = app.state.sf
        lines = [
            "# SigForge Dashboard",
            "",
            f"- mode: `{sf.mode}`",
            f"- data_market_mode: `{sf.data_market_mode}`",
        ]
        if sf.forecast_store:
            lines.append(f"- forecast_records: {sf.forecast_store.record_count()}")
        if sf.evaluation_ledger:
            lines.append(f"- evaluation_ledger: {sf.evaluation_ledger.count()}")
        if sf.signal_store:
            lines.append(f"- signal_accuracy: {sf.signal_store.accuracy_summary()}")
        lines.extend(["", "Use `/analyze`, `/alpha/report`, `/alpha/execution-gap`, `/ui/` for details."])
        return "\n".join(lines)

    @app.get("/alpha/report")
    async def alpha_report_api() -> dict[str, Any]:
        from sigforge.layer7_evolution.alpha.api_helpers import build_full_alpha_report
        from sigforge.layer7_evolution.alpha.report import report_to_dict

        report = await build_full_alpha_report(app.state.sf)
        if report is None:
            return {"error": "evaluation ledger not configured"}
        return report_to_dict(report)

    @app.get("/alpha/execution-gap")
    async def alpha_execution_gap_api(limit: int = 50) -> dict[str, Any]:
        from sigforge.layer7_evolution.alpha.api_helpers import build_execution_gap_payload

        payload = build_execution_gap_payload(app.state.sf, limit=limit)
        if payload is None:
            return {"error": "evaluation ledger not configured"}
        return payload

    @app.get("/ui/config")
    async def ui_config() -> dict[str, Any]:
        settings = app.state.sf.settings
        u = settings.universe
        return {
            "timeframes": list(settings.ui.timeframes),
            "debounce_ms": settings.ui.debounce_ms,
            "default_symbol": (
                u.symbol
                if u.mode == "single" and u.symbol
                else (settings.symbols[0] if settings.symbols else "BTC/USDT")
            ),
            "default_timeframe": settings.default_timeframe,
            "web_enabled": settings.ui.web_enabled,
            "universe": {
                "exchange": u.exchange,
                "market_type": u.market_type,
                "quote": u.quote,
                "mode": u.mode,
            },
        }

    # /api bridge and the React build at /ui/react must be registered before
    # the legacy /ui mount: Starlette matches in order and /ui would swallow
    # /ui/react/*.
    mount_frontend(app)

    from sigforge.ui import ui_static_dir

    _static = ui_static_dir()
    if _static.is_dir():
        from fastapi.staticfiles import StaticFiles

        app.mount("/ui", StaticFiles(directory=str(_static), html=True), name="ui")

    install_api_auth(app, api_key=api_key)
    return app



def __getattr__(name: str):
    """Module-level ``app`` for ``uvicorn sigforge.api.app:app``, built on first access.

    Importing this module (tests, ``create_app`` callers) must not load ``.env``
    into ``os.environ`` or build an application as a side effect.
    """
    if name == "app":
        from sigforge.core.config.bootstrap import bootstrap_env

        bootstrap_env()
        value = create_app()
        globals()["app"] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
