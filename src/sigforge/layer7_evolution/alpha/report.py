from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from sigforge.core.config.settings import AlphaSettings
from sigforge.layer7_evolution.alpha.metrics import (
    ALPHA_KINDS,
    LayerMetrics,
    SignalHitRate,
    aggregate_from_ledger,
    aggregate_signal_hit_rate,
)
from sigforge.layer7_evolution.ledger import EvaluationLedger
from sigforge.persistence.signal_store import SignalStore

if TYPE_CHECKING:
    from sigforge.layer7_evolution.alpha.decay import AlphaDecayMonitor


@dataclass
class AlphaReport:
    enabled: bool
    min_edge_bps: float
    layers: dict[str, LayerMetrics]
    signal_hit_rate: SignalHitRate | None
    recent_rejections: list[dict]
    decay_snapshots: list[dict] = field(default_factory=list)
    benchmark: dict | None = None
    portfolio_alpha: dict | None = None
    sample_progress: dict | None = None
    analyzers: dict | None = None
    risk_evidence: dict | None = None
    tca: dict | None = None
    orderbook_evidence: dict | None = None
    model_provenance: dict | None = None


def build_alpha_report(
    *,
    ledger: EvaluationLedger,
    alpha_settings: AlphaSettings,
    signal_store: SignalStore | None = None,
    decay_monitor: AlphaDecayMonitor | None = None,
    symbols: list[str] | None = None,
    benchmark_summary: dict | None = None,
    portfolio_alpha: dict | None = None,
    sample_progress: dict | None = None,
    analyzers: dict | None = None,
    risk_evidence: dict | None = None,
    tca: dict | None = None,
    orderbook_evidence: dict | None = None,
    model_provenance: dict | None = None,
) -> AlphaReport:
    layers, recent_rejections = aggregate_from_ledger(ledger)
    decay_snapshots: list[dict] = []
    if decay_monitor is not None and symbols:
        for symbol in symbols:
            decay_snapshots.append(decay_monitor.snapshot(symbol))
    return AlphaReport(
        enabled=alpha_settings.enabled,
        min_edge_bps=alpha_settings.min_edge_bps,
        layers=layers,
        signal_hit_rate=aggregate_signal_hit_rate(signal_store),
        recent_rejections=recent_rejections,
        decay_snapshots=decay_snapshots,
        benchmark=benchmark_summary,
        portfolio_alpha=portfolio_alpha,
        sample_progress=sample_progress,
        analyzers=analyzers,
        risk_evidence=risk_evidence,
        tca=tca,
        orderbook_evidence=orderbook_evidence,
        model_provenance=model_provenance,
    )


def _format_bps(value: float | None) -> str:
    if value is None:
        return "n/a"
    return f"{value:.2f}"


def _layer_to_dict(layer: LayerMetrics) -> dict:
    row = {
        "kind": layer.kind,
        "count": layer.count,
        "mean_alpha_bps": layer.mean_alpha_bps,
        "latest_created_at": layer.latest_created_at,
    }
    if layer.kind == "signal_alpha":
        row["rejected_count"] = layer.rejected_count
    return row


def report_to_dict(report: AlphaReport) -> dict:
    payload: dict = {
        "enabled": report.enabled,
        "min_edge_bps": report.min_edge_bps,
        "layers": {kind: _layer_to_dict(report.layers[kind]) for kind in ALPHA_KINDS},
        "recent_rejections": report.recent_rejections,
    }
    if report.signal_hit_rate is not None:
        payload["signal_hit_rate"] = {
            "total_evaluated": report.signal_hit_rate.total_evaluated,
            "correct": report.signal_hit_rate.correct,
            "hit_rate": report.signal_hit_rate.hit_rate,
        }
    if report.decay_snapshots:
        payload["decay_snapshots"] = report.decay_snapshots
    if report.benchmark:
        payload["benchmark"] = report.benchmark
    if report.portfolio_alpha:
        payload["portfolio_alpha"] = report.portfolio_alpha
    if report.sample_progress:
        payload["sample_progress"] = report.sample_progress
    if report.analyzers:
        payload["analyzers"] = report.analyzers
    if report.risk_evidence:
        payload["risk_evidence"] = report.risk_evidence
    if report.tca:
        payload["tca"] = report.tca
    if report.orderbook_evidence:
        payload["orderbook_evidence"] = report.orderbook_evidence
    if report.model_provenance:
        payload["model_provenance"] = report.model_provenance
    return payload


def render_text(report: AlphaReport) -> str:
    lines = [
        "Alpha Summary",
        f"  enabled={report.enabled}  min_edge_bps={report.min_edge_bps:.1f}",
        "",
        "By Layer",
    ]
    labels = {
        "research_alpha": "research",
        "signal_alpha": "signal",
        "paper_alpha": "paper",
        "live_alpha": "live",
        "execution_gap": "execution_gap",
    }
    for kind in ALPHA_KINDS:
        layer = report.layers[kind]
        label = labels[kind]
        rejected = f"  rejected={layer.rejected_count}" if kind == "signal_alpha" else ""
        latest = layer.latest_created_at or "n/a"
        lines.append(
            f"  {label}: count={layer.count}  mean_bps={_format_bps(layer.mean_alpha_bps)}"
            f"{rejected}  latest={latest}"
        )

    if report.signal_hit_rate is not None:
        hr = report.signal_hit_rate
        lines.extend(
            [
                "",
                "Signal Hit Rate",
                f"  evaluated={hr.total_evaluated}  correct={hr.correct}  "
                f"hit_rate={hr.hit_rate:.1%}",
            ]
        )

    if report.decay_snapshots:
        metric_label = report.decay_snapshots[0].get("metric", "decay")
        lines.extend(["", f"Signal Decay ({metric_label})"])
        for snap in report.decay_snapshots:
            ic_part = f"  ic={snap['ic']:.3f}" if snap.get("ic") is not None else ""
            hr_part = f"  hit_rate={snap['hit_rate']:.1%}" if snap.get("hit_rate") is not None else ""
            lines.append(
                f"  {snap['symbol']}: decay={snap['decay']:.3f}{ic_part}{hr_part}  "
                f"samples={snap['sample_count']}/{snap['min_samples']}"
            )

    if report.benchmark:
        b = report.benchmark
        lines.extend(
            [
                "",
                "Benchmark vs Buy-Hold",
                f"  mode={b.get('benchmark')}  symbol={b.get('benchmark_symbol')}",
                f"  live_count={b.get('live_count')}  mean_live_bps={_format_bps(b.get('mean_live_alpha_bps'))}",
                f"  benchmark_bps={_format_bps(b.get('benchmark_return_bps'))}  "
                f"excess_bps={_format_bps(b.get('excess_alpha_bps'))}",
            ]
        )
        if b.get("message"):
            lines.append(f"  note={b['message']}")

    if report.portfolio_alpha:
        p = report.portfolio_alpha
        lines.extend(
            [
                "",
                "Portfolio Alpha",
                f"  symbols={p.get('symbol_count')}  weighting={p.get('weighting')}",
                f"  mean_bps={_format_bps(p.get('mean_alpha_bps'))}  "
                f"excess_bps={_format_bps(p.get('excess_alpha_bps'))}",
            ]
        )
        if p.get("message"):
            lines.append(f"  note={p['message']}")

    if report.sample_progress:
        s = report.sample_progress
        lines.extend(
            [
                "",
                "Live Sample Progress",
                f"  samples={s.get('live_count')}/{s.get('min_samples')}  remaining={s.get('remaining')}",
                f"  progress={s.get('progress_pct', 0):.0f}%  gate_ready={s.get('gate_ready')}",
            ]
        )
        if s.get("soak_days") is not None:
            lines.append(
                f"  soak={s.get('soak_days'):.1f}/{s.get('soak_days_target')}d  "
                f"soak_ready={s.get('soak_ready')}"
            )
        if s.get("message"):
            lines.append(f"  note={s['message']}")

    if report.analyzers:
        a = report.analyzers
        lines.extend(
            [
                "",
                "Performance Analyzers (live_alpha)",
                f"  sharpe={_format_bps(a.get('sharpe_ratio'))}  "
                f"max_dd_pct={_format_bps(a.get('max_drawdown_pct'))}  "
                f"sqn={_format_bps(a.get('sqn'))}  n={a.get('sample_n', 0)}",
            ]
        )
        if a.get("message"):
            lines.append(f"  note={a['message']}")

    lines.extend(["", "Recent Rejections (signal_alpha)"])
    if not report.recent_rejections:
        lines.append("  (none)")
    else:
        for row in report.recent_rejections:
            reason = row.get("reason") or "-"
            lines.append(f"  [{row['created_at']}] reason={reason}")

    return "\n".join(lines)


def render_json(report: AlphaReport) -> str:
    return json.dumps(report_to_dict(report), ensure_ascii=False, indent=2)
