from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone

from sigforge.layer4_decision.reports.provenance import format_provenance_suffix
from sigforge.application.alerts.card_builder import build_alert_markdown
from sigforge.application.alerts.engine import AlertCandidate, AlertEngine, AlertStateStore
from sigforge.application.alerts.prescreen import lite_prescreen_passes
from sigforge.application.factory import AnalyzeService, SigForgeApp
from sigforge.application.universe_helpers import symbol_registry_for, universe_service_for
from sigforge.core.config.settings import AlertSettings
from sigforge.layer1_data.models import SnapshotQuery
from sigforge.layer1_data.snapshot_guard import resolve_min_ohlcv_bars
from sigforge.application.watch_progress import format_symbol_result, make_progress
from sigforge.notifications.adapters.feishu import FeishuChannelAdapter
from sigforge.notifications.dispatcher import NotificationDispatcher
from sigforge.notifications.event import NotificationEvent

logger = logging.getLogger(__name__)

_OPEN_ACTIONS = frozenset({"open_long", "open_short"})
_CLOSE_ACTIONS = frozenset({"close", "reduce"})

# Canonical signal state per decision action. The state (not the action) is what
# NotificationPolicy classifies; unknown actions fall through unchanged and are
# treated as non-signal by the policy (fail-closed P3).
_STATE_BY_ACTION = {
    "open_long": "open_long",
    "open_short": "open_short",
    "close": "close",
    "reduce": "reduce",
    "hold": "hold",
}


def build_alert_event(
    candidate: AlertCandidate,
    *,
    body: str,
    title: str,
    observed_at: datetime,
) -> NotificationEvent:
    """Producer-side fact export. No human priority is decided here (D3).

    The canonical evidence for a signal alert is the analysis trace that
    produced it; when the trace id is absent the event carries no evidence and
    NotificationPolicy fails closed.
    """
    return NotificationEvent(
        event_type="alert.signal",
        entity="symbol",
        entity_id=candidate.symbol,
        state=_STATE_BY_ACTION.get(candidate.action, candidate.action),
        source="runtime",
        observed_at_utc=observed_at,
        evidence_ref=f"trace:{candidate.trace_id}" if candidate.trace_id else None,
        payload={
            "title": title,
            "body": body,
            "timeframe": candidate.timeframe,
            "action": candidate.action,
            "bias": candidate.bias,
            "confidence": candidate.confidence,
            "trace_id": candidate.trace_id,
        },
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
    verbose: bool = False,
    trace: bool = False,
    force: bool = False,
    profile: str | None = None,
    volume_ping_filter: bool | None = None,
) -> None:
    """Long-running alert daemon — used by `sf watch` and `sf serve`."""
    from sigforge.application.profile_router import resolve_watch_profile

    settings = app.settings
    tf = timeframe or (settings.default_timeframe if settings else "1h")
    syms = symbols or universe_service_for(app).resolve_symbols()
    do_push = resolve_watch_push(app, push=push)
    analysis_profile = profile or (resolve_watch_profile(settings) if settings else None)
    svc = WatchService(app)
    interval = svc._settings.poll_interval_sec  # noqa: SLF001
    logger.info(
        "alert watch started symbols=%s timeframe=%s interval_min=%s push=%s verbose=%s",
        len(syms),
        tf,
        interval // 60,
        do_push,
        verbose,
    )
    await svc.run_loop(
        symbols=syms,
        timeframe=tf,
        push=do_push,
        verbose=verbose,
        trace=trace,
        force=force,
        profile=analysis_profile,
        volume_ping_filter=volume_ping_filter,
    )


@dataclass(frozen=True)
class WatchScanRow:
    symbol: str
    status: str  # ok | prescreen_skip | error
    action: str | None = None
    bias: str | None = None
    confidence: float | None = None
    one_liner: str | None = None
    pushed: bool = False
    error: str | None = None
    provenance_lines: tuple[str, ...] = ()


@dataclass
class WatchRunResult:
    scanned: int
    pushed: int
    alerts: list[dict]
    rows: list[WatchScanRow] = field(default_factory=list)
    skipped: int = 0
    volume_ping_hits: list[dict] = field(default_factory=list)


def format_watch_scan_report(result: WatchRunResult, *, timeframe: str) -> str:
    from sigforge.application.symbols.display import display_symbol

    ts = datetime.now(timezone.utc).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    lines = [f"[{ts}] watch scan ({timeframe})"]
    for row in result.rows:
        sym = display_symbol(row.symbol)
        if row.status == "prescreen_skip":
            lines.append(f"  {sym}: prescreen_skip (lite 预筛未通过)")
            continue
        if row.status == "error":
            lines.append(f"  {sym}: ERROR — {row.error}")
            continue
        conf = f"{row.confidence:.0%}" if row.confidence is not None else "—"
        action = row.action or "hold"
        bias = row.bias or "—"
        detail = row.one_liner or ""
        if row.provenance_lines:
            from sigforge.layer4_decision.reports.schema import ProvenanceSection

            detail = (
                f"{detail}"
                f"{format_provenance_suffix(ProvenanceSection(lines=list(row.provenance_lines)))}"
            )
        push_tag = " · 已推送" if row.pushed else ""
        lines.append(f"  {sym}: {action} | {bias} ({conf}) — {detail}{push_tag}")
    lines.append(
        f"summary: scanned={result.scanned} analyzed={len(result.rows)} "
        f"skipped={result.skipped} pushed={result.pushed}"
    )
    if result.volume_ping_hits:
        lines.append(f"volume_ping: {len(result.volume_ping_hits)} hit(s)")
        for hit in result.volume_ping_hits[:10]:
            lines.append(
                f"  {hit['symbol']}: pings={hit['ping_count']} net_1h={hit['net_vol_1h_pct']:+.2f}% "
                f"[{hit['alert_level']}]"
            )
    return "\n".join(lines)


class WatchService:
    def __init__(self, app: SigForgeApp) -> None:
        self._app = app
        settings = app.settings.alerts if app.settings else AlertSettings()
        state_path = app.data_dir / "alert_state.json"
        self._engine = AlertEngine(settings, AlertStateStore(state_path))
        self._settings = settings
        # Single egress: direct Feishu delivery from business code is gone.
        self._dispatcher = NotificationDispatcher.for_data_dir(
            app.data_dir,
            channels={FeishuChannelAdapter.name: FeishuChannelAdapter()},
        )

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

    @staticmethod
    def _scan_row_from_result(result) -> WatchScanRow:
        action = result.decision.action if result.decision else "hold"
        report = result.report
        prov_lines: tuple[str, ...] = ()
        if report and report.provenance and report.provenance.lines:
            prov_lines = tuple(report.provenance.lines)
        if report is None:
            return WatchScanRow(
                symbol=result.symbol,
                status="ok",
                action=action,
                provenance_lines=prov_lines,
            )
        core = report.core_conclusion
        return WatchScanRow(
            symbol=result.symbol,
            status="ok",
            action=action,
            bias=core.bias,
            confidence=core.confidence,
            one_liner=core.one_liner,
            provenance_lines=prov_lines,
        )

    async def run_once(
        self,
        *,
        symbols: list[str],
        timeframe: str = "1h",
        push: bool = False,
        force: bool = False,
        verbose: bool = False,
        trace: bool = False,
        profile: str | None = None,
        volume_ping_filter: bool | None = None,
    ) -> WatchRunResult:
        from sigforge.application.profile_router import resolve_watch_profile

        analysis_profile = profile
        if analysis_profile is None and self._app.settings:
            analysis_profile = resolve_watch_profile(self._app.settings)
        progress = make_progress(enabled=verbose or trace, prefix="  ")
        if progress:
            progress(f"扫描 {len(symbols)} 个币种 @ {timeframe} …")
        pushed = 0
        alerts: list[dict] = []
        rows: list[WatchScanRow] = []
        skipped = 0
        volume_ping_hits: list[dict] = []
        symbols_total = len(symbols)

        vp_cfg = self._app.settings.factor_lab.volume_ping if self._app.settings else None
        if vp_cfg and vp_cfg.enabled:
            from sigforge.application.alerts.volume_ping_scanner import (
                format_volume_ping_report,
                scan_universe_volume_ping,
            )
            from sigforge.application.universe_helpers import universe_service_for

            universe = universe_service_for(self._app)
            ping_rows = await scan_universe_volume_ping(
                self._app,
                symbols,
                ticker_volumes=universe.ticker_volumes(),
                settings=vp_cfg,
                workers=self._app.settings.universe.compute_workers if self._app.settings else 4,
            )
            volume_ping_hits = [
                {
                    "symbol": row.symbol,
                    "ping_count": row.metrics.ping_count,
                    "net_vol_1h_pct": row.metrics.net_vol_1h_pct,
                    "net_vol_btc_1h": row.metrics.net_vol_btc_1h,
                    "alert_level": row.metrics.alert_level,
                }
                for row in ping_rows
            ]
            if verbose or trace:
                print(format_volume_ping_report(ping_rows), flush=True)
            if (volume_ping_filter if volume_ping_filter is not None else self._settings.volume_ping_filter) and ping_rows:
                min_pings = self._settings.volume_ping_min_pings
                symbols = [row.symbol for row in ping_rows if row.metrics.ping_count >= min_pings]
                if progress:
                    progress(f"volume_ping filter: {len(symbols)} 币种 (min_pings={min_pings})")

        service = AnalyzeService(self._app)
        scan_mode = self._settings.scan_mode
        min_bars = resolve_min_ohlcv_bars(self._app.settings)
        for symbol in symbols:
            if scan_mode == "lite":
                if progress:
                    progress(f"[{symbol}] lite 预筛 …")
                try:
                    snap = await self._app.hub.get_snapshot(
                        SnapshotQuery(symbol=symbol, timeframe=timeframe),
                        publish=False,
                        require_min_bars=min(10, min_bars),
                    )
                    if not lite_prescreen_passes(snap.ohlcv):
                        skipped += 1
                        row = WatchScanRow(symbol=symbol, status="prescreen_skip")
                        rows.append(row)
                        if progress:
                            print(f"    → {format_symbol_result(row)}", flush=True)
                        continue
                    if progress:
                        progress(f"[{symbol}] 预筛通过，开始 L1→L4 分析 …")
                except Exception as exc:  # noqa: BLE001
                    logger.warning("watch prescreen skip symbol=%s error=%s", symbol, exc)
                    row = WatchScanRow(symbol=symbol, status="error", error=str(exc))
                    rows.append(row)
                    if progress:
                        print(f"    → {format_symbol_result(row)}", flush=True)
                    continue
            elif progress:
                progress(f"[{symbol}] 开始 L1→L4 分析 …")
            try:
                result = await service.analyze(
                    symbol,
                    timeframe=timeframe,
                    profile=analysis_profile,
                    progress=progress if trace else None,
                )
            except Exception as exc:  # noqa: BLE001
                logger.warning("watch skip symbol=%s error=%s", symbol, exc)
                row = WatchScanRow(symbol=symbol, status="error", error=str(exc))
                rows.append(row)
                if progress:
                    print(f"    → {format_symbol_result(row)}", flush=True)
                continue

            row = self._scan_row_from_result(result)
            if progress:
                print(f"    → {format_symbol_result(row)}", flush=True)
                if trace and row.provenance_lines:
                    for line in row.provenance_lines:
                        progress(f"      {line}")
            candidate = self._candidate_from_result(result, timeframe=timeframe)
            if candidate is not None and self._engine.should_push(candidate, force=force):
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
                did_push = False
                if push and self._settings.push_channel == "feishu_app":
                    side = "🟢 做多" if candidate.action == "open_long" else "🔴 做空"
                    outcome = self._dispatcher.dispatch(
                        build_alert_event(
                            candidate,
                            body=alert_md,
                            title=f"{side} · {symbol}",
                            observed_at=(
                                result.report.generated_at
                                if result.report is not None
                                and result.report.generated_at is not None
                                else datetime.now(timezone.utc)
                            ),
                        )
                    )
                    entry["push"] = outcome.to_dict()
                    if outcome.delivered:
                        self._engine.record_push(candidate)
                        pushed += 1
                        did_push = True
                elif force:
                    self._engine.record_push(candidate)
                    did_push = True
                if did_push:
                    row = WatchScanRow(
                        symbol=row.symbol,
                        status=row.status,
                        action=row.action,
                        bias=row.bias,
                        confidence=row.confidence,
                        one_liner=row.one_liner,
                        pushed=True,
                        provenance_lines=row.provenance_lines,
                    )
                alerts.append(entry)
            rows.append(row)
        if skipped:
            logger.info("watch prescreen skipped=%s scan_mode=%s", skipped, scan_mode)
        return WatchRunResult(
            scanned=symbols_total,
            pushed=pushed,
            alerts=alerts,
            rows=rows,
            skipped=skipped,
            volume_ping_hits=volume_ping_hits,
        )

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
        verbose: bool = False,
        trace: bool = False,
        force: bool = False,
        profile: str | None = None,
        volume_ping_filter: bool | None = None,
    ) -> None:
        interval = max(30, self._settings.poll_interval_sec)
        logger.info("watch loop every %s sec (%s min)", interval, interval // 60)
        round_no = 0
        while True:
            round_no += 1
            if verbose or trace:
                print(
                    f"\n=== watch 第 {round_no} 轮扫描 ({timeframe}) ===",
                    flush=True,
                )
            result = await self.run_once(
                symbols=symbols,
                timeframe=timeframe,
                push=push,
                verbose=verbose,
                trace=trace,
                force=force,
                profile=profile,
                volume_ping_filter=volume_ping_filter,
            )
            logger.info("watch scanned=%s pushed=%s", result.scanned, result.pushed)
            if verbose:
                print(format_watch_scan_report(result, timeframe=timeframe), flush=True)
            if verbose or trace:
                mins = interval // 60
                print(f"--- 下轮扫描 {mins} 分钟后 ---\n", flush=True)
            await asyncio.sleep(interval)
