"""Outer read-only result adapter & 10D RunLineage for exploratory backtest engines.

Projects outputs of existing exploratory engines (``weekly_backtest/1``,
``model_experiment/1``, ``intraday_backtest/1``, ``factor_portfolio_backtest/1``,
``deep_sequence_torch/1``) into a common read-only envelope WITHOUT modifying
historical engine formulas, WITHOUT hiding statistical differences, and WITHOUT
creating a third Research Entry or ``UnifiedPortfolioBacktester``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from sigforge.application.cost_semantics import (
    COST_STATUS_NOT_MODELED,
    ResearchCostBinding,
    build_research_cost_binding,
)
from sigforge.contracts.risk_metrics import (
    MetricsSemantics,
    cagr,
    calmar,
    max_drawdown,
    max_drawdown_from_equity,
    sharpe,
    sortino,
)
from sigforge.core.canonical_json import canonical_json

ENVELOPE_VERSION = "exploratory-result-envelope-v1"
CREDIBILITY_STATES = ("VERIFIED", "PARTIAL", "NOT_VERIFIED")
LINEAGE_SLOTS = (
    "source_identity",
    "source_file_hashes",
    "store_file_hashes",
    "query_spec_hash",
    "logical_dataset_hash",
    "schema_version",
    "universe_snapshot",
    "quality_report_hash",
    "semantic_output_hash",
    "artifact_byte_hashes",
)


@dataclass(frozen=True)
class RunLineage:
    """10-slot provenance contract for an exploratory research run."""

    source_identity: str | None = None
    source_file_hashes: dict[str, str] | None = None
    store_file_hashes: dict[str, str] | None = None
    query_spec_hash: str | None = None
    logical_dataset_hash: str | None = None
    schema_version: str | None = None
    universe_snapshot: dict[str, Any] | None = None
    quality_report_hash: str | None = None
    semantic_output_hash: str = ""
    artifact_byte_hashes: dict[str, str] | None = None

    def completeness(self) -> dict[str, bool]:
        return {slot: bool(getattr(self, slot)) for slot in LINEAGE_SLOTS}

    def to_dict(self) -> dict[str, Any]:
        return {
            "source_identity": self.source_identity,
            "source_file_hashes": dict(self.source_file_hashes) if self.source_file_hashes else None,
            "store_file_hashes": dict(self.store_file_hashes) if self.store_file_hashes else None,
            "query_spec_hash": self.query_spec_hash,
            "logical_dataset_hash": self.logical_dataset_hash,
            "schema_version": self.schema_version,
            "universe_snapshot": dict(self.universe_snapshot) if self.universe_snapshot else None,
            "quality_report_hash": self.quality_report_hash,
            "semantic_output_hash": self.semantic_output_hash,
            "artifact_byte_hashes": dict(self.artifact_byte_hashes) if self.artifact_byte_hashes else None,
            "completeness": self.completeness(),
        }


@dataclass(frozen=True)
class ValidationProtocolSummary:
    """Explicit record of what statistical validation was actually executed."""

    protocol: str
    purge_gap: int | None
    post_test_embargo: str
    bootstrap_used: bool
    dsr_evaluated: bool
    pbo_evaluated: bool
    notes: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "protocol": self.protocol,
            "purge_gap": self.purge_gap,
            "post_test_embargo": self.post_test_embargo,
            "bootstrap_used": self.bootstrap_used,
            "dsr_evaluated": self.dsr_evaluated,
            "pbo_evaluated": self.pbo_evaluated,
            "notes": self.notes,
        }


@dataclass(frozen=True)
class ResearchCredibility:
    """Four independent credibility dimensions (never collapsed into one score)."""

    data_integrity: str
    statistical_validity: str
    economic_validity: str
    reproducibility: str
    notes: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        for dim in ("data_integrity", "statistical_validity", "economic_validity", "reproducibility"):
            val = getattr(self, dim)
            if val not in CREDIBILITY_STATES:
                raise ValueError(f"invalid credibility state for {dim}: {val!r}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "data_integrity": self.data_integrity,
            "statistical_validity": self.statistical_validity,
            "economic_validity": self.economic_validity,
            "reproducibility": self.reproducibility,
            "notes": dict(self.notes),
        }


@dataclass(frozen=True)
class ExploratoryResultEnvelope:
    """Lossless outer read-only projection of an exploratory backtest result."""

    engine_id: str
    record_id: str | None
    time_window: dict[str, str | None]
    universe: str | None
    metrics_semantics: MetricsSemantics
    standardized_metrics: dict[str, float | int | None]
    cost_binding: ResearchCostBinding
    lineage: RunLineage
    validation_protocol: ValidationProtocolSummary
    credibility: ResearchCredibility
    raw_result: dict[str, Any]
    envelope_version: str = ENVELOPE_VERSION
    stat_kind: str = "EXPLORATORY"
    authorizes_orders: bool = False

    def __post_init__(self) -> None:
        if self.stat_kind != "EXPLORATORY":
            raise ValueError(f"exploratory envelope must keep stat_kind='EXPLORATORY', got {self.stat_kind!r}")
        if self.authorizes_orders is not False:
            raise ValueError("exploratory envelope must never authorize orders (authorizes_orders=False)")

    def to_dict(self) -> dict[str, Any]:
        return {
            "envelope_version": self.envelope_version,
            "engine_id": self.engine_id,
            "record_id": self.record_id,
            "stat_kind": self.stat_kind,
            "authorizes_orders": self.authorizes_orders,
            "time_window": dict(self.time_window),
            "universe": self.universe,
            "metrics_semantics": self.metrics_semantics.to_dict(),
            "standardized_metrics": dict(self.standardized_metrics),
            "cost_binding": self.cost_binding.to_payload(),
            "lineage": self.lineage.to_dict(),
            "validation_protocol": self.validation_protocol.to_dict(),
            "credibility": self.credibility.to_dict(),
            "raw_result": dict(self.raw_result),
        }


def _sha256_file(path: Path) -> str | None:
    if not path.is_file():
        return None
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _file_hashes(paths: Mapping[str, Path] | None) -> dict[str, str] | None:
    if not paths:
        return None
    out: dict[str, str] = {}
    for label, path in sorted(paths.items()):
        digest = _sha256_file(Path(path))
        if digest is not None:
            out[str(label)] = digest
    return out or None


def _semantic_output_hash(engine_id: str, summary: Mapping[str, Any], raw: Mapping[str, Any]) -> str:
    payload = {
        "engine_id": engine_id,
        "spec_sha256": raw.get("spec_sha256"),
        "summary": {k: v for k, v in summary.items() if k not in ("evaluated_at", "generated_at")},
    }
    return hashlib.sha256(canonical_json(payload).encode("utf-8")).hexdigest()


def _to_plain_dict(obj: Any) -> dict[str, Any]:
    if isinstance(obj, Mapping):
        return dict(obj)
    if hasattr(obj, "model_dump"):
        return dict(obj.model_dump(mode="json"))
    raise ValueError("UNSUPPORTED_EXPLORATORY_RESULT")


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    try:
        return float(val)
    except (TypeError, ValueError):
        return None


def _extract_validation_flags(
    raw: Mapping[str, Any], *, legacy_dsr: bool = False
) -> tuple[bool, bool]:
    diag = raw.get("validation_diagnostics")
    dsr_ok = legacy_dsr
    pbo_ok = False
    if isinstance(diag, Mapping):
        dsr_block = diag.get("deflated_sharpe")
        if isinstance(dsr_block, Mapping) and dsr_block.get("status") == "EVALUATED":
            dsr_ok = True
        pbo_block = diag.get("pbo")
        if isinstance(pbo_block, Mapping) and pbo_block.get("status") == "EVALUATED":
            pbo_ok = True
    return dsr_ok, pbo_ok


def _semantics_from_dict(raw: Mapping[str, Any]) -> MetricsSemantics:
    return MetricsSemantics(
        return_compounding=str(raw["return_compounding"]),
        annualization_basis=str(raw["annualization_basis"]),
        periods_per_year=_safe_float(raw.get("periods_per_year")),
        ddof=int(raw["ddof"]),
        risk_free_rate=float(raw.get("risk_free_rate", 0.0)),
        mdd_basis=str(raw.get("mdd_basis", "compounded_period_returns")),
        notes=str(raw.get("notes", "")),
    )


def adapt_weekly_result(
    result: Mapping[str, Any],
    *,
    artifact_paths: Mapping[str, Path] | None = None,
    store_paths: Mapping[str, Path] | None = None,
    universe_fingerprint: str | None = None,
) -> ExploratoryResultEnvelope:
    raw = dict(result)
    kind = str(raw.get("kind") or "strategy_spec")
    spec = dict(raw.get("spec") or {})
    engine_id = str(spec.get("engine") or ("model_experiment/1" if kind == "model_experiment" else "weekly_backtest/1"))
    if engine_id not in ("weekly_backtest/1", "model_experiment/1"):
        engine_id = "model_experiment/1" if kind == "model_experiment" else "weekly_backtest/1"
    summary = dict(raw.get("summary") or {})
    weeks: Sequence[Mapping[str, Any]] = raw.get("weeks") or ()
    net_returns = [float(w["net"]) for w in weeks if isinstance(w, Mapping) and w.get("net") is not None]

    ppy = 52.0
    mdd_val = _safe_float(summary.get("max_drawdown"))
    if mdd_val is None and net_returns:
        mdd_val = max_drawdown(net_returns)
    cagr_val = cagr(net_returns, periods_per_year=ppy) if net_returns else None
    sortino_val = sortino(net_returns, periods_per_year=ppy) if net_returns else None
    calmar_val = calmar(annualized_return=cagr_val, max_dd=mdd_val) if (cagr_val is not None and mdd_val is not None) else None
    sharpe_val = _safe_float(summary.get("sharpe_annualized"))
    if sharpe_val is None and net_returns:
        sharpe_val = sharpe(net_returns, periods_per_year=ppy)

    metrics_sem = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="weekly_52",
        periods_per_year=ppy,
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="compounded_period_returns",
        notes="weekly Sunday-close to Sunday-close returns",
    )
    standardized = {
        "sharpe_annualized": sharpe_val,
        "sortino_annualized": sortino_val,
        "cagr": cagr_val,
        "calmar": calmar_val,
        "total_return": _safe_float(summary.get("total_return")),
        "max_drawdown": mdd_val,
        "mean_period_return": _safe_float(summary.get("mean_weekly")),
        "period_std": _safe_float(summary.get("std_weekly")),
        "mean_turnover": _safe_float(summary.get("mean_turnover")),
        "periods": len(net_returns) or summary.get("weeks"),
    }

    cost_cfg = dict(spec.get("book") or {}) if kind == "model_experiment" else spec
    cost_binding = build_research_cost_binding(engine_id, cost_cfg)

    store_hashes = _file_hashes(store_paths)
    art_hashes = _file_hashes(artifact_paths)
    uni_name = spec.get("universe")
    uni_snap = {"universe": uni_name, "fingerprint": universe_fingerprint} if (uni_name or universe_fingerprint) else None
    wf = dict(spec.get("walk_forward") or {})
    funding_diag = raw.get("funding_diagnostics")
    quality_report_hash = (
        hashlib.sha256(canonical_json(dict(funding_diag)).encode("utf-8")).hexdigest()
        if isinstance(funding_diag, Mapping)
        else None
    )
    lineage = RunLineage(
        source_identity="universe100_weekly_stores",
        store_file_hashes=store_hashes,
        query_spec_hash=raw.get("spec_sha256"),
        schema_version=engine_id,
        universe_snapshot=uni_snap,
        quality_report_hash=quality_report_hash,
        semantic_output_hash=_semantic_output_hash(engine_id, summary, raw),
        artifact_byte_hashes=art_hashes,
    )

    is_model = kind == "model_experiment"
    dsr_ok, pbo_ok = _extract_validation_flags(
        raw, legacy_dsr=summary.get("deflated_sharpe_probability") is not None
    )
    val_proto = ValidationProtocolSummary(
        protocol=str(spec.get("protocol") or "weekly_exploration_bootstrap"),
        purge_gap=7 if is_model else None,
        post_test_embargo="NOT_IMPLEMENTED",
        bootstrap_used=summary.get("p_positive") is not None or summary.get("p_positive_2x_cost") is not None,
        dsr_evaluated=dsr_ok,
        pbo_evaluated=pbo_ok,
        notes=(
            "moving-block bootstrap evaluated; DSR diagnostic evaluated"
            if dsr_ok
            else "moving-block bootstrap evaluated; DSR and PBO not wired into legacy weekly run"
        ),
    )
    if isinstance(funding_diag, Mapping):
        data_integrity_note = (
            f"monthly PIT membership; funding coverage={funding_diag.get('status')} "
            f"(coverage_ratio={funding_diag.get('coverage_ratio')}, "
            f"silent_zero_fallback={funding_diag.get('has_silent_zero_fallback')}, "
            f"intervals_hours={funding_diag.get('observed_intervals_hours')})"
        )
    else:
        data_integrity_note = "monthly PIT membership used; missing funding records zero-filled in legacy weekly_backtest"
    if dsr_ok and pbo_ok:
        stat_note = "block bootstrap, DSR, and PBO evaluated"
    elif dsr_ok:
        stat_note = "block bootstrap and DSR diagnostic evaluated; multi-config PBO evaluated via application registry"
    else:
        stat_note = "block bootstrap run; DSR/PBO not evaluated in job"
    credibility = ResearchCredibility(
        data_integrity="PARTIAL",
        statistical_validity="PARTIAL",
        economic_validity="PARTIAL",
        reproducibility="VERIFIED" if (raw.get("spec_sha256") and store_hashes) else "PARTIAL",
        notes={
            "data_integrity": data_integrity_note,
            "statistical_validity": stat_note,
            "economic_validity": "calibrated blended 8.5 bps/side + historical funding; 2x stress reported",
            "reproducibility": "spec_sha256 + store hashes present" if (raw.get("spec_sha256") and store_hashes) else "store_file_hashes / logical_dataset_hash absent",
        },
    )
    time_win = (
        {"start": wf.get("oos_start"), "end": wf.get("oos_end")}
        if is_model
        else {"start": spec.get("start"), "end": spec.get("end")}
    )
    return ExploratoryResultEnvelope(
        engine_id=engine_id,
        record_id=raw.get("record_id"),
        time_window=time_win,
        universe=str(uni_name) if uni_name is not None else None,
        metrics_semantics=metrics_sem,
        standardized_metrics=standardized,
        cost_binding=cost_binding,
        lineage=lineage,
        validation_protocol=val_proto,
        credibility=credibility,
        raw_result=raw,
    )


def adapt_intraday_result(
    result: Mapping[str, Any],
    *,
    artifact_paths: Mapping[str, Path] | None = None,
) -> ExploratoryResultEnvelope:
    raw = dict(result)
    spec = dict(raw.get("spec") or {})
    summary = dict(raw.get("summary") or {})
    engine_id = "intraday_backtest/1"

    raw_sem = summary.get("metrics_semantics")
    if isinstance(raw_sem, Mapping):
        metrics_sem = _semantics_from_dict(raw_sem)
        ann_days = float(metrics_sem.periods_per_year or 365.0)
    else:
        metrics_sem = MetricsSemantics(
            return_compounding="static_initial_equity",
            annualization_basis="trading_days_252",
            periods_per_year=252.0,
            ddof=1,
            risk_free_rate=0.0,
            mdd_basis="equity_curve",
            notes="legacy intraday summary without metrics_semantics (preserved as-is)",
        )
        ann_days = 252.0

    daily_rows: Sequence[Mapping[str, Any]] = raw.get("daily_pnl") or ()
    init_eq = _safe_float(summary.get("initial_equity"))
    daily_rets: list[float] = []
    if init_eq and init_eq > 0 and daily_rows:
        running = init_eq
        for row in daily_rows:
            if not isinstance(row, Mapping) or row.get("net_pnl") is None:
                continue
            pnl = float(row["net_pnl"])
            if running > 0:
                daily_rets.append(pnl / running)
            running += pnl

    mdd_pct = _safe_float(summary.get("max_drawdown_pct"))
    mdd_frac = (mdd_pct / 100.0) if mdd_pct is not None else None
    sortino_val = _safe_float(summary.get("daily_sortino"))
    if sortino_val is None and daily_rets:
        sortino_val = sortino(daily_rets, periods_per_year=ann_days)
    cagr_val = _safe_float(summary.get("cagr"))
    if cagr_val is None and daily_rets:
        cagr_val = cagr(daily_rets, periods_per_year=ann_days)
    calmar_val = calmar(annualized_return=cagr_val, max_dd=mdd_frac) if (cagr_val is not None and mdd_frac is not None) else None
    total_ret_pct = _safe_float(summary.get("total_return_pct"))

    standardized = {
        "sharpe_annualized": _safe_float(summary.get("daily_sharpe")),
        "sortino_annualized": sortino_val,
        "cagr": cagr_val,
        "calmar": calmar_val,
        "total_return": (total_ret_pct / 100.0) if total_ret_pct is not None else None,
        "max_drawdown": mdd_frac,
        "win_rate": _safe_float(summary.get("win_rate")),
        "profit_factor": _safe_float(summary.get("profit_factor")),
        "trades": summary.get("trades"),
        "periods": summary.get("trading_days"),
    }

    cost_binding = build_research_cost_binding(engine_id, spec)
    cfg_snap = dict(raw.get("config_snapshot") or {})
    manifest = dict(cfg_snap.get("input_manifest") or {})
    origin = dict(manifest.get("origin") or {})
    store_sha = origin.get("store_sha256")
    art_hashes = _file_hashes(artifact_paths)
    lineage = RunLineage(
        source_identity=str(spec.get("bar_source") or cfg_snap.get("bar_source") or origin.get("bar_source") or "") or None,
        store_file_hashes={"bar_store": str(store_sha)} if store_sha else None,
        query_spec_hash=raw.get("spec_sha256"),
        logical_dataset_hash=manifest.get("research_series_sha256") or manifest.get("source_slice_sha256"),
        schema_version=manifest.get("fingerprint_algorithm") or str(raw.get("data_version") or "") or None,
        universe_snapshot={"symbol": raw.get("symbol") or spec.get("symbol")} if (raw.get("symbol") or spec.get("symbol")) else None,
        semantic_output_hash=_semantic_output_hash(engine_id, summary, raw),
        artifact_byte_hashes=art_hashes,
    )

    has_manifest = bool(manifest)
    unmodeled = cost_binding.unmodeled_components()
    dsr_ok, pbo_ok = _extract_validation_flags(raw)
    val_proto = ValidationProtocolSummary(
        protocol=str(cfg_snap.get("research_clock") or "single_asset_intraday_simulation"),
        purge_gap=None,
        post_test_embargo="NOT_APPLICABLE",
        bootstrap_used=False,
        dsr_evaluated=dsr_ok,
        pbo_evaluated=pbo_ok,
        notes=(
            "in-sample/specified-window event simulation with DSR diagnostic"
            if dsr_ok
            else "in-sample/specified-window event simulation; no walk-forward or DSR/PBO"
        ),
    )
    credibility = ResearchCredibility(
        data_integrity="VERIFIED" if has_manifest else "PARTIAL",
        statistical_validity="PARTIAL",
        economic_validity="PARTIAL" if len(unmodeled) < 6 else "NOT_VERIFIED",
        reproducibility="VERIFIED" if (has_manifest and raw.get("spec_sha256")) else "PARTIAL",
        notes={
            "data_integrity": "input_manifest verified" if has_manifest else "no input_manifest attached",
            "statistical_validity": (
                "DSR diagnostic evaluated; bootstrap and PBO evaluated via multi-run diagnostics"
                if dsr_ok
                else "single-run summary without bootstrap/DSR/PBO"
            ),
            "economic_validity": f"unmodeled cost components: {list(unmodeled)}",
            "reproducibility": "spec_sha256 + input_manifest present" if has_manifest else "missing logical_dataset_hash / store_file_hashes",
        },
    )
    return ExploratoryResultEnvelope(
        engine_id=engine_id,
        record_id=raw.get("record_id"),
        time_window={"start": spec.get("start"), "end": spec.get("end")},
        universe=str(raw.get("symbol") or spec.get("symbol") or "") or None,
        metrics_semantics=metrics_sem,
        standardized_metrics=standardized,
        cost_binding=cost_binding,
        lineage=lineage,
        validation_protocol=val_proto,
        credibility=credibility,
        raw_result=raw,
    )


def adapt_factor_portfolio_result(
    result: Any,
    *,
    spec: Mapping[str, Any] | None = None,
) -> ExploratoryResultEnvelope:
    raw = _to_plain_dict(result)
    engine_id = "factor_portfolio_backtest/1"
    cfg = dict(spec or {})
    if "turnover_cost_bps" not in cfg and "turnover_cost_bps" in raw:
        cfg["turnover_cost_bps"] = raw.get("turnover_cost_bps")

    ppy = _safe_float(raw.get("periods_per_year"))
    eq_curve_rows: Sequence[Mapping[str, Any]] = raw.get("equity_curve") or ()
    eq_vals = [float(r["equity"]) for r in eq_curve_rows if isinstance(r, Mapping) and r.get("equity") is not None]
    period_details: Sequence[Mapping[str, Any]] = raw.get("period_details") or ()
    detail_nets = [float(r["net_return"]) for r in period_details if isinstance(r, Mapping) and r.get("net_return") is not None]

    mdd_val = _safe_float(raw.get("max_drawdown"))
    if mdd_val is None and eq_vals:
        mdd_val = max_drawdown_from_equity(eq_vals)
    sortino_val = sortino(detail_nets, periods_per_year=ppy) if (ppy and len(detail_nets) >= 2 and len(detail_nets) == raw.get("periods")) else None
    cagr_val = cagr(detail_nets, periods_per_year=ppy) if (ppy and detail_nets and len(detail_nets) == raw.get("periods")) else None
    calmar_val = calmar(annualized_return=cagr_val, max_dd=mdd_val) if (cagr_val is not None and mdd_val is not None) else None

    metrics_sem = MetricsSemantics(
        return_compounding="compounded",
        annualization_basis="observed_spacing_365",
        periods_per_year=ppy,
        ddof=1,
        risk_free_rate=0.0,
        mdd_basis="equity_curve",
        notes="non-overlapping top-k equal-weight factor portfolio",
    )
    standardized = {
        "sharpe_annualized": _safe_float(raw.get("sharpe")),
        "sortino_annualized": sortino_val,
        "cagr": cagr_val,
        "calmar": calmar_val,
        "total_return": _safe_float(raw.get("total_return")),
        "max_drawdown": mdd_val,
        "mean_period_return": _safe_float(raw.get("mean_period_return")),
        "mean_turnover": _safe_float(raw.get("mean_turnover")),
        "periods": raw.get("periods"),
    }
    cost_binding = build_research_cost_binding(engine_id, cfg)
    summary_slice = {k: v for k, v in raw.items() if k not in ("equity_curve", "period_details")}
    lineage = RunLineage(
        source_identity="FactorPanelStore",
        query_spec_hash=raw.get("spec_sha256") or cfg.get("spec_sha256"),
        schema_version=engine_id,
        universe_snapshot={"profile": raw.get("profile"), "top_k": raw.get("top_k")} if raw.get("profile") is not None else None,
        semantic_output_hash=_semantic_output_hash(engine_id, summary_slice, raw),
    )
    val_proto = ValidationProtocolSummary(
        protocol="non_overlapping_panel_backtest",
        purge_gap=None,
        post_test_embargo="NOT_APPLICABLE",
        bootstrap_used=False,
        dsr_evaluated=False,
        pbo_evaluated=False,
        notes="enforces rebalance spacing >= horizon_hours; no bootstrap/DSR/PBO attached",
    )
    credibility = ResearchCredibility(
        data_integrity="PARTIAL",
        statistical_validity="PARTIAL",
        economic_validity="PARTIAL",
        reproducibility="PARTIAL",
        notes={
            "data_integrity": "FactorPanelStore lacks store/logical dataset hashes in result",
            "statistical_validity": "no DSR/PBO attached to factor portfolio result",
            "economic_validity": "hypothetical turnover cost only; funding NOT_MODELED",
            "reproducibility": "semantic_output_hash computed; store/logical dataset hashes absent",
        },
    )
    start_ts = str(eq_curve_rows[0]["ts"]) if eq_curve_rows and "ts" in eq_curve_rows[0] else None
    end_ts = str(eq_curve_rows[-1]["ts"]) if eq_curve_rows and "ts" in eq_curve_rows[-1] else None
    return ExploratoryResultEnvelope(
        engine_id=engine_id,
        record_id=raw.get("record_id"),
        time_window={"start": start_ts, "end": end_ts, "window_days": str(raw.get("window_days")) if raw.get("window_days") is not None else None},
        universe=str(raw.get("profile") or "") or None,
        metrics_semantics=metrics_sem,
        standardized_metrics=standardized,
        cost_binding=cost_binding,
        lineage=lineage,
        validation_protocol=val_proto,
        credibility=credibility,
        raw_result=raw,
    )


def adapt_deep_sequence_result(
    result: Mapping[str, Any],
    *,
    artifact_paths: Mapping[str, Path] | None = None,
) -> ExploratoryResultEnvelope:
    raw = dict(result)
    spec = dict(raw.get("spec") or {})
    summary = dict(raw.get("summary") or {})
    engine_id = str(spec.get("engine") or "deep_sequence_torch/1")

    raw_sem = summary.get("metrics_semantics")
    if isinstance(raw_sem, Mapping):
        metrics_sem = _semantics_from_dict(raw_sem)
    else:
        tf = int(spec.get("timeframe_minutes") or summary.get("timeframe_minutes") or 15)
        hz = int(spec.get("horizon_bars") or 3)
        ppy = (365.0 * 1440.0) / max(1, tf * hz)
        metrics_sem = MetricsSemantics(
            return_compounding="additive",
            annualization_basis="crypto_24x7_bars",
            periods_per_year=ppy,
            ddof=0,
            risk_free_rate=0.0,
            mdd_basis="additive_cumsum_pct",
            notes="legacy deep_sequence summary before Batch 1 ddof=1/compounded fix",
        )

    tot_ret_pct = _safe_float(summary.get("total_return_pct"))
    mdd_pct = _safe_float(summary.get("max_drawdown_pct"))
    cagr_val = _safe_float(summary.get("cagr"))
    mdd_frac = (mdd_pct / 100.0) if mdd_pct is not None else None
    calmar_val = calmar(annualized_return=cagr_val, max_dd=mdd_frac) if (cagr_val is not None and mdd_frac is not None) else None

    standardized = {
        "sharpe_annualized": _safe_float(summary.get("sharpe_annualized")),
        "sortino_annualized": _safe_float(summary.get("sortino_annualized")),
        "cagr": cagr_val,
        "calmar": calmar_val,
        "total_return": (tot_ret_pct / 100.0) if tot_ret_pct is not None else None,
        "max_drawdown": mdd_frac,
        "rank_ic": _safe_float(summary.get("rank_ic")),
        "hit_rate": _safe_float(summary.get("hit_rate")),
        "periods": summary.get("oos_steps"),
    }
    cost_binding = build_research_cost_binding(engine_id, spec)
    art_hashes = _file_hashes(artifact_paths)
    input_lineage = raw.get("input_lineage")
    logical_hash = (
        str(input_lineage.get("logical_dataset_hash") or "") or None
        if isinstance(input_lineage, Mapping)
        else None
    )
    baseline_cmp = raw.get("baseline_comparison")
    quality_hash = (
        hashlib.sha256(canonical_json(dict(baseline_cmp)).encode("utf-8")).hexdigest()
        if isinstance(baseline_cmp, Mapping)
        else None
    )
    lineage = RunLineage(
        source_identity=str(spec.get("bar_source") or "") or None,
        query_spec_hash=raw.get("spec_sha256"),
        logical_dataset_hash=logical_hash,
        schema_version=str(spec.get("protocol") or engine_id),
        universe_snapshot={"symbol": summary.get("symbol") or spec.get("symbol")} if (summary.get("symbol") or spec.get("symbol")) else None,
        quality_report_hash=quality_hash,
        semantic_output_hash=_semantic_output_hash(engine_id, summary, raw),
        artifact_byte_hashes=art_hashes,
    )
    hz = int(spec.get("horizon_bars") or 3)
    dsr_ok, pbo_ok = _extract_validation_flags(raw)
    val_proto = ValidationProtocolSummary(
        protocol=str(spec.get("protocol") or "intraday_sequence_wf/1"),
        purge_gap=hz + 2,
        post_test_embargo="NOT_IMPLEMENTED",
        bootstrap_used=False,
        dsr_evaluated=dsr_ok,
        pbo_evaluated=pbo_ok,
        notes=(
            "chronological expanding walk-forward with purge_gap=horizon+2 and DSR diagnostic"
            if dsr_ok
            else "chronological expanding walk-forward with purge_gap=horizon+2; no DSR/PBO"
        ),
    )
    has_repro = bool(raw.get("spec_sha256") and logical_hash)
    credibility = ResearchCredibility(
        data_integrity="PARTIAL",
        statistical_validity="PARTIAL",
        economic_validity="PARTIAL",
        reproducibility="VERIFIED" if has_repro else "PARTIAL",
        notes={
            "data_integrity": (
                "logical_dataset_hash present for OHLCV input slice; store_file_hashes absent"
                if logical_hash
                else "missing store/logical dataset hashes"
            ),
            "statistical_validity": (
                "walk-forward purged with DSR diagnostic and causal baseline comparison"
                if (dsr_ok and quality_hash)
                else (
                    "walk-forward purged with DSR diagnostic"
                    if dsr_ok
                    else "walk-forward purged; no bootstrap/DSR/PBO"
                )
            ),
            "economic_validity": "assumed per-side turnover fee only; slippage & funding NOT_MODELED",
            "reproducibility": (
                "spec_sha256 + seed + logical_dataset_hash present"
                if has_repro
                else "spec_sha256 + seed present; store/logical dataset hashes absent"
            ),
        },
    )
    return ExploratoryResultEnvelope(
        engine_id=engine_id,
        record_id=raw.get("record_id"),
        time_window={"start": spec.get("start"), "end": spec.get("end")},
        universe=str(summary.get("symbol") or spec.get("symbol") or "") or None,
        metrics_semantics=metrics_sem,
        standardized_metrics=standardized,
        cost_binding=cost_binding,
        lineage=lineage,
        validation_protocol=val_proto,
        credibility=credibility,
        raw_result=raw,
    )


def adapt_stat_arb_result(
    result: Mapping[str, Any],
    *,
    artifact_paths: Mapping[str, Path] | None = None,
    store_paths: Mapping[str, Path] | None = None,
) -> ExploratoryResultEnvelope:
    raw = dict(result)
    spec = dict(raw.get("spec") or {})
    summary = dict(raw.get("summary") or {})
    engine_id = str(spec.get("engine") or "stat_arb_pairs/1")

    raw_sem = summary.get("metrics_semantics")
    if isinstance(raw_sem, Mapping):
        metrics_sem = _semantics_from_dict(raw_sem)
    else:
        bar_hours = _safe_float(spec.get("bar_hours")) or 24.0
        ppy = (365.0 * 24.0) / max(1e-6, bar_hours)
        metrics_sem = MetricsSemantics(
            return_compounding="compounded",
            annualization_basis="crypto_24x7_bars",
            periods_per_year=ppy,
            ddof=1,
            risk_free_rate=0.0,
            mdd_basis="compounded_period_returns",
            notes="causal rolling OLS hedge ratio dual-leg pair spread simulation",
        )

    standardized = {
        "sharpe_annualized": _safe_float(summary.get("sharpe_annualized")),
        "sortino_annualized": _safe_float(summary.get("sortino_annualized")),
        "cagr": _safe_float(summary.get("cagr")),
        "calmar": _safe_float(summary.get("calmar")),
        "total_return": _safe_float(summary.get("total_return")),
        "max_drawdown": _safe_float(summary.get("max_drawdown")),
        "mean_period_return": _safe_float(summary.get("mean_period_return")),
        "period_std": _safe_float(summary.get("period_std")),
        "mean_turnover": _safe_float(summary.get("mean_turnover")),
        "periods": summary.get("periods"),
        "trades": summary.get("trades"),
    }

    cost_binding = build_research_cost_binding(engine_id, spec)
    store_hashes = _file_hashes(store_paths)
    art_hashes = _file_hashes(artifact_paths)
    funding_diag = raw.get("funding_diagnostics")
    coint_diag = raw.get("cointegration_diagnostics")
    hygiene_diag = raw.get("data_hygiene")
    quality_payload = {
        "funding_diagnostics": dict(funding_diag) if isinstance(funding_diag, Mapping) else None,
        "cointegration_diagnostics": dict(coint_diag) if isinstance(coint_diag, Mapping) else None,
        "data_hygiene": dict(hygiene_diag) if isinstance(hygiene_diag, Mapping) else None,
    }
    quality_report_hash = (
        hashlib.sha256(canonical_json(quality_payload).encode("utf-8")).hexdigest()
        if any(v is not None for v in quality_payload.values())
        else None
    )
    pair_label = "/".join(
        p for p in (str(spec.get("symbol_y") or "").strip(), str(spec.get("symbol_x") or "").strip()) if p
    ) or None
    is_portfolio = str(raw.get("kind") or "") == "stat_arb_portfolio" or engine_id == "stat_arb_portfolio/1"
    selected_pairs = raw.get("selected_pairs") if isinstance(raw.get("selected_pairs"), Sequence) else []
    uni_snap: dict[str, Any] | None
    if is_portfolio:
        uni_snap = {
            "mode": str(raw.get("mode") or spec.get("mode") or "static_warmup"),
            "selected_pairs": list(selected_pairs),
            "symbols_universe": list(raw.get("symbols_universe") or []),
        }
        universe_label = f"stat_arb_portfolio:{len(selected_pairs)}_pairs"
    else:
        uni_snap = {"pair": pair_label} if pair_label else None
        universe_label = pair_label
    lineage = RunLineage(
        source_identity="stat_arb_portfolio_series" if is_portfolio else "stat_arb_pair_series",
        store_file_hashes=store_hashes,
        query_spec_hash=raw.get("spec_sha256"),
        schema_version=engine_id,
        universe_snapshot=uni_snap,
        quality_report_hash=quality_report_hash,
        semantic_output_hash=_semantic_output_hash(engine_id, summary, raw),
        artifact_byte_hashes=art_hashes,
    )

    dsr_ok, pbo_ok = _extract_validation_flags(raw)
    if not pbo_ok and isinstance(raw.get("pbo_diagnostics"), Mapping):
        pbo_ok = raw["pbo_diagnostics"].get("status") == "EVALUATED"
    boot_ok = summary.get("p_positive") is not None or summary.get("p_positive_2x_cost") is not None
    proto_name = (
        "causal_rolling_walk_forward_stat_arb/1"
        if (is_portfolio and str(raw.get("mode") or spec.get("mode") or "") == "rolling_walk_forward")
        else ("causal_multi_pair_stat_arb/1" if is_portfolio else "causal_rolling_pair_spread/1")
    )
    val_proto = ValidationProtocolSummary(
        protocol=proto_name,
        purge_gap=None,
        post_test_embargo="NOT_APPLICABLE",
        bootstrap_used=boot_ok,
        dsr_evaluated=dsr_ok,
        pbo_evaluated=pbo_ok,
        notes=(
            "causal walk-forward stat-arb simulation with moving-block bootstrap and DSR diagnostic"
            if dsr_ok
            else "causal walk-forward stat-arb simulation"
        ),
    )
    if isinstance(funding_diag, Mapping):
        di_note = (
            f"pair cointegration diagnostics attached; funding={funding_diag.get('status')} "
            f"(coverage_ratio={funding_diag.get('coverage_ratio')}, "
            f"silent_zero_fallback={funding_diag.get('has_silent_zero_fallback')})"
        )
    else:
        di_note = "pair cointegration diagnostics attached; funding_diagnostics absent"
    stat_note = (
        "moving-block bootstrap and DSR evaluated; multi-config PBO evaluated via multi-run helper"
        if dsr_ok
        else "moving-block bootstrap evaluated; DSR not evaluated"
    )
    credibility = ResearchCredibility(
        data_integrity="PARTIAL",
        statistical_validity="PARTIAL",
        economic_validity="PARTIAL",
        reproducibility="VERIFIED" if (raw.get("spec_sha256") and store_hashes) else "PARTIAL",
        notes={
            "data_integrity": di_note,
            "statistical_validity": stat_note,
            "economic_validity": f"assumed per-side fee + optional funding; unmodeled={list(cost_binding.unmodeled_components())}",
            "reproducibility": (
                "spec_sha256 + store hashes present"
                if (raw.get("spec_sha256") and store_hashes)
                else "spec_sha256 + quality_report_hash present; store_file_hashes absent"
            ),
        },
    )
    start_ts = str(raw["start_ts_ms"]) if raw.get("start_ts_ms") is not None else None
    end_ts = str(raw["end_ts_ms"]) if raw.get("end_ts_ms") is not None else None
    return ExploratoryResultEnvelope(
        engine_id=engine_id,
        record_id=raw.get("record_id"),
        time_window={"start": start_ts, "end": end_ts},
        universe=universe_label,
        metrics_semantics=metrics_sem,
        standardized_metrics=standardized,
        cost_binding=cost_binding,
        lineage=lineage,
        validation_protocol=val_proto,
        credibility=credibility,
        raw_result=raw,
    )


def adapt_gianluca_wave_expectancy_result(
    result: Mapping[str, Any],
    *,
    artifact_paths: Mapping[str, Path] | None = None,
    store_paths: Mapping[str, Path] | None = None,
) -> ExploratoryResultEnvelope:
    raw = dict(result)
    spec = dict(raw.get("spec") or {})
    summary = dict(raw.get("summary") or {})
    engine_id = str(spec.get("engine") or raw.get("engine") or "gianluca_wave_expectancy/1")

    raw_sem = summary.get("metrics_semantics")
    if isinstance(raw_sem, Mapping):
        metrics_sem = _semantics_from_dict(raw_sem)
    else:
        metrics_sem = MetricsSemantics(
            return_compounding="compounded",
            annualization_basis="crypto_daily_365",
            periods_per_year=365.0,
            ddof=1,
            risk_free_rate=0.0,
            mdd_basis="equity_curve",
            notes="UTC daily mark-to-market compounded portfolio returns (24x7 crypto 365d)",
        )

    standardized = {
        "sharpe_annualized": _safe_float(summary.get("sharpe_annualized")),
        "sortino_annualized": _safe_float(summary.get("sortino_annualized")),
        "cagr": _safe_float(summary.get("cagr")),
        "calmar": _safe_float(summary.get("calmar")),
        "total_return": _safe_float(summary.get("total_return")),
        "max_drawdown": _safe_float(summary.get("max_drawdown")),
        "win_rate": _safe_float(summary.get("win_rate")),
        "expectancy_r": _safe_float(summary.get("expectancy_r")),
        "trades": summary.get("trades"),
        "periods": summary.get("periods"),
        "liquidation_count": summary.get("liquidation_count"),
    }

    cost_binding = build_research_cost_binding(engine_id, spec)
    store_hashes = _file_hashes(store_paths) or (
        dict(raw["store_file_hashes"]) if isinstance(raw.get("store_file_hashes"), Mapping) else None
    )
    art_hashes = _file_hashes(artifact_paths)
    funding_diag = raw.get("funding_diagnostics")
    hygiene_diag = raw.get("data_hygiene")
    quality_payload = {
        "funding_diagnostics": dict(funding_diag) if isinstance(funding_diag, Mapping) else None,
        "data_hygiene": dict(hygiene_diag) if isinstance(hygiene_diag, Mapping) else None,
    }
    quality_report_hash = (
        hashlib.sha256(canonical_json(quality_payload).encode("utf-8")).hexdigest()
        if any(v is not None for v in quality_payload.values())
        else None
    )
    syms = list(raw.get("symbols_active") or spec.get("symbols") or [])
    uni_snap = {
        "symbols": syms,
        "timeframe_minutes": spec.get("timeframe_minutes"),
    }
    lineage = RunLineage(
        source_identity="minute_klines_resampled_with_derivatives_funding",
        store_file_hashes=store_hashes,
        query_spec_hash=raw.get("spec_sha256"),
        schema_version=engine_id,
        universe_snapshot=uni_snap,
        quality_report_hash=quality_report_hash,
        semantic_output_hash=_semantic_output_hash(engine_id, summary, raw),
        artifact_byte_hashes=art_hashes,
    )

    dsr_ok, pbo_ok = _extract_validation_flags(raw)
    boot_ok = summary.get("p_positive") is not None
    val_proto = ValidationProtocolSummary(
        protocol="causal_event_driven_expectancy_ablation/1",
        purge_gap=24,
        post_test_embargo="NOT_APPLICABLE",
        bootstrap_used=boot_ok,
        dsr_evaluated=dsr_ok,
        pbo_evaluated=pbo_ok,
        notes="strictly causal event-driven simulation with moving-block bootstrap and DSR/PBO diagnostics",
    )
    if isinstance(funding_diag, Mapping):
        di_note = (
            f"data_hygiene applied; funding={funding_diag.get('status')} "
            f"(coverage_ratio={funding_diag.get('coverage_ratio')}, "
            f"intervals_hours={funding_diag.get('observed_intervals_hours')})"
        )
    else:
        di_note = "data_hygiene applied; funding_diagnostics absent"
    credibility = ResearchCredibility(
        data_integrity="PARTIAL",
        statistical_validity="PARTIAL",
        economic_validity="PARTIAL",
        reproducibility="VERIFIED" if (raw.get("spec_sha256") and store_hashes) else "PARTIAL",
        notes={
            "data_integrity": di_note,
            "statistical_validity": (
                "moving-block bootstrap and DSR evaluated; multi-config CSCV PBO evaluated in ablation suite"
                if dsr_ok
                else "moving-block bootstrap evaluated; DSR not evaluated"
            ),
            "economic_validity": (
                f"assumed maker/taker fees + directional slippage + timestamp-exact funding; "
                f"unmodeled={list(cost_binding.unmodeled_components())}"
            ),
            "reproducibility": (
                "spec_sha256 + store_file_hashes + quality_report_hash present"
                if (raw.get("spec_sha256") and store_hashes)
                else "spec_sha256 + quality_report_hash present; store_file_hashes absent"
            ),
        },
    )
    start_ts = str(raw["start_ts_ms"]) if raw.get("start_ts_ms") is not None else None
    end_ts = str(raw["end_ts_ms"]) if raw.get("end_ts_ms") is not None else None
    return ExploratoryResultEnvelope(
        engine_id=engine_id,
        record_id=raw.get("record_id"),
        time_window={"start": start_ts, "end": end_ts},
        universe=f"gianluca_wave_expectancy:{len(syms)}_perps",
        metrics_semantics=metrics_sem,
        standardized_metrics=standardized,
        cost_binding=cost_binding,
        lineage=lineage,
        validation_protocol=val_proto,
        credibility=credibility,
        raw_result=raw,
    )


def adapt_swing_trend_breakout_result(
    result: Mapping[str, Any],
    *,
    artifact_paths: Mapping[str, Path] | None = None,
    store_paths: Mapping[str, Path] | None = None,
) -> ExploratoryResultEnvelope:
    raw = dict(result)
    spec = dict(raw.get("spec") or {})
    summary = dict(raw.get("summary") or {})
    engine_id = str(spec.get("engine") or raw.get("engine") or "swing_trend_breakout/1")

    raw_sem = summary.get("metrics_semantics")
    if isinstance(raw_sem, Mapping):
        metrics_sem = _semantics_from_dict(raw_sem)
    else:
        metrics_sem = MetricsSemantics(
            return_compounding="compounded",
            annualization_basis="crypto_daily_365",
            periods_per_year=365.0,
            ddof=1,
            risk_free_rate=0.0,
            mdd_basis="equity_curve",
            notes="UTC daily mark-to-market compounded portfolio returns (24x7 crypto 365d, dual 4H/1H clock)",
        )

    standardized = {
        "sharpe_annualized": _safe_float(summary.get("sharpe_annualized")),
        "sortino_annualized": _safe_float(summary.get("sortino_annualized")),
        "cagr": _safe_float(summary.get("cagr")),
        "calmar": _safe_float(summary.get("calmar")),
        "total_return": _safe_float(summary.get("total_return")),
        "max_drawdown": _safe_float(summary.get("max_drawdown")),
        "win_rate": _safe_float(summary.get("win_rate")),
        "expectancy_r": _safe_float(summary.get("expectancy_r")),
        "trades": summary.get("trades"),
        "periods": summary.get("periods"),
        "liquidation_count": summary.get("liquidation_count"),
    }

    cost_binding = build_research_cost_binding(engine_id, spec)
    store_hashes = _file_hashes(store_paths) or (
        dict(raw["store_file_hashes"]) if isinstance(raw.get("store_file_hashes"), Mapping) else None
    )
    art_hashes = _file_hashes(artifact_paths)
    funding_diag = raw.get("funding_diagnostics")
    hygiene_diag = raw.get("data_hygiene")
    quality_payload = {
        "funding_diagnostics": dict(funding_diag) if isinstance(funding_diag, Mapping) else None,
        "data_hygiene": dict(hygiene_diag) if isinstance(hygiene_diag, Mapping) else None,
    }
    quality_report_hash = (
        hashlib.sha256(canonical_json(quality_payload).encode("utf-8")).hexdigest()
        if any(v is not None for v in quality_payload.values())
        else None
    )
    syms = list(raw.get("symbols_active") or spec.get("symbols") or [])
    uni_snap = {
        "symbols": syms,
        "signal_timeframe_minutes": spec.get("signal_timeframe_minutes"),
        "execution_timeframe_minutes": spec.get("execution_timeframe_minutes"),
        "exit_mode": spec.get("exit_mode"),
    }
    lineage = RunLineage(
        source_identity="minute_klines_dual_clock_4h_1h_with_derivatives_funding",
        store_file_hashes=store_hashes,
        query_spec_hash=raw.get("spec_sha256"),
        schema_version=engine_id,
        universe_snapshot=uni_snap,
        quality_report_hash=quality_report_hash,
        semantic_output_hash=_semantic_output_hash(engine_id, summary, raw),
        artifact_byte_hashes=art_hashes,
    )

    dsr_ok, pbo_ok = _extract_validation_flags(raw)
    boot_ok = summary.get("p_positive") is not None
    val_proto = ValidationProtocolSummary(
        protocol="causal_dual_clock_swing_breakout_study/1",
        purge_gap=24,
        post_test_embargo="NOT_APPLICABLE",
        bootstrap_used=boot_ok,
        dsr_evaluated=dsr_ok,
        pbo_evaluated=pbo_ok,
        notes="strictly causal 4H-signal/1H-execution simulation with moving-block bootstrap and DSR/PBO diagnostics",
    )
    if isinstance(funding_diag, Mapping):
        di_note = (
            f"data_hygiene applied; funding={funding_diag.get('status')} "
            f"(coverage_ratio={funding_diag.get('coverage_ratio')}, "
            f"intervals_hours={funding_diag.get('observed_intervals_hours')})"
        )
    else:
        di_note = "data_hygiene applied; funding_diagnostics absent"
    credibility = ResearchCredibility(
        data_integrity="PARTIAL",
        statistical_validity="PARTIAL",
        economic_validity="PARTIAL",
        reproducibility="VERIFIED" if (raw.get("spec_sha256") and store_hashes) else "PARTIAL",
        notes={
            "data_integrity": di_note,
            "statistical_validity": (
                "moving-block bootstrap and DSR evaluated; 7-preset CSCV PBO evaluated in controlled study"
                if dsr_ok
                else "moving-block bootstrap evaluated; DSR not evaluated"
            ),
            "economic_validity": (
                f"assumed maker/taker fees + directional slippage + timestamp-exact funding; "
                f"unmodeled={list(cost_binding.unmodeled_components())}"
            ),
            "reproducibility": (
                "spec_sha256 + store_file_hashes + quality_report_hash present"
                if (raw.get("spec_sha256") and store_hashes)
                else "spec_sha256 + quality_report_hash present; store_file_hashes absent"
            ),
        },
    )
    start_ts = str(raw["start_ts_ms"]) if raw.get("start_ts_ms") is not None else None
    end_ts = str(raw["end_ts_ms"]) if raw.get("end_ts_ms") is not None else None
    return ExploratoryResultEnvelope(
        engine_id=engine_id,
        record_id=raw.get("record_id"),
        time_window={"start": start_ts, "end": end_ts},
        universe=f"swing_trend_breakout:{len(syms)}_perps",
        metrics_semantics=metrics_sem,
        standardized_metrics=standardized,
        cost_binding=cost_binding,
        lineage=lineage,
        validation_protocol=val_proto,
        credibility=credibility,
        raw_result=raw,
    )


def adapt_exploratory_result(result: Any, **kwargs: Any) -> ExploratoryResultEnvelope:
    """Dispatch an exploratory engine result into its outer read-only envelope."""
    raw = _to_plain_dict(result)
    kind = str(raw.get("kind") or "")
    engine = str((raw.get("spec") or {}).get("engine") or raw.get("engine") or "")
    if kind in ("strategy_spec", "model_experiment") or engine in ("weekly_backtest/1", "model_experiment/1"):
        return adapt_weekly_result(raw, **kwargs)
    if kind == "intraday_spec" or engine == "intraday_backtest/1":
        return adapt_intraday_result(raw, **kwargs)
    if kind == "deep_sequence" or engine == "deep_sequence_torch/1":
        return adapt_deep_sequence_result(raw, **kwargs)
    if kind in ("stat_arb_pair", "stat_arb_portfolio") or engine in ("stat_arb_pairs/1", "stat_arb_portfolio/1"):
        return adapt_stat_arb_result(raw, **kwargs)
    if kind == "gianluca_wave_expectancy" or engine == "gianluca_wave_expectancy/1":
        return adapt_gianluca_wave_expectancy_result(raw, **kwargs)
    if kind == "swing_trend_breakout" or engine == "swing_trend_breakout/1":
        return adapt_swing_trend_breakout_result(raw, **kwargs)
    if "turnover_cost_bps" in raw and "period_details" in raw:
        return adapt_factor_portfolio_result(raw, **kwargs)
    raise ValueError("UNSUPPORTED_EXPLORATORY_RESULT")


def build_exploratory_closure_report(
    envelope: ExploratoryResultEnvelope,
    *,
    replay_envelope: ExploratoryResultEnvelope | None = None,
) -> dict[str, Any]:
    """Build a read-only offline closure & reproducibility report for an exploratory envelope."""
    required_metrics = ("sharpe_annualized", "sortino_annualized", "cagr", "max_drawdown")
    metrics_complete = bool(envelope.metrics_semantics) and all(
        envelope.standardized_metrics.get(name) is not None for name in required_metrics
    )
    funding_diag = envelope.raw_result.get("funding_diagnostics")
    replay_match: bool | None = None
    if replay_envelope is not None:
        replay_match = (
            envelope.lineage.semantic_output_hash == replay_envelope.lineage.semantic_output_hash
            and envelope.lineage.quality_report_hash == replay_envelope.lineage.quality_report_hash
            and envelope.standardized_metrics == replay_envelope.standardized_metrics
        )
    return {
        "engine_id": envelope.engine_id,
        "record_id": envelope.record_id,
        "stat_kind": envelope.stat_kind,
        "authorizes_orders": envelope.authorizes_orders,
        "metrics_complete": metrics_complete,
        "cost_binding_summary": {
            "engine_id": envelope.cost_binding.engine_id,
            "unmodeled_components": list(envelope.cost_binding.unmodeled_components()),
        },
        "funding_diagnostics": dict(funding_diag) if isinstance(funding_diag, Mapping) else None,
        "validation_protocol": envelope.validation_protocol.to_dict(),
        "lineage_completeness": {
            "slots": envelope.lineage.completeness(),
            "semantic_output_hash": envelope.lineage.semantic_output_hash,
            "quality_report_hash": envelope.lineage.quality_report_hash,
        },
        "credibility": envelope.credibility.to_dict(),
        "deterministic_replay_match": replay_match,
    }


__all__ = [
    "CREDIBILITY_STATES",
    "ENVELOPE_VERSION",
    "LINEAGE_SLOTS",
    "ExploratoryResultEnvelope",
    "ResearchCredibility",
    "RunLineage",
    "ValidationProtocolSummary",
    "adapt_deep_sequence_result",
    "adapt_exploratory_result",
    "adapt_factor_portfolio_result",
    "adapt_gianluca_wave_expectancy_result",
    "adapt_intraday_result",
    "adapt_stat_arb_result",
    "adapt_swing_trend_breakout_result",
    "adapt_weekly_result",
    "build_exploratory_closure_report",
]
