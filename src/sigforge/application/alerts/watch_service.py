from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass

from sigforge.application.alerts.card_builder import build_alert_markdown
from sigforge.application.alerts.engine import AlertCandidate, AlertEngine, AlertStateStore
from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.core.config.settings import AlertSettings
from sigforge.notifications.feishu import FeishuNotifier

logger = logging.getLogger(__name__)

_OPEN_ACTIONS = frozenset({"open_long", "open_short"})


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
        if decision.action not in _OPEN_ACTIONS:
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
        service = AnalyzeService(self._app)
        for symbol in symbols:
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
            alert_md = build_alert_markdown(
                result.report,
                action=candidate.action,
                timeframe=timeframe,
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
        return WatchRunResult(scanned=len(symbols), pushed=pushed, alerts=alerts)

    async def run_loop(
        self,
        *,
        symbols: list[str],
        timeframe: str = "1h",
        push: bool = False,
    ) -> None:
        interval = max(30, self._settings.poll_interval_sec)
        while True:
            result = await self.run_once(symbols=symbols, timeframe=timeframe, push=push)
            logger.info("watch loop scanned=%s pushed=%s", result.scanned, result.pushed)
            await asyncio.sleep(interval)
