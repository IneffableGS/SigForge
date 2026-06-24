from __future__ import annotations

import asyncio
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.prediction_retrain import run_auto_retrain_all_horizons

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp

logger = logging.getLogger(__name__)


@dataclass
class SchedulerTickResult:
    symbol: str
    trained: bool
    reason: str
    horizons: list[int]


async def run_retrain_tick(app: SigForgeApp, symbol: str) -> SchedulerTickResult:
    """Single scheduler iteration: quality check + optional multi-horizon retrain."""
    if app.forecast_store is None:
        return SchedulerTickResult(symbol, False, "forecast store not configured", [])

    pred = app.settings.forecast.prediction if app.settings else None
    retrain = pred.retrain if pred else None
    min_evaluated = retrain.min_evaluated if retrain else 50
    accuracy_threshold = retrain.accuracy_threshold if retrain else 0.52
    brier_threshold = retrain.brier_threshold if retrain else 0.26
    horizons = (
        retrain.horizons
        if retrain and retrain.horizons
        else (
            app.settings.forecast.multi_horizon.horizons
            if app.settings
            else [12]
        )
    )
    artifact_dir = pred.artifact_dir if pred else "data/models"

    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer1_data.snapshot_guard import InsufficientMarketDataError, resolve_min_ohlcv_bars

    try:
        snapshot = await app.hub.get_snapshot(
            SnapshotQuery(symbol=symbol, ohlcv_limit=app.settings.ohlcv_limit if app.settings else 300),
            publish=False,
            require_min_bars=resolve_min_ohlcv_bars(app.settings),
        )
    except InsufficientMarketDataError:
        return SchedulerTickResult(symbol, False, "insufficient OHLCV bars", horizons)

    bars = snapshot.ohlcv or []
    from sigforge.layer7_evolution.quality_monitor import observe_model_quality

    observe_model_quality(
        app.forecast_store,
        app.metrics,
        min_evaluated=min_evaluated,
        accuracy_threshold=accuracy_threshold,
        brier_threshold=brier_threshold,
        symbol=symbol,
    )

    result = run_auto_retrain_all_horizons(
        app.forecast_store,
        symbol,
        bars,
        horizons=horizons,
        artifact_dir=artifact_dir,
        min_evaluated=min_evaluated,
        accuracy_threshold=accuracy_threshold,
        brier_threshold=brier_threshold,
    )
    return SchedulerTickResult(
        symbol=symbol,
        trained=result.trained,
        reason=result.reason,
        horizons=horizons,
    )


async def run_retrain_scheduler(
    app: SigForgeApp,
    *,
    interval_hours: float = 24.0,
    symbols: list[str] | None = None,
    max_ticks: int | None = None,
    on_tick: Callable[[SchedulerTickResult], Awaitable[None] | None] | None = None,
) -> None:
    """Background loop for periodic auto-retrain checks."""
    symbols = symbols or (app.settings.symbols if app.settings else ["BTC/USDT"])
    interval_sec = max(interval_hours, 0.1) * 3600.0
    ticks = 0
    while max_ticks is None or ticks < max_ticks:
        for symbol in symbols:
            tick = await run_retrain_tick(app, symbol)
            logger.info(
                "retrain_scheduler symbol=%s trained=%s reason=%s",
                tick.symbol,
                tick.trained,
                tick.reason,
            )
            if on_tick is not None:
                maybe = on_tick(tick)
                if asyncio.iscoroutine(maybe):
                    await maybe
        ticks += 1
        if max_ticks is not None and ticks >= max_ticks:
            break
        await asyncio.sleep(interval_sec)
