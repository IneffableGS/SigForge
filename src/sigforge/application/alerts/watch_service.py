from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from sigforge.application.alerts.card_builder import build_alert_markdown
from sigforge.application.alerts.engine import AlertCandidate, AlertEngine, AlertStateStore
from sigforge.application.alerts.prescreen import lite_prescreen_passes
from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.application.symbols.registry import SymbolRegistry
from sigforge.core.config.settings import AlertSettings
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.snapshot_guard import resolve_min_ohlcv_bars
from sigforge.notifications.feishu import FeishuNotifier

logger = logging.getLogger(__name__)

_OPEN_ACTIONS = frozenset({"open_long", "open_short"})
_CLOSE_ACTIONS = frozenset({"close", "reduce"})


def symbol_registry_for(app: SigForgeApp) -> SymbolRegistry:
    settings = app.settings
    return SymbolRegistry(
        watchlist=list(settings.symbols) if settings else ["BTC/USDT"],
        favorites_path=app.data_dir / "watchlist.json",
        markets_cache_path=app.data_dir / "markets_cache.json",
    )


def resolve_watch_push(app: SigForgeApp, *, push: bool | None) -> bool:
    if push is not None:
        return push
    settings = app.settings.alerts if app.settings else AlertSettings()
    return settings.push_channel == "feishu_app"


async def run_alert_watch_loop(
    app: SigForgeApp,
    *,
    symbols: list[str] | None = None,
    timeframe: str | None = None,
    push: bool | None = None,
) -> None:
    """Long-running alert daemon — used by `sig-forge watch` and `sig-forge serve`."""
    settings = app.settings
    tf = timeframe or (settings.default_timeframe if settings else "1h")
    syms = symbols or symbol_registry_for(app).list_symbols()
    do_push = resolve_watch_push(app, push=push)
    svc = WatchService(app)
    interval = svc._settings.poll_interval_sec  # noqa: SLF001
    logger.info(
        "alert watch started symbols=%s timeframe=%s interval_min=%s push=%s",
        len(syms),
        tf,
        interval // 60,
        do_push,
    )
    await svc.run_loop(symbols=syms, timeframe=tf, push=do_push)


@dataclass
class WatchRunResult:
    scanned: int
    pushed: int
    alerts: list[dict]


class WatchService:
    def __init__(self, app: SigForgeApp) -> None:
        self._app = app
        settings = app.settings.alerts if app.settings else AlertSettings()
        state_path = app.data_dir / "alert_state.json"
        self._engine = AlertEngine(settings, AlertStateStore(state_path))
        self._settings = settings
        self._notifier = FeishuNotifier()

    def _candidate_from_result(self, result, *, timeframe: str) -> AlertCandidate | None:
        decision = result.decision
        report = result.report
        if decision is None or report is None:
            return None
        if decision.action not in _OPEN_ACTIONS and decision.action not in _CLOSE_ACTIONS:
            return None
        bias = report.core_conclusion.bias
        return AlertCandidate(
            symbol=result.symbol,
            timeframe=timeframe,
            action=decision.action,
            bias=bias,
            confidence=report.core_conclusion.confidence,
            risk_approved=result.intent is not None,
            trace_id=result.trace_id,
        )

    async def run_once(
        self,
        *,
        symbols: list[str],
        timeframe: str = "1h",
        push: bool = False,
        force: bool = False,
    ) -> WatchRunResult:
        pushed = 0
        alerts: list[dict] = []
        skipped = 0
        service = AnalyzeService(self._app)
        scan_mode = self._settings.scan_mode
        min_bars = resolve_min_ohlcv_bars(self._app.settings)
        for symbol in symbols:
            if scan_mode == "lite":
                try:
                    snap = await self._app.hub.get_snapshot(
                        SnapshotQuery(symbol=symbol, timeframe=timeframe),
                        publish=False,
                        require_min_bars=min(10, min_bars),
                    )
                    if not lite_prescreen_passes(snap.ohlcv):
                        skipped += 1
                        continue
                except Exception as exc:  # noqa: BLE001
                    logger.warning("watch prescreen skip symbol=%s error=%s", symbol, exc)
                    continue
            try:
                result = await service.analyze(symbol, timeframe=timeframe)
            except Exception as exc:  # noqa: BLE001
                logger.warning("watch skip symbol=%s error=%s", symbol, exc)
                continue
            candidate = self._candidate_from_result(result, timeframe=timeframe)
            if candidate is None:
                continue
            if not self._engine.should_push(candidate, force=force):
                continue
            signal_line = self._signal_accuracy_line(symbol)
            alert_md = build_alert_markdown(
                result.report,
                action=candidate.action,
                timeframe=timeframe,
                signal_accuracy_line=signal_line,
            )
            entry = {
                "symbol": symbol,
                "timeframe": timeframe,
                "action": candidate.action,
                "trace_id": candidate.trace_id,
            }
            if push and self._settings.push_channel == "feishu_app":
                resp = self._notifier.send_alert(
                    alert_md,
                    symbol=symbol,
                    action=candidate.action,
                )
                entry["push"] = resp
                if resp.get("ok"):
                    self._engine.record_push(candidate)
                    pushed += 1
            elif force:
                self._engine.record_push(candidate)
            alerts.append(entry)
        if skipped:
            logger.info("watch prescreen skipped=%s scan_mode=%s", skipped, scan_mode)
        return WatchRunResult(scanned=len(symbols), pushed=pushed, alerts=alerts)

    def _signal_accuracy_line(self, symbol: str) -> str | None:
        store = self._app.signal_store
        if store is None:
            return None
        summary = store.symbol_accuracy_summary(symbol)
        if summary["total_evaluated"] == 0:
            return None
        return (
            f"历史信号胜率 {summary['accuracy']:.0%} "
            f"({summary['correct']}/{summary['total_evaluated']})"
        )

    async def run_loop(
        self,
        *,
        symbols: list[str],
        timeframe: str = "1h",
        push: bool = False,
    ) -> None:
        interval = max(30, self._settings.poll_interval_sec)
        logger.info("watch loop every %s sec (%s min)", interval, interval // 60)
        while True:
            result = await self.run_once(symbols=symbols, timeframe=timeframe, push=push)
            logger.info("watch scanned=%s pushed=%s", result.scanned, result.pushed)
            await asyncio.sleep(interval)
