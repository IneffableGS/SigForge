from __future__ import annotations

from dataclasses import asdict
from typing import TYPE_CHECKING

from sigforge.layer7_evolution.alpha.decay import AlphaDecayMonitor
from sigforge.layer7_evolution.alpha.analyzers import analyzers_to_dict, compute_alpha_analyzers
from sigforge.layer7_evolution.alpha.benchmark import build_benchmark_summary
from sigforge.layer7_evolution.alpha.execution_gap import build_execution_gap_report
from sigforge.layer7_evolution.alpha.portfolio import (
    build_portfolio_alpha_summary,
    portfolio_alpha_to_dict,
)
from sigforge.layer7_evolution.alpha.report import AlphaReport, build_alpha_report
from sigforge.layer7_evolution.alpha.sample_progress import (
    build_live_sample_progress,
    sample_progress_to_dict,
)
from sigforge.application.factor_engine import FactorEngine
from sigforge.layer2_factor.profiles import resolve_profile
from sigforge.layer5_execution.bridge.whitelist import load_app_whitelist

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
    benchmark_bps = None
    if app.settings.alpha.benchmark != "zero":
        summary = await build_benchmark_summary(
            app.evaluation_ledger,
            app.settings.alpha,
            app.hub,
        )
        benchmark_summary = asdict(summary)
        benchmark_bps = summary.benchmark_return_bps

    whitelist = load_app_whitelist(app)
    factor_panel: dict[str, dict[str, float]] = {}
    profile_weights: dict[str, float] = {}
    try:
        engine = FactorEngine(app)
        prof = resolve_profile(app.settings, "live_alpha")
        profile_weights = prof.factor_weights
        _, factor_panel = engine.store.load_latest_panel(
            exchange=app.settings.universe.exchange,
        )
    except Exception:  # noqa: BLE001
        factor_panel = {}

    portfolio = build_portfolio_alpha_summary(
        app.evaluation_ledger,
        whitelist=whitelist,
        benchmark_return_bps=benchmark_bps,
        factor_panel=factor_panel or None,
        profile_weights=profile_weights or None,
    )
    portfolio_alpha = portfolio_alpha_to_dict(portfolio)

    sample_progress = sample_progress_to_dict(
        build_live_sample_progress(app.evaluation_ledger, app.settings.alpha)
    )
    analyzers = analyzers_to_dict(compute_alpha_analyzers(app.evaluation_ledger))

    symbols = whitelist.symbols if whitelist and whitelist.entries else list(app.settings.symbols)
    # Sprint 2B: risk evidence (Monte Carlo / stress) + TCA from real ledger /
    # bridge state — read-only, advisory sections of the ops report.
    risk_evidence = None
    try:
        from sigforge.layer7_evolution.risk_evidence import (
            build_risk_evidence,
            pnls_from_ledger,
        )

        pnls = pnls_from_ledger(app.evaluation_ledger)
        if len(pnls) >= 10:
            risk_evidence = build_risk_evidence(pnls)
    except Exception:  # noqa: BLE001 - report must never fail on evidence
        risk_evidence = None
    tca = None
    try:
        from sigforge.application.factory import _resolve_signal_bridge_path
        from sigforge.layer7_evolution.alpha.tca import tca_summary

        bridge_path = _resolve_signal_bridge_path(app.settings, app.data_dir)
        tca = tca_summary(bridge_path)
        if not tca.get("sample_count"):
            tca = None
    except Exception:  # noqa: BLE001 - report must never fail on evidence
        tca = None
    # Sprint 3A Commit 4: orderbook IC/OOS replay evidence (SIMULATED /
    # RESEARCH_ONLY — pipeline integrity, not live alpha validity).
    orderbook_evidence = None
    try:
        from sigforge.layer7_evolution.alpha.orderbook_evidence import (
            run_orderbook_evidence_replay,
        )

        orderbook_evidence = run_orderbook_evidence_replay().to_dict()
    except Exception:  # noqa: BLE001 - report must never fail on evidence
        orderbook_evidence = None
    # Sprint 6: model provenance (model_id + config fingerprint) from trained
    # artifacts - traceability only, never affects decisions.
    model_provenance = None
    try:
        from sigforge.application.factory import _rebase_artifact_dir
        from sigforge.layer2_forecast.training.artifact import (
            artifact_path_for,
            load_artifact_metadata,
        )

        art_dir = _rebase_artifact_dir(app.settings, app.data_dir).forecast.prediction.artifact_dir
        default_horizon = app.settings.forecast.default_horizon
        model_provenance = {}
        for symbol in symbols[:5]:
            meta = load_artifact_metadata(
                artifact_path_for(art_dir, symbol, horizon=default_horizon)
            )
            if meta.get("model_id"):
                model_provenance[symbol] = {
                    "model_id": meta["model_id"],
                    "config_fingerprint": meta.get("config_fingerprint"),
                    "artifact_fingerprint": meta.get("artifact_fingerprint"),
                }
        if not model_provenance:
            model_provenance = None
    except Exception:  # noqa: BLE001 - report must never fail on evidence
        model_provenance = None
    return build_alpha_report(
        ledger=app.evaluation_ledger,
        alpha_settings=app.settings.alpha,
        signal_store=app.signal_store,
        decay_monitor=decay_monitor,
        symbols=symbols,
        benchmark_summary=benchmark_summary,
        portfolio_alpha=portfolio_alpha,
        sample_progress=sample_progress,
        analyzers=analyzers,
        risk_evidence=risk_evidence,
        tca=tca,
        orderbook_evidence=orderbook_evidence,
        model_provenance=model_provenance,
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
