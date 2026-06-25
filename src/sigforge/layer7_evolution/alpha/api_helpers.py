from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.alpha.decay import AlphaDecayMonitor
from sigforge.layer7_evolution.alpha.benchmark import build_benchmark_summary
from sigforge.layer7_evolution.alpha.execution_gap import build_execution_gap_report
from sigforge.layer7_evolution.alpha.report import AlphaReport, build_alpha_report

if TYPE_CHECKING:
    from sigforge.application.factory import SigForgeApp


async def build_full_alpha_report(app: SigForgeApp) -> AlphaReport | None:
    if app.evaluation_ledger is None or app.settings is None:
        return None

    decay_monitor = None
    if app.signal_store is not None and app.settings.alpha.enabled:
        decay_monitor = AlphaDecayMonitor(
            app.signal_store,
            window_days=app.settings.alpha.decay_window_days,
            metric=app.settings.alpha.decay_metric,
        )

    benchmark_summary = None
    if app.settings.alpha.benchmark != "zero":
        summary = await build_benchmark_summary(
            app.evaluation_ledger,
            app.settings.alpha,
            app.hub,
        )
        benchmark_summary = asdict(summary)

    symbols = list(app.settings.symbols)
    return build_alpha_report(
        ledger=app.evaluation_ledger,
        alpha_settings=app.settings.alpha,
        signal_store=app.signal_store,
        decay_monitor=decay_monitor,
        symbols=symbols,
        benchmark_summary=benchmark_summary,
    )


def build_execution_gap_payload(app: SigForgeApp, *, limit: int = 50) -> dict | None:
    if app.evaluation_ledger is None:
        return None
    report = build_execution_gap_report(app.evaluation_ledger, limit=limit)
    return {
        "count": report.count,
        "mean_gap_bps": report.mean_gap_bps,
        "p50_gap_bps": report.p50_gap_bps,
        "p95_gap_bps": report.p95_gap_bps,
        "max_gap_bps": report.max_gap_bps,
        "rows": [
            {
                "trace_id": r.trace_id,
                "symbol": r.symbol,
                "regime": r.regime,
                "gap_bps": r.gap_bps,
                "fill_price": r.fill_price,
                "expected_price": r.expected_price,
                "created_at": r.created_at,
            }
            for r in report.rows
        ],
    }
