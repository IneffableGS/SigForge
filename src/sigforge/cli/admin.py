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

def register_admin_parsers(parent, *, legacy: bool = False) -> None:
    prefix = "(legacy) use `sig-forge admin ...` — " if legacy else ""
    existing = set(parent.choices or ()) if legacy else set()

    def _add(name: str, **kwargs):
        if name in existing:
            return None
        return parent.add_parser(name, **kwargs)

    backtest = _add("backtest", help=f"{prefix}Trend-rule backtest on OHLCV")
    backtest.add_argument("symbol", default="BTC/USDT", nargs="?")
    backtest.add_argument("--json", action="store_true")

    outcomes = _add("outcomes", help=f"{prefix}Evaluate pending signal outcomes")
    outcomes.add_argument("--paper", action="store_true")
    outcomes.add_argument("--json", action="store_true")

    forecast_eval = _add("forecast-eval", help=f"{prefix}Evaluate pending L2 forecasts")
    forecast_eval.add_argument("--paper", action="store_true")
    forecast_eval.add_argument("--auto-retrain", action="store_true", help="Retrain ml-direction if quality is low")
    forecast_eval.add_argument("--json", action="store_true")

    retrain_check = _add(
        "forecast-retrain-check",
        help=f"{prefix}Check if ml-direction model should be retrained",
    )
    retrain_check.add_argument("--paper", action="store_true")
    retrain_check.add_argument("--min-evaluated", type=int, default=50)
    retrain_check.add_argument("--accuracy-threshold", type=float, default=0.52)
    retrain_check.add_argument("--json", action="store_true")

    forecast_retrain_admin = _add(
        "forecast-retrain",
        help=f"{prefix}Check quality and auto-retrain ml-direction if needed",
    )
    if forecast_retrain_admin is not None:
        forecast_retrain_admin.add_argument("symbol", default="BTC/USDT", nargs="?")
        forecast_retrain_admin.add_argument("--bars", type=int, default=300)
        forecast_retrain_admin.add_argument("--min-evaluated", type=int, default=50)
        forecast_retrain_admin.add_argument("--accuracy-threshold", type=float, default=0.52)
        forecast_retrain_admin.add_argument("--artifact-dir", default=None)
        forecast_retrain_admin.add_argument("--paper", action="store_true")
        forecast_retrain_admin.add_argument("--json", action="store_true")

    leaderboard = _add("leaderboard", help=f"{prefix}Agent win-rate leaderboard")
    leaderboard.add_argument("--regime", default=None)
    leaderboard.add_argument("--paper", action="store_true")

    alpha_report = _add("alpha-report", help=f"{prefix}Alpha OS metrics report")
    alpha_report.add_argument("--json", action="store_true")
    alpha_report.add_argument("--push-feishu", action="store_true", help="推送样本进度到飞书")

    ops_gate = _add("ops-gate", help=f"{prefix}Live Alpha Ops Gate Go/No-Go")
    if ops_gate is not None:
        ops_gate.add_argument("--json", action="store_true")
        ops_gate.add_argument("--push", action="store_true", help="Push ops gate summary to Feishu")
        ops_gate.add_argument("--phase", choices=["1", "2", "all"], default="all",
                              help="Ops gate phase (1=operational, 2=sample+capital, all=both)")

    daily_alpha = _add(
        "daily-alpha",
        help=f"{prefix}Daily alpha-report + JSON snapshot + Feishu (cron entrypoint)",
    )
    if daily_alpha is not None:
        daily_alpha.add_argument("--no-push-feishu", action="store_true")
        daily_alpha.add_argument("--quiet", action="store_true", help="Skip text report to stdout")

    execution_gap = _add("execution-gap", help=f"{prefix}Execution gap detail (FT vs expected fill)")
    if execution_gap is not None:
        execution_gap.add_argument("--json", action="store_true")
        execution_gap.add_argument("--limit", type=int, default=50)

    alpha_optimize = _add("alpha-optimize", help=f"{prefix}Propose/apply regime weights from live_alpha")
    if alpha_optimize is not None:
        alpha_optimize.add_argument("--apply", action="store_true", help="Write weights (requires optimizer_dry_run=false)")
        alpha_optimize.add_argument("--json", action="store_true")

    weights_status = _add("weights-status", help=f"{prefix}Show council regime weights and last patch")
    if weights_status is not None:
        weights_status.add_argument("--regime", default=None)
        weights_status.add_argument("--json", action="store_true")

    fill_ingest = _add("fill-ingest", help=f"{prefix}Ingest SignalBridge fills into ledger")
    if fill_ingest is not None:
        fill_ingest.add_argument(
            "--config-dir",
            default="config/soak_demo",
            help="配置目录（默认 config/soak_demo；ops/soak profile）",
        )
        fill_ingest.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="数据目录（默认 data/soak_testnet_v2；soak ops data）",
        )
        fill_ingest.add_argument("--json", action="store_true")

    first_order_evidence = _add(
        "first-order-evidence",
        help=f"{prefix}Read-only first-order live evidence aggregation (Sprint 3B)",
    )
    if first_order_evidence is not None:
        first_order_evidence.add_argument(
            "--config-dir",
            default="config/soak_demo",
            help="配置目录（默认 config/soak_demo；ops/soak profile）",
        )
        first_order_evidence.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="数据目录（默认 data/soak_testnet_v2；soak ops data）",
        )
        first_order_evidence.add_argument("--json", action="store_true")

    hitl_gate = _add(
        "hitl-gate",
        help=f"{prefix}Small-Live HITL readiness gate (read-only, fail-closed; Sprint 4)",
    )
    if hitl_gate is not None:
        hitl_gate.add_argument(
            "--config-dir",
            default="config/small_live",
            help="配置目录（默认 config/small_live）",
        )
        hitl_gate.add_argument(
            "--data-dir",
            default="data/small_live",
            help="数据目录（默认 data/small_live）",
        )
        hitl_gate.add_argument("--symbol", default="BTC/USDT")
        hitl_gate.add_argument(
            "--check-fills",
            action="store_true",
            help="附注首单后 evidence（不改变 gate verdict）",
        )
        hitl_gate.add_argument("--json", action="store_true")

    observability_status = _add(
        "observability-status",
        help=f"{prefix}Unified read-only observability status (Sprint 5)",
    )
    if observability_status is not None:
        observability_status.add_argument(
            "--config-dir",
            default="config/small_live",
            help="配置目录（默认 config/small_live）",
        )
        observability_status.add_argument(
            "--data-dir",
            default="data/small_live",
            help="数据目录（默认 data/small_live）",
        )
        observability_status.add_argument("--json", action="store_true")

    model_manifest = _add(
        "model-manifest",
        help=f"{prefix}Inspect model run manifests (read-only; Sprint 6)",
    )
    if model_manifest is not None:
        model_manifest.add_argument(
            "--config-dir",
            default="config",
            help="配置目录（默认 config）",
        )
        model_manifest.add_argument(
            "--data-dir",
            default="data",
            help="数据目录（默认 data）",
        )
        model_manifest.add_argument("--artifact-dir", default=None)
        model_manifest.add_argument("--json", action="store_true")

    model_promote = _add(
        "model-promote",
        help=f"{prefix}Promotion control plane: fail-closed promote + append-only receipt (Sprint 7)",
    )
    if model_promote is not None:
        model_promote.add_argument("--model-id", required=True)
        model_promote.add_argument("--to-stage", required=True)
        model_promote.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        model_promote.add_argument("--evidence-dir", default=None)
        model_promote.add_argument(
            "--human-approve",
            action="store_true",
            help="explicit human approval for small_live (never automatic)",
        )
        model_promote.add_argument("--promoted-by", default="ops")
        model_promote.add_argument("--json", action="store_true")

    promotion_history = _add(
        "promotion-history",
        help=f"{prefix}Read-only promotion history (Sprint 7)",
    )
    if promotion_history is not None:
        promotion_history.add_argument("--model-id", required=True)
        promotion_history.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        promotion_history.add_argument("--json", action="store_true")

    model_validation = _add(
        "model-validation",
        help=f"{prefix}Emit model-bound validation evidence envelopes (Sprint 11)",
    )
    if model_validation is not None:
        model_validation.add_argument("--model-id", required=True)
        model_validation.add_argument("--manifest-fingerprint", required=True)
        model_validation.add_argument("--symbol", default="BTC/USDT")
        model_validation.add_argument("--horizon", type=int, required=True)
        model_validation.add_argument("--stage", required=True)
        model_validation.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        model_validation.add_argument("--evidence-dir", default=None)
        model_validation.add_argument("--oos-ic-mean", type=float, default=None)
        model_validation.add_argument("--oos-ic-ir", type=float, default=None)
        model_validation.add_argument("--walk-forward-passed", action="store_true")
        model_validation.add_argument("--stability", type=float, default=None)
        model_validation.add_argument("--decay", type=float, default=None)
        model_validation.add_argument("--governance-verdict", default="backlog")
        model_validation.add_argument("--risk-json", default=None)
        model_validation.add_argument("--simulated", action="store_true")
        model_validation.add_argument(
            "--joint", action="store_true", help="emit joint multi-horizon validation"
        )
        model_validation.add_argument("--per-horizon-metrics", default=None)
        model_validation.add_argument("--json", action="store_true")

    ensemble_snapshot = _add(
        "ensemble-snapshot",
        help=f"{prefix}Record append-only ensemble governance snapshot (Sprint 12)",
    )
    if ensemble_snapshot is not None:
        ensemble_snapshot.add_argument("--model-weights", required=True)
        ensemble_snapshot.add_argument("--weights-source", default="manual")
        ensemble_snapshot.add_argument("--config-fingerprint", default="")
        ensemble_snapshot.add_argument("--manifests", default=None)
        ensemble_snapshot.add_argument(
            "--target-stage",
            default="",
            help="when set, members are validated against promotion+lifecycle "
            "and champion must be admitted (fail-closed)",
        )
        ensemble_snapshot.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        ensemble_snapshot.add_argument("--json", action="store_true")

    ensemble_status = _add(
        "ensemble-status",
        help=f"{prefix}Read-only ensemble governance status (Sprint 12)",
    )
    if ensemble_status is not None:
        ensemble_status.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        ensemble_status.add_argument("--json", action="store_true")

    mh_link = _add(
        "model-hypothesis-link",
        help=f"{prefix}Record model_id <-> hypothesis linkage (Sprint 13)",
    )
    if mh_link is not None:
        mh_link.add_argument("--model-id", required=True)
        mh_link.add_argument("--hypothesis-id", required=True)
        mh_link.add_argument("--source", default="")
        mh_link.add_argument("--expected-direction", default="")
        mh_link.add_argument("--effective-regime", default="")
        mh_link.add_argument("--symbol", default="BTC/USDT")
        mh_link.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        mh_link.add_argument("--json", action="store_true")

    mh_links = _add(
        "model-hypothesis-links",
        help=f"{prefix}Read-only hypothesis linkage history (Sprint 13)",
    )
    if mh_links is not None:
        mh_links.add_argument("--model-id", required=True)
        mh_links.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        mh_links.add_argument("--json", action="store_true")

    model_lifecycle = _add(
        "model-lifecycle",
        help=f"{prefix}Model lifecycle (init/suspend/status) - human-driven (Sprint 15)",
    )
    if model_lifecycle is not None:
        model_lifecycle.add_argument(
            "action",
            choices=[
                "init",
                "suspend",
                "revalidate",
                "demote",
                "kill",
                "status",
                "check",
            ],
        )
        model_lifecycle.add_argument("--model-id", default="")
        model_lifecycle.add_argument("--to-stage", default="")
        model_lifecycle.add_argument("--reason", default="")
        model_lifecycle.add_argument("--operator", default="ops")
        model_lifecycle.add_argument("--confirm", default="")
        model_lifecycle.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        model_lifecycle.add_argument("--json", action="store_true")

    model_health = _add(
        "model-health-check",
        help=f"{prefix}Read-only model health recommendation (Sprint 15)",
    )
    if model_health is not None:
        model_health.add_argument("--decay", type=float, default=None)
        model_health.add_argument("--oos-ic-mean", type=float, default=None)
        model_health.add_argument("--walk-forward-passed", action="store_true")
        model_health.add_argument("--risk-breach", action="store_true")
        model_health.add_argument("--json", action="store_true")

    audit_reconcile = _add(
        "audit-reconcile",
        help=f"{prefix}Read-only runtime audit reconciliation (Sprint 19)",
    )
    if audit_reconcile is not None:
        audit_reconcile.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        audit_reconcile.add_argument("--json", action="store_true")

    ensemble_trace = _add(
        "ensemble-trace",
        help=f"{prefix}Forecast <-> ensemble snapshot <-> receipt trace (Sprint 20)",
    )
    if ensemble_trace is not None:
        ensemble_trace.add_argument(
            "action", choices=["record", "status"]
        )
        ensemble_trace.add_argument("--trace-id", required=True)
        ensemble_trace.add_argument("--symbol", default="BTC/USDT")
        ensemble_trace.add_argument("--horizon", type=int, default=6)
        ensemble_trace.add_argument("--model-ensemble", default=None)
        ensemble_trace.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        ensemble_trace.add_argument("--json", action="store_true")

    revalidation_status = _add(
        "model-revalidation-status",
        help=f"{prefix}Read-only model revalidation status (Sprint 21)",
    )
    if revalidation_status is not None:
        revalidation_status.add_argument("--model-id", required=True)
        revalidation_status.add_argument("--max-interval-days", type=int, default=30)
        revalidation_status.add_argument("--decay", type=float, default=None)
        revalidation_status.add_argument("--oos-ic-mean", type=float, default=None)
        revalidation_status.add_argument("--walk-forward-passed", action="store_true")
        revalidation_status.add_argument("--risk-breach", action="store_true")
        revalidation_status.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        revalidation_status.add_argument("--json", action="store_true")

    online_learning = _add(
        "online-learning",
        help=f"{prefix}Online learning governance - policy/tick/proposal (Sprint 22)",
    )
    if online_learning is not None:
        online_learning.add_argument(
            "action", choices=["policy", "tick", "proposal", "status"]
        )
        online_learning.add_argument("--enabled", default="false")
        online_learning.add_argument("--mode", default="dry_run")
        online_learning.add_argument("--scope", default="")
        online_learning.add_argument("--config-fingerprint", default="")
        online_learning.add_argument("--model-ids", default="")
        online_learning.add_argument("--decay-json", default=None)
        online_learning.add_argument("--model-id", default="")
        online_learning.add_argument("--patch-fingerprint", default="")
        online_learning.add_argument("--proposal-id", default="")
        online_learning.add_argument("--status", default="")
        online_learning.add_argument("--operator", default="ops")
        online_learning.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        online_learning.add_argument("--json", action="store_true")

    portfolio_snapshot = _add(
        "portfolio-snapshot",
        help=f"{prefix}Record append-only portfolio governance snapshot (Sprint 23)",
    )
    if portfolio_snapshot is not None:
        portfolio_snapshot.add_argument("--universe", required=True)
        portfolio_snapshot.add_argument("--membership", required=True)
        portfolio_snapshot.add_argument("--allocation", required=True)
        portfolio_snapshot.add_argument("--correlation-json", default=None)
        portfolio_snapshot.add_argument("--target-stage", required=True)
        portfolio_snapshot.add_argument("--config-fingerprint", default="")
        portfolio_snapshot.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        portfolio_snapshot.add_argument("--json", action="store_true")

    portfolio_status = _add(
        "portfolio-status",
        help=f"{prefix}Read-only portfolio governance status (Sprint 23)",
    )
    if portfolio_status is not None:
        portfolio_status.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        portfolio_status.add_argument("--json", action="store_true")

    regime_model = _add(
        "regime-model",
        help=f"{prefix}Register regime/HMM detector (Sprint 24)",
    )
    if regime_model is not None:
        regime_model.add_argument(
            "action", choices=["register", "status"]
        )
        regime_model.add_argument(
            "--engine-type", choices=["regime_engine_v2", "hmm"], default="regime_engine_v2"
        )
        regime_model.add_argument("--params-fingerprint", default="")
        regime_model.add_argument("--trained-on", default="")
        regime_model.add_argument("--operator", default="ops")
        regime_model.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        regime_model.add_argument("--json", action="store_true")

    regime_evidence = _add(
        "regime-evidence",
        help=f"{prefix}Emit regime evidence envelope (Sprint 24)",
    )
    if regime_evidence is not None:
        regime_evidence.add_argument(
            "action", choices=["emit"]
        )
        regime_evidence.add_argument("--detector-version", type=int, required=True)
        regime_evidence.add_argument("--dominant", required=True)
        regime_evidence.add_argument("--confidence", type=float, required=True)
        regime_evidence.add_argument("--probabilities-json", required=True)
        regime_evidence.add_argument("--transition-matrix-fingerprint", default=None)
        regime_evidence.add_argument("--simulated", action="store_true")
        regime_evidence.add_argument("--evidence-dir", default=None)
        regime_evidence.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        regime_evidence.add_argument("--json", action="store_true")

    regime_status = _add(
        "regime-status",
        help=f"{prefix}Read-only regime governance status (Sprint 24)",
    )
    if regime_status is not None:
        regime_status.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        regime_status.add_argument("--json", action="store_true")

    alpha_closure = _add(
        "alpha-closure",
        help=f"{prefix}Alpha research lifecycle closure (Sprint 25)",
    )
    if alpha_closure is not None:
        alpha_closure.add_argument(
            "action", choices=["register", "status"]
        )
        alpha_closure.add_argument("--hypothesis-id", required=True)
        alpha_closure.add_argument("--model-id", default="")
        alpha_closure.add_argument("--validation-envelopes", default=None)
        alpha_closure.add_argument("--promotion-stage", default="")
        alpha_closure.add_argument("--promotion-receipt", default="")
        alpha_closure.add_argument("--research-evidence-fp", default="")
        alpha_closure.add_argument("--operator", default="ops")
        alpha_closure.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_closure.add_argument("--json", action="store_true")

    alpha_generation = _add(
        "alpha-generation",
        help=f"{prefix}Alpha signal generation governance ledger (Sprint 26)",
    )
    if alpha_generation is not None:
        alpha_generation.add_argument(
            "action", choices=["run", "status"]
        )
        alpha_generation.add_argument("--generator", default="")
        alpha_generation.add_argument("--config-fingerprint", default="")
        alpha_generation.add_argument("--symbol", default="")
        alpha_generation.add_argument("--horizon", type=int, default=0)
        alpha_generation.add_argument("--factor-ids", default="")
        alpha_generation.add_argument("--signal-count", type=int, default=0)
        alpha_generation.add_argument("--drafts-json", default=None)
        alpha_generation.add_argument("--bars", type=int, default=0)
        alpha_generation.add_argument("--first-ts", default="")
        alpha_generation.add_argument("--last-ts", default="")
        alpha_generation.add_argument("--operator", default="ops")
        alpha_generation.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_generation.add_argument("--json", action="store_true")

    factor_closure = _add(
        "factor-closure",
        help=f"{prefix}Factor -> hypothesis -> signal closure (Sprint 27)",
    )
    if factor_closure is not None:
        factor_closure.add_argument(
            "action", choices=["register", "status"]
        )
        factor_closure.add_argument("--factor-id", default="")
        factor_closure.add_argument("--ic-envelope-fp", default="")
        factor_closure.add_argument("--hypothesis-id", required=True)
        factor_closure.add_argument("--signal-spec", default="")
        factor_closure.add_argument("--model-id", default="")
        factor_closure.add_argument("--operator", default="ops")
        factor_closure.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        factor_closure.add_argument("--json", action="store_true")

    orderbook_evidence = _add(
        "orderbook-evidence",
        help=f"{prefix}Realtime orderbook alpha evidence (Sprint 28)",
    )
    if orderbook_evidence is not None:
        orderbook_evidence.add_argument(
            "action", choices=["realtime"]
        )
        orderbook_evidence.add_argument("--store-path", default=None)
        orderbook_evidence.add_argument("--exchange", default="binance_futures")
        orderbook_evidence.add_argument("--horizon", default="1m")
        orderbook_evidence.add_argument("--window-days", type=int, default=30)
        orderbook_evidence.add_argument("--factor-ids", required=True)
        orderbook_evidence.add_argument("--evidence-dir", default=None)
        orderbook_evidence.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        orderbook_evidence.add_argument("--json", action="store_true")

    alpha_produce = _add(
        "alpha-produce",
        help=f"{prefix}Production alpha signal: real factor panel -> signal -> S26/S28/S27",
    )
    if alpha_produce is not None:
        alpha_produce.add_argument("--data-dir", default="data/soak_testnet_v2")
        alpha_produce.add_argument("--store-path", default=None)
        alpha_produce.add_argument("--symbol", required=True)
        alpha_produce.add_argument("--horizon", type=int, default=12)
        alpha_produce.add_argument("--exchange", default="binance_futures")
        alpha_produce.add_argument("--config-fingerprint", default="")
        alpha_produce.add_argument("--hypothesis-id", default="ob_alpha_v1")
        alpha_produce.add_argument("--hypothesis-db", default=None)
        alpha_produce.add_argument("--model-id", default="")
        alpha_produce.add_argument("--operator", default="ops")
        alpha_produce.add_argument("--window-days", type=int, default=7)
        alpha_produce.add_argument("--min-windows", type=int, default=10)
        alpha_produce.add_argument("--evidence-dir", default=None)
        alpha_produce.add_argument("--json", action="store_true")

    authority_readiness = _add(
        "alpha-authority-readiness",
        help=f"{prefix}Read-only Production Alpha Decision Authority readiness gate (Wave K P5)",
    )
    if authority_readiness is not None:
        authority_readiness.add_argument(
            "--edge-bps",
            type=float,
            default=None,
            help="Expected edge bps (default None = current production reality)",
        )
        authority_readiness.add_argument(
            "--edge-source",
            choices=["none", "test_fixture", "real_validated"],
            default="none",
            help="Edge provenance (default none; test fixtures are never "
            "production evidence)",
        )
        authority_readiness.add_argument(
            "--approved",
            action="store_true",
            help="Human approval flag (default False; never auto-approved)",
        )
        authority_readiness.add_argument(
            "--integration-mode",
            choices=["off", "audit_only", "enhance"],
            default="audit_only",
            help="Alpha decision integration mode (default audit_only)",
        )
        authority_readiness.add_argument("--json", action="store_true")

    learning_triggers = _add(
        "alpha-learning-triggers",
        help=f"{prefix}Advisory learning-loop lifecycle/revalidation triggers (Wave L P2)",
    )
    if learning_triggers is not None:
        learning_triggers.add_argument(
            "action",
            nargs="?",
            choices=["run", "status"],
            default="run",
            help="run = operator on-demand driver call; status = read advisory "
            "trigger records (HUMAN ACTION REQUIRED)",
        )
        learning_triggers.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        learning_triggers.add_argument("--operator", default="ops")
        learning_triggers.add_argument("--json", action="store_true")

    combination_readiness = _add(
        "alpha-combination-readiness",
        help=f"{prefix}Read-only Production Alpha Combination readiness gate (Wave M P5)",
    )
    if combination_readiness is not None:
        combination_readiness.add_argument(
            "--evidence-source",
            choices=["none", "test_fixture", "real_validated"],
            default="none",
            help="Multi-alpha evidence provenance (default none = current "
            "reality; test fixtures are never production evidence)",
        )
        combination_readiness.add_argument(
            "--multi-alpha-count",
            type=int,
            default=0,
            help="Number of combined alphas with real evidence (default 0)",
        )
        combination_readiness.add_argument(
            "--approved",
            action="store_true",
            help="Human approval flag (default False; never auto-approved)",
        )
        combination_readiness.add_argument(
            "--integration-mode",
            choices=["off", "audit_only", "enhance"],
            default="audit_only",
            help="Alpha decision integration mode (default audit_only)",
        )
        combination_readiness.add_argument("--json", action="store_true")

    runtime_readiness = _add(
        "alpha-runtime-readiness",
        help=f"{prefix}Read-only shadow runtime enablement readiness gate (Wave N P5)",
    )
    if runtime_readiness is not None:
        runtime_readiness.add_argument(
            "--evidence-source",
            choices=["none", "test_fixture", "real_validated"],
            default="none",
            help="Production outcome provenance (default none = current reality)",
        )
        runtime_readiness.add_argument(
            "--production-outcomes",
            type=int,
            default=0,
            help="Real production alpha outcomes count (default 0)",
        )
        runtime_readiness.add_argument(
            "--approved",
            action="store_true",
            help="Human approval flag (default False)",
        )
        runtime_readiness.add_argument(
            "--profile-enabled",
            action="store_true",
            help="Alpha runtime profile flag enabled (default False)",
        )
        runtime_readiness.add_argument("--json", action="store_true")

    multi_asset_signal = _add(
        "multi-asset-signal",
        help=f"{prefix}Multi-asset signal governance (Sprint 29)",
    )
    if multi_asset_signal is not None:
        multi_asset_signal.add_argument(
            "action", choices=["snapshot", "status"]
        )
        multi_asset_signal.add_argument("--universe", default=None)
        multi_asset_signal.add_argument("--per-symbol", default=None)
        multi_asset_signal.add_argument("--cross-sectional-ic", default=None)
        multi_asset_signal.add_argument("--portfolio-version", type=int, default=None)
        multi_asset_signal.add_argument("--config-fingerprint", default="")
        multi_asset_signal.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        multi_asset_signal.add_argument("--json", action="store_true")

    generation_closure = _add(
        "alpha-generation-closure",
        help=f"{prefix}Generation -> validation -> promotion closure (Sprint 30)",
    )
    if generation_closure is not None:
        generation_closure.add_argument(
            "action", choices=["register", "status"]
        )
        generation_closure.add_argument("--generation-run-id", required=True)
        generation_closure.add_argument("--validation-envelopes", default=None)
        generation_closure.add_argument("--promotion-stage", default="")
        generation_closure.add_argument("--promotion-receipt", default="")
        generation_closure.add_argument("--operator", default="ops")
        generation_closure.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        generation_closure.add_argument("--json", action="store_true")

    eligibility = _add(
        "online-learning-eligibility",
        help=f"{prefix}Read-only online-learning eligibility gate (Sprint 30)",
    )
    if eligibility is not None:
        eligibility.add_argument("--generation-closed", action="store_true")
        eligibility.add_argument("--scorecard-stable", action="store_true")
        eligibility.add_argument("--drift-monitored", action="store_true")
        eligibility.add_argument("--model-versioning", action="store_true")
        eligibility.add_argument("--policy-dry-run", action="store_true")
        eligibility.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        eligibility.add_argument("--json", action="store_true")

    alpha_attribution = _add(
        "alpha-attribution",
        help=f"{prefix}Read-only alpha attribution via decision-ledger trace (Wave G-A)",
    )
    if alpha_attribution is not None:
        alpha_attribution.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_attribution.add_argument(
            "--kinds", default="live_alpha,paper_alpha"
        )
        alpha_attribution.add_argument(
            "--auto",
            action="store_true",
            help="Governance-scoped auto attribution: scope to registered H1 "
            "alpha refs; fail-closed without a profile alpha registry",
        )
        alpha_attribution.add_argument("--json", action="store_true")

    alpha_readiness = _add(
        "alpha-readiness",
        help=f"{prefix}Read-only production alpha readiness (READY != ENABLED; Wave G-A)",
    )
    if alpha_readiness is not None:
        alpha_readiness.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_readiness.add_argument("--generation-closed", action="store_true")
        alpha_readiness.add_argument("--scorecard-stable", action="store_true")
        alpha_readiness.add_argument("--drift-monitored", action="store_true")
        alpha_readiness.add_argument("--model-versioning", action="store_true")
        alpha_readiness.add_argument("--policy-dry-run", action="store_true")
        alpha_readiness.add_argument("--json", action="store_true")

    alpha_registry = _add(
        "alpha-registry",
        help=f"{prefix}Alpha lifecycle registry register/status (Wave H1)",
    )
    if alpha_registry is not None:
        alpha_registry.add_argument(
            "action", choices=["register", "status"]
        )
        alpha_registry.add_argument("--alpha-ref", required=True)
        alpha_registry.add_argument("--hypothesis-id", default="")
        alpha_registry.add_argument("--model-id", default="")
        alpha_registry.add_argument("--source", default="")
        alpha_registry.add_argument("--evidence", default=None)
        alpha_registry.add_argument("--generation-run-id", default="")
        alpha_registry.add_argument("--closure-receipt", default="")
        alpha_registry.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_registry.add_argument("--json", action="store_true")

    alpha_health = _add(
        "alpha-health",
        help=f"{prefix}Read-only alpha health score (Wave H2)",
    )
    if alpha_health is not None:
        alpha_health.add_argument("--alpha-ref", required=True)
        alpha_health.add_argument("--validation-json", default=None)
        alpha_health.add_argument("--runtime-json", default=None)
        alpha_health.add_argument("--decay", type=float, default=None)
        alpha_health.add_argument("--data-dir", default="data/soak_testnet_v2")
        alpha_health.add_argument("--json", action="store_true")

    alpha_decay = _add(
        "alpha-decay",
        help=f"{prefix}Read-only alpha decay assessment (Wave H3)",
    )
    if alpha_decay is not None:
        alpha_decay.add_argument(
            "action", choices=["check"]
        )
        alpha_decay.add_argument("--alpha-ref", required=True)
        alpha_decay.add_argument("--decay", type=float, default=None)
        alpha_decay.add_argument("--threshold", type=float, default=0.5)
        alpha_decay.add_argument(
            "--trend", choices=["rising", "stable", "declining"], default=None
        )
        alpha_decay.add_argument(
            "--health-state",
            choices=["healthy", "marginal", "unhealthy", "not_scored"],
            default=None,
        )
        alpha_decay.add_argument("--json", action="store_true")

    alpha_lifecycle = _add(
        "alpha-lifecycle",
        help=f"{prefix}Alpha promotion governance (promote/suspend/retire/state; Wave H4)",
    )
    if alpha_lifecycle is not None:
        alpha_lifecycle.add_argument(
            "action", choices=["promote", "suspend", "retire", "state"]
        )
        alpha_lifecycle.add_argument("--alpha-ref", required=True)
        alpha_lifecycle.add_argument("--to", default="")
        alpha_lifecycle.add_argument("--reason", default="")
        alpha_lifecycle.add_argument("--operator", default="ops")
        alpha_lifecycle.add_argument("--human-approve", action="store_true")
        alpha_lifecycle.add_argument("--health-json", default=None)
        alpha_lifecycle.add_argument("--decay-json", default=None)
        alpha_lifecycle.add_argument("--confirm", default="")
        alpha_lifecycle.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_lifecycle.add_argument("--json", action="store_true")

    alpha_runtime_resolve = _add(
        "alpha-runtime-resolve",
        help=f"{prefix}Read-only alpha runtime resolver (Wave I P3)",
    )
    if alpha_runtime_resolve is not None:
        alpha_runtime_resolve.add_argument("--candidate-refs", required=True)
        alpha_runtime_resolve.add_argument(
            "--mode", choices=["live", "shadow"], default="live"
        )
        alpha_runtime_resolve.add_argument("--symbol", default="BTC/USDT")
        alpha_runtime_resolve.add_argument("--regime", default="")
        alpha_runtime_resolve.add_argument("--signals-json", required=True)
        alpha_runtime_resolve.add_argument("--health-json", default=None)
        alpha_runtime_resolve.add_argument("--decay-json", default=None)
        alpha_runtime_resolve.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_runtime_resolve.add_argument("--json", action="store_true")

    offline_sizing = _add(
        "offline-sizing-train",
        help=f"{prefix}Train offline size multiplier from fill-ingest ledger",
    )
    if offline_sizing is not None:
        offline_sizing.add_argument("--apply", action="store_true", help="Enable offline_sizing in runtime after train")
        offline_sizing.add_argument("--json", action="store_true")

    doctor = _add("doctor", help=f"{prefix}Testnet API & data connectivity")
    native_recovery = _add(
        "native-recovery",
        help=f"{prefix}Explicit Native fill recover + position sync (Restart Mandatory)",
    )
    if native_recovery is not None:
        native_recovery.add_argument("--config-dir", default="config")
        native_recovery.add_argument("--data-dir", default="data")
        native_recovery.add_argument(
            "--mode",
            choices=["demo", "live", "testnet"],
            default="demo",
            help="execution environment (testnet deprecated/fail-closed; default demo)",
        )
        native_recovery.add_argument("--all-symbols", action="store_true")
        native_recovery.add_argument("--skip-recover", action="store_true")
        native_recovery.add_argument("--skip-sync", action="store_true")
        native_recovery.add_argument("--report-path", default=None)
        native_recovery.add_argument("--json", action="store_true")

    ledger_reconcile = _add(
        "ledger-reconcile",
        help=f"{prefix}Reconcile UNKNOWN/SUBMITTING submission-ledger entries "
        "against venue evidence (WP-08B)",
    )
    if ledger_reconcile is not None:
        ledger_reconcile.add_argument("--config-dir", default="config/soak_demo")
        ledger_reconcile.add_argument("--data-dir", default="data/soak_testnet_v2")
        ledger_reconcile.add_argument(
            "--mode",
            choices=["demo", "live", "testnet"],
            default="demo",
            help="execution environment (testnet deprecated/fail-closed; default demo)",
        )
        ledger_reconcile.add_argument("--intent-id", default=None)
        ledger_reconcile.add_argument("--symbol", default=None)
        ledger_reconcile.add_argument("--json", action="store_true")

    fill_correction = _add(
        "fill-correction",
        help=f"{prefix}Audited fill correction (VOID) - immutable fill, "
        "correction + reconciliation only",
    )
    if fill_correction is not None:
        fill_correction.add_argument("--config-dir", default="config/soak_demo")
        fill_correction.add_argument("--data-dir", default="data/soak_testnet_v2")
        fill_correction.add_argument("--fill-id", required=True)
        fill_correction.add_argument("--reason", required=True)
        fill_correction.add_argument("--source", required=True)
        fill_correction.add_argument("--evidence", default="")
        fill_correction.add_argument("--type", choices=["VOID"], default="VOID")
        fill_correction.add_argument("--json", action="store_true")

    online_tick = _add(
        "online-adaptation-tick",
        help=f"{prefix}Online adaptation tick (Phase 1: audit + decay + "
        "refresh-candidate only; never auto-retrains/trades)",
    )
    if online_tick is not None:
        online_tick.add_argument("--config-dir", default="config/soak_demo")
        online_tick.add_argument("--data-dir", default="data/soak_testnet_v2")
        online_tick.add_argument("--json", action="store_true")

    ops_tick = _add("ops-health-tick", help=f"{prefix}Run one ops-reliability health tick (Phase 4)")
    if ops_tick is not None:
        ops_tick.add_argument("--data-dir", default="data")
        ops_tick.add_argument("--json", action="store_true")

    kill_cmd = _add(
        "kill",
        help=f"{prefix}Safety Kill Switch → HALTED (confirm=KILL_HALT)",
    )
    if kill_cmd is not None:
        kill_cmd.add_argument("--data-dir", default="data")
        kill_cmd.add_argument("--reason", default="ops_manual")
        kill_cmd.add_argument("--operator", default="ops")
        kill_cmd.add_argument(
            "--confirm",
            default="",
            help="Required token KILL_HALT",
        )
        kill_cmd.add_argument("--json", action="store_true")

    resume_cmd = _add(
        "resume",
        help=f"{prefix}Explicit Safety resume HALTED→NORMAL (confirm=RESUME_TRADING; Truth Verified)",
    )
    if resume_cmd is not None:
        resume_cmd.add_argument("--data-dir", default="data")
        resume_cmd.add_argument("--reason", default="ops_resume")
        resume_cmd.add_argument("--operator", default="ops")
        resume_cmd.add_argument(
            "--confirm",
            default="",
            help="Required token RESUME_TRADING",
        )
        resume_cmd.add_argument("--json", action="store_true")

    kill_status = _add("kill-status", help=f"{prefix}Show durable Kill / Safety state")
    if kill_status is not None:
        kill_status.add_argument("--data-dir", default="data")
        kill_status.add_argument("--json", action="store_true")

    flatten_cmd = _add(
        "flatten",
        help=f"{prefix}Emergency Flatten (confirm=FLATTEN_POSITION; venue-truth reduce-only)",
    )
    if flatten_cmd is not None:
        flatten_cmd.add_argument("--config-dir", default="config")
        flatten_cmd.add_argument("--data-dir", default="data")
        flatten_cmd.add_argument(
            "--mode",
            choices=["demo", "live", "testnet"],
            default="demo",
            help="execution environment (testnet deprecated/fail-closed; default demo)",
        )
        flatten_cmd.add_argument("--reason", default="ops_flatten")
        flatten_cmd.add_argument("--operator", default="ops")
        flatten_cmd.add_argument(
            "--confirm",
            default="",
            help="Required token FLATTEN_POSITION",
        )
        flatten_cmd.add_argument(
            "--symbols",
            default="",
            help="Comma-separated symbols (required for targeted flatten)",
        )
        flatten_cmd.add_argument("--json", action="store_true")

    doctor.add_argument(
        "--env",
        choices=["demo", "mainnet"],
        default="demo",
        help="connectivity probe environment (testnet retired; default demo)",
    )
    doctor.add_argument(
        "--config-dir",
        default="config",
        help="配置目录（默认 config；诊断默认 canonical analysis profile）",
    )
    doctor.add_argument(
        "--data-dir",
        default="data",
        help="数据目录（默认 data；诊断默认 canonical data）",
    )
    doctor.add_argument("symbol", default="BTC/USDT", nargs="?")
    doctor.add_argument("--model-health", action="store_true", help="L2 registry / providers / memory config (no model load)")
    doctor.add_argument(
        "--model-health-runtime",
        action="store_true",
        help="L2 dry-run probes (loads Kronos/TimesFM; run separately to avoid OOM)",
    )
    doctor.add_argument(
        "--model-health-embedding",
        action="store_true",
        help="Load local/OpenAI embedding and run encode smoke test",
    )
    doctor.add_argument(
        "--news-feeds",
        action="store_true",
        help="Probe configured RSS news_feeds (pip install sigforge[news])",
    )
    doctor.add_argument(
        "--market-data",
        action="store_true",
        help="Probe mainnet OHLCV for analyze path (min_ohlcv_bars guard)",
    )
    doctor.add_argument(
        "--secrets",
        action="store_true",
        help="List API keys / secrets fill status (never prints values)",
    )
    doctor.add_argument(
        "--layer-health",
        action="store_true",
        help="L1–L6 static layer health config (memory, ml-direction, scenario gates)",
    )
    doctor.add_argument("--json", action="store_true")

    retrain_sched = _add(
        "forecast-retrain-scheduler",
        help=f"{prefix}Run periodic auto-retrain checks (blocking loop)",
    )
    retrain_sched.add_argument("symbol", default="BTC/USDT", nargs="?")
    retrain_sched.add_argument("--interval-hours", type=float, default=None)
    retrain_sched.add_argument("--once", action="store_true", help="Run a single tick and exit")
    retrain_sched.add_argument("--paper", action="store_true")
    retrain_sched.add_argument("--json", action="store_true")

    freqtrade = _add("freqtrade-export", help=f"{prefix}Export analyze signal as Freqtrade JSON")
    freqtrade.add_argument("symbol", default="BTC/USDT", nargs="?")
    freqtrade.add_argument("--paper", action="store_true")
    freqtrade.add_argument("--out", default="data/freqtrade_signal.json")

    ft_backtest = _add("freqtrade-backtest", help=f"{prefix}Run or print Freqtrade backtest command")
    if ft_backtest is not None:
        ft_backtest.add_argument("--config", default=None)
        ft_backtest.add_argument("--timerange", default=None)

    ft_health = _add("freqtrade-health", help=f"{prefix}SignalBridge queue depth + process mode")

    ft_start = _add("freqtrade-start", help=f"{prefix}Print freqtrade trade start command")
    if ft_start is not None:
        ft_start.add_argument("--testnet", action="store_true")
        ft_start.add_argument("--live", action="store_true")

    ft_sync = _add("ft-sync-whitelist", help=f"{prefix}Factor rank → FT whitelist (+ optional config patch)")
    if ft_sync is not None:
        ft_sync.add_argument("--profile", default="live_alpha")
        ft_sync.add_argument("--timeframe", "-t", default=None)
        ft_sync.add_argument("--top", type=int, default=None)
        ft_sync.add_argument("--with-daily", action="store_true")
        ft_sync.add_argument("--apply-config", action="store_true", help="Patch execution.freqtrade.config_path")
        ft_sync.add_argument("--json", action="store_true")

    finrl = _add("finrl-experiment", help=f"{prefix}Gated FinRL position-sizing experiment")
    finrl.add_argument("--paper", action="store_true")
    finrl.add_argument("--json", action="store_true")

    live_pf = _add("live-preflight", help=f"{prefix}实盘可信前置检查（L2 模型 / ML artifact / 门禁）")
    live_pf.add_argument("symbol", default="BTC/USDT", nargs="?")
    live_pf.add_argument("--profile", default="live_credible")
    live_pf.add_argument(
        "--config-dir",
        default=None,
        help="Production Hardening: run the environment/profile preflight gate "
        "against this config dir (e.g. config/small_live)",
    )
    live_pf.add_argument(
        "--data-dir",
        default=None,
        help="Data dir for the production preflight gate (default: data/small_live)",
    )
    live_pf.add_argument(
        "--probe",
        action="store_true",
        help="read-only fetch_balance probe against the mainnet venue",
    )
    live_pf.add_argument("--json", action="store_true")

    live_gate = _add("live-gate", help=f"{prefix}Phase 6 Gate 证据包聚合（Go/No-Go 报告）")
    live_gate.add_argument("symbol", default="BTC/USDT", nargs="?")
    live_gate.add_argument("--save", action="store_true", help="写入 docs/hardening/Phase6_Gate_Evidence_<date>.md")
    live_gate.add_argument("--json", action="store_true", help="JSON 输出")
    live_gate.add_argument("--docs-dir", default="docs/hardening", help="报告搜索目录")
    obs_log = _add("observation-log", help=f"{prefix}Phase 6 观察窗事故记录（open/resolve/list）")
    obs_log.add_argument("action", choices=["open", "resolve", "list", "summary"], help="操作类型")
    obs_log.add_argument("--category", choices=["truth", "risk", "ops", "other"], default="other")
    obs_log.add_argument("--desc", default="", help="事故描述（open 用）")
    obs_log.add_argument("--id", default="", dest="event_id", help="事故 ID（resolve 用）")
    obs_log.add_argument("--explanation", default="", help="解释说明（resolve 用）")
    obs_log.add_argument("--log-path", default="data/obs/observation_window.jsonl", help="JSONL 存储路径")
    obs_log.add_argument("--json", action="store_true", help="JSON 输出")

    news_digest = _add(
        "news-digest",
        help=f"{prefix}RSS/headline digest via news_digest CognitionPlugin (read-only)",
    )
    if news_digest is not None:
        news_digest.add_argument("symbol", default="BTC/USDT", nargs="?")
        news_digest.add_argument("--json", action="store_true")

    etf_sync = _add(
        "etf-sync-farside",
        help=f"{prefix}Scrape Farside ETF tables → data/etf_flow/*.json",
    )
    if etf_sync is not None:
        etf_sync.add_argument(
            "--asset",
            choices=["btc", "eth", "sol", "hype", "all"],
            default="all",
        )
        etf_sync.add_argument("--json", action="store_true")

    san_sync = _add(
        "santiment-sync",
        help=f"{prefix}Pull Santiment metrics → data/santiment cache",
    )
    if san_sync is not None:
        san_sync.add_argument("--slug", default=None, help="Optional slug filter (e.g. bitcoin)")
        san_sync.add_argument("--json", action="store_true")


def dispatch_admin(args) -> int:
    from sigforge.cli import forecast as forecast_cli

    cmd = args.admin_command
    if cmd == "backtest":
        return asyncio.run(forecast_cli.cmd_backtest(args))
    if cmd == "outcomes":
        return asyncio.run(forecast_cli.cmd_outcomes(args))
    if cmd == "forecast-eval":
        return asyncio.run(forecast_cli.cmd_forecast_eval(args))
    if cmd == "forecast-retrain-check":
        return forecast_cli.cmd_forecast_retrain_check(args)
    if cmd == "forecast-retrain":
        return forecast_cli.cmd_forecast_retrain(args)
    if cmd == "forecast-retrain-scheduler":
        return asyncio.run(forecast_cli.cmd_forecast_retrain_scheduler(args))
    if cmd == "leaderboard":
        return asyncio.run(cmd_leaderboard(args))
    if cmd == "alpha-report":
        return cmd_alpha_report(args)
    if cmd == "ops-gate":
        return cmd_ops_gate(args)
    if cmd == "daily-alpha":
        return cmd_daily_alpha(args)
    if cmd == "execution-gap":
        return cmd_execution_gap(args)
    if cmd == "alpha-optimize":
        return asyncio.run(cmd_alpha_optimize(args))
    if cmd == "weights-status":
        return cmd_weights_status(args)
    if cmd == "fill-ingest":
        return asyncio.run(cmd_fill_ingest(args))
    if cmd == "first-order-evidence":
        return asyncio.run(cmd_first_order_evidence(args))
    if cmd == "hitl-gate":
        return cmd_hitl_gate(args)
    if cmd == "observability-status":
        return cmd_observability_status(args)
    if cmd == "model-manifest":
        return cmd_model_manifest(args)
    if cmd == "model-promote":
        return cmd_model_promote(args)
    if cmd == "promotion-history":
        return cmd_promotion_history(args)
    if cmd == "model-validation":
        return cmd_model_validation(args)
    if cmd == "ensemble-snapshot":
        return cmd_ensemble_snapshot(args)
    if cmd == "ensemble-status":
        return cmd_ensemble_status(args)
    if cmd == "model-hypothesis-link":
        return cmd_model_hypothesis_link(args)
    if cmd == "model-hypothesis-links":
        return cmd_model_hypothesis_links(args)
    if cmd == "model-lifecycle":
        return cmd_model_lifecycle(args)
    if cmd == "model-health-check":
        return cmd_model_health_check(args)
    if cmd == "audit-reconcile":
        return cmd_audit_reconcile(args)
    if cmd == "ensemble-trace":
        return cmd_ensemble_trace(args)
    if cmd == "model-revalidation-status":
        return cmd_model_revalidation_status(args)
    if cmd == "online-learning":
        return cmd_online_learning(args)
    if cmd == "portfolio-snapshot":
        return cmd_portfolio_snapshot(args)
    if cmd == "portfolio-status":
        return cmd_portfolio_status(args)
    if cmd == "regime-model":
        return cmd_regime_model(args)
    if cmd == "regime-evidence":
        return cmd_regime_evidence(args)
    if cmd == "regime-status":
        return cmd_regime_status(args)
    if cmd == "alpha-closure":
        return cmd_alpha_closure(args)
    if cmd == "alpha-generation":
        return cmd_alpha_generation(args)
    if cmd == "factor-closure":
        return cmd_factor_closure(args)
    if cmd == "orderbook-evidence":
        return cmd_orderbook_evidence(args)
    if cmd == "alpha-produce":
        return cmd_alpha_produce(args)
    if cmd == "alpha-authority-readiness":
        return cmd_alpha_authority_readiness(args)
    if cmd == "alpha-learning-triggers":
        return cmd_alpha_learning_triggers(args)
    if cmd == "alpha-combination-readiness":
        return cmd_alpha_combination_readiness(args)
    if cmd == "alpha-runtime-readiness":
        return cmd_alpha_runtime_readiness(args)
    if cmd == "multi-asset-signal":
        return cmd_multi_asset_signal(args)
    if cmd == "alpha-generation-closure":
        return cmd_alpha_generation_closure(args)
    if cmd == "online-learning-eligibility":
        return cmd_online_learning_eligibility(args)
    if cmd == "alpha-attribution":
        return cmd_alpha_attribution(args)
    if cmd == "alpha-readiness":
        return cmd_alpha_readiness(args)
    if cmd == "alpha-registry":
        return cmd_alpha_registry(args)
    if cmd == "alpha-health":
        return cmd_alpha_health(args)
    if cmd == "alpha-decay":
        return cmd_alpha_decay(args)
    if cmd == "alpha-lifecycle":
        return cmd_alpha_lifecycle(args)
    if cmd == "alpha-runtime-resolve":
        return cmd_alpha_runtime_resolve(args)
    if cmd == "offline-sizing-train":
        return cmd_offline_sizing_train(args)
    if cmd == "doctor":
        return asyncio.run(cmd_doctor(args))
    if cmd == "native-recovery":
        from sigforge.cli.admin_native_recovery import cmd_native_recovery

        return cmd_native_recovery(args)
    if cmd == "ledger-reconcile":
        from sigforge.cli.admin_ledger_reconcile import cmd_ledger_reconcile

        return cmd_ledger_reconcile(args)
    if cmd == "fill-correction":
        from sigforge.cli.admin_fill_correction import cmd_fill_correction

        return cmd_fill_correction(args)
    if cmd == "online-adaptation-tick":
        from sigforge.cli.admin_online_adaptation import cmd_online_adaptation_tick

        return cmd_online_adaptation_tick(args)
    if cmd == "ops-health-tick":
        from sigforge.cli.admin_ops import cmd_ops_health_tick

        return cmd_ops_health_tick(args)
    if cmd == "kill":
        from sigforge.cli.admin_kill import cmd_kill

        return cmd_kill(args)
    if cmd == "resume":
        from sigforge.cli.admin_kill import cmd_resume

        return cmd_resume(args)
    if cmd == "kill-status":
        from sigforge.cli.admin_kill import cmd_kill_status

        return cmd_kill_status(args)
    if cmd == "flatten":
        from sigforge.cli.admin_flatten import cmd_flatten

        return cmd_flatten(args)
    if cmd == "freqtrade-export":
        return asyncio.run(cmd_freqtrade_export(args))
    if cmd == "freqtrade-backtest":
        return cmd_freqtrade_backtest(args)
    if cmd == "freqtrade-health":
        return cmd_freqtrade_health(args)
    if cmd == "freqtrade-start":
        return cmd_freqtrade_start(args)
    if cmd == "ft-sync-whitelist":
        return asyncio.run(cmd_ft_sync_whitelist(args))
    if cmd == "finrl-experiment":
        return asyncio.run(cmd_finrl_experiment(args))
    if cmd == "observation-log":
        return cmd_observation_log(args)
    if cmd == "live-gate":
        return cmd_live_gate(args)
    if cmd == "live-preflight":
        return cmd_live_preflight(args)
    if cmd == "news-digest":
        return asyncio.run(cmd_news_digest(args))
    if cmd == "etf-sync-farside":
        return cmd_etf_sync_farside(args)
    if cmd == "santiment-sync":
        return cmd_santiment_sync(args)
    return 1


def dispatch_legacy(command: str, args) -> int | None:
    """Top-level aliases for `sig-forge admin ...` commands (backward compatible)."""
    if command == "leaderboard":
        return asyncio.run(cmd_leaderboard(args))
    if command == "alpha-report":
        return cmd_alpha_report(args)
    if command == "doctor":
        return asyncio.run(cmd_doctor(args))
    if command == "freqtrade-export":
        return asyncio.run(cmd_freqtrade_export(args))
    if command == "finrl-experiment":
        return asyncio.run(cmd_finrl_experiment(args))
    return None


def cmd_live_preflight(args) -> int:
    import json

    from sigforge.application.live_credible import run_live_preflight
    from sigforge.application.factory import build_app

    if args.config_dir or args.data_dir:
        # Isolation: the layer-health section must use the SAME config/data
        # context as the prod gate — never build a default config/+data/ app
        # that writes into canonical data/.
        app = build_app(
            "paper",
            with_execution=False,
            config_dir=args.config_dir or "config/small_live",
            data_dir=args.data_dir or "data/small_live",
        )
    else:
        app = build_app("paper", with_execution=False)
    report = run_live_preflight(app, args.symbol, profile=args.profile)

    prod_result = None
    if args.config_dir or args.data_dir:
        from sigforge.application.live_preflight import (
            render_preflight,
            run_live_preflight as run_prod_preflight,
        )

        probe_exchange = None
        if args.probe:
            from sigforge.core.config.binance_env import BinanceEnvironment

            try:
                live_app = build_app(
                    "live",
                    config_dir=args.config_dir or "config/small_live",
                    data_dir=args.data_dir or "data/small_live",
                    with_execution=True,
                    environment=BinanceEnvironment.MAINNET,
                    confirm_live=True,
                )
            except Exception as exc:  # noqa: BLE001 - probe must fail cleanly
                print(f"FAIL: live-preflight --probe could not build live app: {exc}")
                return 1
            probe_exchange = (
                live_app.pipeline.exchange if live_app.pipeline is not None else None
            )
            if probe_exchange is None:
                print("FAIL: live-preflight --probe requires an execution pipeline")
                return 1
        prod_result = run_prod_preflight(
            config_dir=args.config_dir or "config/small_live",
            data_dir=args.data_dir or "data/small_live",
            probe_exchange=probe_exchange,
        )

    if args.json:
        payload = {
            "symbol": report.symbol,
            "profile": report.profile,
            "ok": report.ok,
            "production_gate": (
                prod_result.to_dict() if prod_result is not None else None
            ),
            "checks": [
                {"name": c.name, "ok": c.ok, "message": c.message, "hint": c.hint}
                for c in report.checks
            ],
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print("\n".join(report.lines()))
        if prod_result is not None:
            print("\n".join(render_preflight(prod_result)))
        else:
            print(
                "NOTE: production gate skipped; pass --config-dir/--data-dir "
                "to run the environment/profile preflight gate"
            )
    ok = report.ok and (prod_result is None or prod_result.passed)
    return 0 if ok else 1


def cmd_live_gate(args) -> int:
    import json
    from datetime import datetime, timezone
    from pathlib import Path

    from sigforge.application.factory import build_app
    from sigforge.application.phase6_gate import run_phase6_gate

    app = build_app("paper", with_execution=False)
    docs_dir = Path(args.docs_dir)
    report = run_phase6_gate(app, args.symbol, docs_dir=docs_dir)

    if args.json:
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print("\n".join(report.summary_lines()))

    if getattr(args, "save", False):
        date_str = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        out_path = docs_dir / f"Phase6_Gate_Evidence_{date_str}.md"
        out_path.write_text(report.to_markdown(), encoding="utf-8")
        print(f"\nReport saved: {out_path}")

    return 0 if report.verdict == "GO" else 1

def cmd_observation_log(args) -> int:
    import json
    from pathlib import Path

    from sigforge.application.observation_log import ObservationLog

    log = ObservationLog(Path(args.log_path))
    action = args.action

    if action == "open":
        if not args.desc:
            print("ERROR: --desc required for open")
            return 1
        evt = log.open_event(args.category, args.desc)
        if args.json:
            print(json.dumps(evt.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"[OPENED] id={evt.event_id}  category={evt.category}  {evt.timestamp}")
            print(f"  {evt.description}")
        return 0

    if action == "resolve":
        if not args.event_id:
            print("ERROR: --id required for resolve")
            return 1
        evt = log.resolve_event(args.event_id, args.explanation)
        if args.json:
            print(json.dumps(evt.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"[RESOLVED] resolves={args.event_id}  {evt.timestamp}")
            print(f"  explanation: {evt.explanation}")
        return 0

    if action == "summary":
        s = log.summary()
        if args.json:
            print(json.dumps(s, ensure_ascii=False, indent=2))
        else:
            clear = "YES (observation window CLEAR)" if s["observation_window_clear"] else "NO — open incidents remain"
            print(f"Total events : {s['total']}")
            print(f"Open         : {s['open']}")
            print(f"Resolved     : {s['resolved']}")
            print(f"Window clear : {clear}")
        return 0 if s["observation_window_clear"] else 1

    # action == "list"
    events = log.load()
    if args.json:
        print(json.dumps([e.to_dict() for e in events], ensure_ascii=False, indent=2))
    else:
        if not events:
            print("(no events)")
        for e in events:
            tag = "[ OPEN ]" if e.event_type == "open" else "[RESOLVE]"
            print(f"{tag} {e.event_id}  {e.category:6s}  {e.timestamp}  {e.description}")
            if e.explanation:
                print(f"          explanation: {e.explanation}")
    return 0

async def cmd_leaderboard(args) -> int:
    from sigforge.layer7_evolution.leaderboard import AgentLeaderboard

    app = analysis_app()
    if app.signal_store is None:
        print("signal store not configured")
        return 1
    lb = AgentLeaderboard(app.signal_store.db_path)
    print(lb.render_markdown(args.regime))
    return 0


def cmd_alpha_report(args) -> int:
    import asyncio

    from sigforge.layer7_evolution.alpha.api_helpers import build_full_alpha_report
    from sigforge.layer7_evolution.alpha.report import render_json, render_text
    from sigforge.layer7_evolution.alpha.sample_progress import (
        build_live_sample_progress,
        render_sample_progress_feishu,
    )
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    report = asyncio.run(build_full_alpha_report(app))
    if report is None:
        print("evaluation ledger not configured")
        return 1
    if args.json:
        print(render_json(report))
    else:
        print(render_text(report))

    if getattr(args, "push_feishu", False) and app.evaluation_ledger and app.settings:
        progress = build_live_sample_progress(app.evaluation_ledger, app.settings.alpha)
        resp = FeishuNotifier().send_text(render_sample_progress_feishu(progress))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}")
            return 1
    return 0


def _freqtrade_health_ok(settings) -> bool | None:
    try:
        from sigforge.application.freqtrade_worker import bridge_health

        return bool(bridge_health(settings=settings).get("ok"))
    except Exception:
        return None


def _ops_gate_decay_monitor(app):
    if getattr(app, "settings", None) is None:
        return None
    from sigforge.layer7_evolution.alpha.ops_gate import build_alpha_decay_monitor

    return build_alpha_decay_monitor(
        app.settings.alpha,
        getattr(app, "signal_store", None),
    )


def cmd_ops_gate(args) -> int:
    import sys
    from dataclasses import asdict

    from sigforge.layer7_evolution.alpha.ops_gate import (
        capital_thin_limits_configured,
        evaluate_ops_gate,
        evaluate_ops_gate_phased,
        render_ops_gate_feishu,
        render_ops_gate_phased_feishu,
    )
    from sigforge.application.emergency_gate import is_emergency_active
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    if app.evaluation_ledger is None or app.settings is None:
        print("evaluation ledger not configured", file=sys.stderr)
        return 1

    phase_arg = getattr(args, "phase", "all")
    phase: int | str = int(phase_arg) if phase_arg in {"1", "2"} else "all"
    emergency_active = False
    if app.pipeline is not None and app.pipeline.trading_context is not None:
        emergency_active = is_emergency_active(app.pipeline.trading_context)

    capital_ok = capital_thin_limits_configured(
        capital_thin_limits_v0=app.settings.execution.capital_thin_limits_v0,
        live_capital_max_usdt=app.settings.capital_thin_limits.live_capital_max_usdt,
    )

    if app.settings.execution.ops_gate_phases_v0:
        result = evaluate_ops_gate_phased(
            app.evaluation_ledger,
            app.settings.alpha,
            emergency_active=emergency_active,
            capital_configured=capital_ok,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
            phase=phase,
        )
        render = render_ops_gate_phased_feishu(result)
        if args.json:
            print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
        else:
            print(render)
        if getattr(args, "push", False):
            resp = FeishuNotifier().send_text(render)
            if not resp.get("ok"):
                print(f"feishu push failed: {resp}", file=sys.stderr)
                return 1
        return 1 if result.verdict == "no_go" else 0

    result = evaluate_ops_gate(
        app.evaluation_ledger,
        app.settings.alpha,
        ft_health_ok=_freqtrade_health_ok(app.settings),
        decay_monitor=_ops_gate_decay_monitor(app),
    )
    if args.json:
        print(json.dumps(asdict(result), ensure_ascii=False, indent=2))
    else:
        print(render_ops_gate_feishu(result))

    if getattr(args, "push", False):
        resp = FeishuNotifier().send_text(render_ops_gate_feishu(result))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}", file=sys.stderr)
            return 1
    return 1 if result.verdict == "no_go" else 0


def cmd_daily_alpha(args) -> int:
    import asyncio
    import sys
    from datetime import date
    from pathlib import Path

    from sigforge.layer7_evolution.alpha.api_helpers import build_full_alpha_report
    from sigforge.layer7_evolution.alpha.report import render_json, render_text
    from sigforge.layer7_evolution.alpha.ops_gate import (
        evaluate_ops_gate,
        render_ops_gate_feishu,
    )
    from sigforge.notifications.feishu import FeishuNotifier

    app = analysis_app()
    report = asyncio.run(build_full_alpha_report(app))
    if report is None:
        print("evaluation ledger not configured", file=sys.stderr)
        return 1

    if not getattr(args, "quiet", False):
        print(render_text(report))

    out_dir = Path("data/ops")
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    snapshot_path = out_dir / f"alpha-report-{stamp}.json"
    snapshot_path.write_text(render_json(report), encoding="utf-8")

    if not getattr(args, "no_push_feishu", False) and app.evaluation_ledger and app.settings:
        ops_result = evaluate_ops_gate(
            app.evaluation_ledger,
            app.settings.alpha,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
        )
        resp = FeishuNotifier().send_text(render_ops_gate_feishu(ops_result))
        if not resp.get("ok"):
            print(f"feishu push failed: {resp}", file=sys.stderr)
            return 1
    return 0


def _doctor_ops_gate_summary() -> dict | None:
    from sigforge.layer7_evolution.alpha.ops_gate import evaluate_ops_gate

    try:
        app = analysis_app()
        if app.evaluation_ledger is None or app.settings is None:
            return None
        result = evaluate_ops_gate(
            app.evaluation_ledger,
            app.settings.alpha,
            ft_health_ok=_freqtrade_health_ok(app.settings),
            decay_monitor=_ops_gate_decay_monitor(app),
        )
    except Exception as exc:
        return {"status": "unavailable", "error": str(exc)}
    return {
        "status": "ok",
        "verdict": result.verdict,
        "reason": result.reason,
        "live_count": result.live_count,
        "soak_days": result.soak_days,
        "p50_gap_bps": result.p50_gap_bps,
        "excess_mean_bps": result.excess_mean_bps,
    }


def cmd_execution_gap(args) -> int:
    from sigforge.layer7_evolution.alpha.execution_gap import (
        build_execution_gap_report,
        render_execution_gap_json,
        render_execution_gap_text,
    )

    app = analysis_app()
    if app.evaluation_ledger is None:
        print("evaluation ledger not configured")
        return 1
    report = build_execution_gap_report(app.evaluation_ledger, limit=args.limit)
    if args.json:
        print(render_execution_gap_json(report))
    else:
        print(render_execution_gap_text(report))
    return 0


async def cmd_alpha_optimize(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.layer7_evolution.alpha.optimizer_run import run_alpha_optimize

    app = build_app("paper", with_execution=False)
    patch = await run_alpha_optimize(app, apply=args.apply)
    payload = patch.model_dump(mode="json")
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(patch.message)
        if patch.adjustments:
            print(f"  regime={patch.regime}  dry_run={patch.dry_run}")
            for agent_id, delta in patch.adjustments.items():
                print(f"    {agent_id}: {delta:+.4f}")
    return 0 if patch.adjustments or "不足" not in patch.message else 1


def cmd_weights_status(args) -> int:
    import json

    from sigforge.layer7_evolution.service import get_last_weight_patch
    from sigforge.layer7_evolution.weights_status import build_weights_status, render_weights_status_text

    status = build_weights_status(
        "config",
        regime=args.regime,
        last_patch=get_last_weight_patch(),
    )
    if args.json:
        print(json.dumps(status, ensure_ascii=False, indent=2))
    else:
        print(render_weights_status_text(status))
    return 0


async def cmd_fill_ingest(args) -> int:
    from pathlib import Path

    from sigforge.application.factory import _resolve_signal_bridge_path
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer5_execution.bridge.fill_ingest import FillIngestService
    from sigforge.layer5_execution.bridge.store import SignalBridge
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    config_dir = getattr(args, "config_dir", "config/soak_demo")
    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    data_dir.mkdir(parents=True, exist_ok=True)
    # S1-A lightweight path: build only what ingest needs (settings + bridge +
    # evaluation ledger). No full App / Chroma / forecast / hub construction.
    settings = load_sigforge_settings(config_dir)
    bridge = SignalBridge(_resolve_signal_bridge_path(settings, data_dir))
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    svc = FillIngestService(
        bridge,
        ledger,
        bus=None,
        repository=None,
    )
    results = await svc.ingest_pending_async()
    if args.json:
        print(json.dumps({"ingested": len(results), "results": results}, ensure_ascii=False, indent=2))
    else:
        print(f"fill-ingest: processed={len(results)}")
        for row in results:
            print(
                f"  fill_id={row['fill_id']} trace={row['trace_id']} "
                f"status={row['status']} alpha_bps={row.get('alpha_bps')}"
            )
    return 0


async def cmd_first_order_evidence(args) -> int:
    """Sprint 3B: read-only first-order live evidence aggregation."""

    from pathlib import Path

    from sigforge.application.factory import _resolve_signal_bridge_path
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer7_evolution.alpha.first_order_evidence import (
        build_first_order_evidence,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger

    config_dir = getattr(args, "config_dir", "config/soak_demo")
    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    data_dir.mkdir(parents=True, exist_ok=True)
    settings = load_sigforge_settings(config_dir)
    ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    bridge_path = _resolve_signal_bridge_path(settings, data_dir)
    evidence = build_first_order_evidence(ledger, bridge_path=bridge_path)
    from sigforge.layer7_evolution.alpha.operational_readiness import (
        build_operational_readiness,
    )

    readiness = build_operational_readiness(
        settings,
        heartbeat_path=data_dir / "health" / "sigforge_heartbeat.json",
    )
    evidence_dict = evidence.to_dict()
    evidence_dict["operational_readiness"] = readiness.to_dict()
    if getattr(args, "json", False):
        print(json.dumps(evidence_dict, ensure_ascii=False, indent=2, default=str))
    else:
        payload = evidence_dict
        print(f"first-order-evidence: status={payload['status']}")
        print(f"  fills={payload['fills']} engines={payload['engines']}")
        print(f"  latest_fill_ts={payload['latest_fill_ts']}")
        print(f"  tca={payload['tca']}")
        print(f"  pnl={payload['pnl']}")
        print(f"  regimes={payload['regimes']}")
        print(f"  paper_fills={payload['paper_fills']} (simulated)")
        print(f"  readiness_ok={payload['operational_readiness']['ok']}")
    return 0


def cmd_hitl_gate(args) -> int:
    """Sprint 4: read-only Small-Live HITL gate (fail-closed)."""

    import json

    from pathlib import Path

    from sigforge.application.factory import build_app
    from sigforge.application.hitl_gate import run_hitl_gate

    config_dir = getattr(args, "config_dir", "config/small_live")
    data_dir = Path(getattr(args, "data_dir", "data/small_live"))
    symbol = getattr(args, "symbol", "BTC/USDT")
    app = build_app(
        "paper",
        config_dir=config_dir,
        data_dir=data_dir,
        with_execution=True,
    )
    verdict = run_hitl_gate(
        app,
        symbol=symbol,
        heartbeat_path=data_dir / "health" / "sigforge_heartbeat.json",
    )
    payload = verdict.to_dict()
    if getattr(args, "check_fills", False):
        # Informational annex only: first-order evidence NEVER changes the gate
        # verdict (responsibility separation; Sprint 4 adjustment).
        from sigforge.application.factory import _resolve_signal_bridge_path
        from sigforge.layer7_evolution.alpha.first_order_evidence import (
            build_first_order_evidence,
        )

        evidence = build_first_order_evidence(
            app.evaluation_ledger,
            bridge_path=_resolve_signal_bridge_path(app.settings, data_dir),
        )
        payload["evidence"] = evidence.to_dict()
        payload["evidence"]["verdict_impact"] = "none"
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"hitl-gate: {verdict.verdict}")
        for reason in verdict.reasons:
            print(f"  - {reason}")
        print(f"  {verdict.human_approval_boundary}")
    return 0 if verdict.verdict == "READY" else 1


def cmd_observability_status(args) -> int:
    """Sprint 5: read-only unified observability status."""

    import json

    from pathlib import Path

    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer7_evolution.observability.status import (
        build_observability_status,
    )

    config_dir = getattr(args, "config_dir", "config/small_live")
    data_dir = Path(getattr(args, "data_dir", "data/small_live"))
    settings = load_sigforge_settings(config_dir)
    status = build_observability_status(data_dir, settings=settings)
    if getattr(args, "json", False):
        print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2, default=str))
    else:
        payload = status.to_dict()
        print("observability-status (read-only)")
        for section in ("runtime_health", "watchdog", "recovery", "incidents", "alerts_channel"):
            value = payload[section]
            ok = value.get("available", True)
            print(f"  {section}: {'available' if ok else 'unavailable'} "
                  f"({value.get('reason', '')})")
    return 0


def cmd_model_manifest(args) -> int:
    """Sprint 6: read-only inspection of model run manifests."""

    import json

    from pathlib import Path

    from sigforge.application.factory import _rebase_artifact_dir
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer2_forecast.training.manifest import load_run_manifests

    config_dir = getattr(args, "config_dir", "config")
    data_dir = Path(getattr(args, "data_dir", "data"))
    settings = load_sigforge_settings(config_dir)
    artifact_dir = getattr(args, "artifact_dir", None) or str(
        _rebase_artifact_dir(settings, data_dir).forecast.prediction.artifact_dir
    )
    manifests = load_run_manifests(artifact_dir)
    payload = {
        "artifact_dir": artifact_dir,
        "count": len(manifests),
        "manifests": [m.to_dict() for m in manifests],
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"model-manifest: {len(manifests)} manifest(s) in {artifact_dir}")
        for manifest in manifests:
            print(
                f"  {manifest.symbol} h{manifest.horizon} "
                f"model_id={manifest.model_id} "
                f"cfg={manifest.config_fingerprint[:12]}"
            )
    return 0


def cmd_model_promote(args) -> int:
    """Sprint 7: fail-closed promotion gate + append-only receipt via CLI.

    Reuses the Promotion Gate/Registry from Commit 1; this handler only
    orchestrates them (no duplicated governance logic).
    """

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.promotion import (
        FileEvidenceProvider,
        PromotionRegistry,
        promote,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    evidence_dir = Path(
        getattr(args, "evidence_dir", None) or (data_dir / "promotion" / "evidence")
    )
    registry = PromotionRegistry(data_dir / "promotion" / "promotion_registry.db")
    provider = FileEvidenceProvider(evidence_dir)
    verdict, record = promote(
        args.model_id,
        args.to_stage,
        registry=registry,
        evidence_provider=provider,
        human_approved=bool(getattr(args, "human_approve", False)),
        promoted_by=getattr(args, "promoted_by", "ops"),
    )
    payload = {
        "model_id": args.model_id,
        "target_stage": args.to_stage,
        "verdict": verdict.to_dict(),
        "receipt": record.to_dict() if record is not None else None,
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        status = "ALLOWED" if verdict.allowed else "BLOCKED"
        print(f"model-promote: {args.model_id} -> {args.to_stage}: {status}")
        for reason in verdict.reasons:
            print(f"  - {reason}")
        if record is not None:
            print(f"  receipt={record.receipt_hash}")
    return 0 if verdict.allowed and record is not None else 1


def cmd_promotion_history(args) -> int:
    """Sprint 7: read-only promotion history (never writes the registry)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.promotion import PromotionRegistry

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "promotion" / "promotion_registry.db"
    if not db_path.exists():
        payload = {
            "model_id": args.model_id,
            "count": 0,
            "records": [],
            "current_stage": None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
        else:
            print(f"promotion-history: 0 record(s) for {args.model_id}")
        return 0
    registry = PromotionRegistry(db_path)
    records = registry.history(args.model_id)
    payload = {
        "model_id": args.model_id,
        "count": len(records),
        "records": [r.to_dict() for r in records],
        "current_stage": registry.current_stage(args.model_id),
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(f"promotion-history: {len(records)} record(s) for {args.model_id}")
        for record in records:
            print(
                f"  {record.promoted_at} {record.from_stage or '-'} "
                f"-> {record.to_stage} by={record.promoted_by} "
                f"receipt={record.receipt_hash[:12]}"
            )
    return 0


def cmd_model_validation(args) -> int:
    """Sprint 11: emit model-bound validation evidence envelopes.

    Computes nothing itself - it binds already-computed metrics (provided as
    flags) to model_id + manifest_fingerprint and writes Sprint 8 envelopes
    that the Promotion Gate can consume. Evidence emission only.
    """

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.validation import (
        build_model_validation_report,
        emit_validation_envelopes,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    evidence_dir = Path(
        getattr(args, "evidence_dir", None)
        or (data_dir / "promotion" / "evidence")
    )
    risk: dict = {}
    if getattr(args, "risk_json", None):
        risk = json.loads(args.risk_json)
    if getattr(args, "joint", False):
        from sigforge.layer2_forecast.validation import (
            build_joint_validation_report,
            emit_joint_validation_envelopes,
        )

        per_horizon = json.loads(args.per_horizon_metrics) if args.per_horizon_metrics else {}
        report = build_joint_validation_report(
            model_id=args.model_id,
            manifest_fingerprint=args.manifest_fingerprint,
            symbol=args.symbol,
            horizons=sorted({int(h) for h in per_horizon} | {args.horizon}),
            per_horizon=per_horizon,
            governance_verdict=getattr(args, "governance_verdict", "backlog"),
            simulated=bool(getattr(args, "simulated", False)),
        )
        written = emit_joint_validation_envelopes(
            report, stage=args.stage, evidence_dir=evidence_dir
        )
    else:
        report = build_model_validation_report(
            model_id=args.model_id,
            manifest_fingerprint=args.manifest_fingerprint,
            symbol=args.symbol,
            horizon=args.horizon,
            oos_ic_mean=getattr(args, "oos_ic_mean", None),
            oos_ic_ir=getattr(args, "oos_ic_ir", None),
            walk_forward_passed=bool(getattr(args, "walk_forward_passed", False)) or None,
            stability=getattr(args, "stability", None),
            decay=getattr(args, "decay", None),
            risk=risk,
            governance_verdict=getattr(args, "governance_verdict", "backlog"),
            simulated=bool(getattr(args, "simulated", False)),
        )
        written = emit_validation_envelopes(
            report, stage=args.stage, evidence_dir=evidence_dir
        )
    payload = {
        "report": report.to_dict(),
        "evidence_dir": str(evidence_dir),
        "written": written,
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))
    else:
        print(
            f"model-validation: {args.model_id} @ {args.stage} "
            f"oos_ic={report.oos_ic_mean} wf={report.walk_forward_passed}"
        )
        for name, fingerprint in written.items():
            print(f"  {name}.json -> {fingerprint}")
    return 0


def cmd_ensemble_snapshot(args) -> int:
    """Sprint 12: record an append-only ensemble governance snapshot."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.ensemble_governance import (
        EnsembleGovernanceRegistry,
        snapshot_from_weights,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    weights = json.loads(args.model_weights)
    manifests = json.loads(args.manifests) if getattr(args, "manifests", None) else {}
    promotion_registry = lifecycle_registry = None
    target_stage = getattr(args, "target_stage", "") or ""
    if target_stage:
        from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
        from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

        promo_path = data_dir / "promotion" / "promotion_registry.db"
        lifecycle_path = data_dir / "model_governance" / "model_lifecycle.db"
        if promo_path.exists():
            promotion_registry = PromotionRegistry(promo_path)
        if lifecycle_path.exists():
            lifecycle_registry = ModelLifecycleRegistry(lifecycle_path)
    snapshot = snapshot_from_weights(
        weights,
        manifests=manifests,
        config_fingerprint=getattr(args, "config_fingerprint", ""),
        weights_source=getattr(args, "weights_source", "manual"),
        promotion_registry=promotion_registry,
        lifecycle_registry=lifecycle_registry,
        target_stage=target_stage,
    )
    registry = EnsembleGovernanceRegistry(
        data_dir / "model_governance" / "ensemble_registry.db"
    )
    recorded = registry.record_snapshot(snapshot)
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"ensemble-snapshot: v{recorded.version} "
            f"fingerprint={recorded.ensemble_fingerprint[:12]}"
        )
        for member in recorded.members:
            print(
                f"  {member.model_id} weight={member.weight} "
                f"role={member.role} mfp={member.manifest_fingerprint[:12]}"
            )
    return 0


def cmd_ensemble_status(args) -> int:
    """Sprint 12: read-only ensemble status (never writes the registry)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.ensemble_governance import (
        EnsembleGovernanceRegistry,
        select_champion,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "ensemble_registry.db"
    if not db_path.exists():
        payload = {
            "available": False,
            "count": 0,
            "latest": None,
            "champion": None,
            "reasons": ["no ensemble registry for profile"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("ensemble-status: no registry (read-only, nothing to show)")
        return 0
    registry = EnsembleGovernanceRegistry(db_path)
    history = registry.history()
    latest = registry.latest()
    champion = None
    if latest is not None and not latest.champion_rejected_reason:
        champion = select_champion(latest.members)
    payload = {
        "available": True,
        "count": len(history),
        "latest": latest.to_dict() if latest is not None else None,
        "champion": champion.to_dict() if champion is not None else None,
        "champion_rejected_reason": (
            latest.champion_rejected_reason if latest is not None else None
        ),
        "excluded_members": (
            list(latest.excluded_members) if latest is not None else []
        ),
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"ensemble-status: {len(history)} snapshot(s)")
        if champion is not None:
            print(f"  champion={champion.model_id} weight={champion.weight}")
    return 0


def cmd_model_hypothesis_link(args) -> int:
    """Sprint 13: record an append-only model <-> hypothesis linkage."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.model_hypothesis import (
        ModelHypothesisLinkRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    registry = ModelHypothesisLinkRegistry(
        data_dir / "model_governance" / "model_hypothesis_links.db"
    )
    link = registry.record_link(
        model_id=args.model_id,
        hypothesis_id=args.hypothesis_id,
        source=getattr(args, "source", ""),
        expected_direction=getattr(args, "expected_direction", ""),
        effective_regime=getattr(args, "effective_regime", ""),
        symbol=getattr(args, "symbol", "BTC/USDT"),
    )
    if getattr(args, "json", False):
        print(json.dumps(link.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"model-hypothesis-link: {link.model_id} -> {link.hypothesis_id} "
            f"fp={link.link_fingerprint[:12]}"
        )
    return 0


def cmd_model_hypothesis_links(args) -> int:
    """Sprint 13: read-only hypothesis linkage history (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.model_hypothesis import (
        ModelHypothesisLinkRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "model_hypothesis_links.db"
    if not db_path.exists():
        payload = {
            "model_id": args.model_id,
            "count": 0,
            "history": [],
            "latest": None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"model-hypothesis-links: 0 link(s) for {args.model_id}")
        return 0
    registry = ModelHypothesisLinkRegistry(db_path)
    history = registry.history(args.model_id)
    latest = registry.latest(args.model_id)
    payload = {
        "model_id": args.model_id,
        "count": len(history),
        "history": [h.to_dict() for h in history],
        "latest": latest.to_dict() if latest is not None else None,
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"model-hypothesis-links: {len(history)} link(s) for {args.model_id}")
        for link in history:
            print(
                f"  {link.linked_at} {link.model_id} -> {link.hypothesis_id} "
                f"regime={link.effective_regime}"
            )
    return 0


def cmd_model_lifecycle(args) -> int:
    """Sprint 15: human-driven model lifecycle events (init/suspend/status)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.lifecycle import (
        EVENT_DEMOTED,
        EVENT_KILLED,
        EVENT_SUSPENDED,
        ModelLifecycleRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "model_lifecycle.db"
    action = args.action
    if action == "status":
        if not db_path.exists():
            payload = {
                "model_id": args.model_id,
                "available": False,
                "state": "unknown",
                "count": 0,
                "history": [],
                "reasons": ["lifecycle registry not initialized (run init)"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"model-lifecycle status: not initialized for {args.model_id}")
            return 0
        registry = ModelLifecycleRegistry(db_path)
        history = registry.history(args.model_id)
        payload = {
            "model_id": args.model_id,
            "available": True,
            "state": registry.effective_state(args.model_id),
            "count": len(history),
            "history": [e.to_dict() for e in history],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"model-lifecycle status: {args.model_id} -> "
                f"{payload['state']} ({len(history)} event(s))"
            )
        return 0

    registry = ModelLifecycleRegistry(db_path)
    if action == "init":
        event = registry.init(operator=getattr(args, "operator", "ops"))
    elif action == "suspend":
        if not args.model_id:
            print("model-lifecycle suspend requires --model-id")
            return 1
        event = registry.record_event(
            args.model_id,
            EVENT_SUSPENDED,
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
        )
    elif action == "revalidate":
        if not args.model_id:
            print("model-lifecycle revalidate requires --model-id")
            return 1
        event = registry.record_event(
            args.model_id,
            "REVALIDATED",
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
        )
    elif action == "demote":
        if not args.model_id or not args.to_stage:
            print("model-lifecycle demote requires --model-id and --to-stage")
            return 1
        event = registry.record_event(
            args.model_id,
            EVENT_DEMOTED,
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
            to_stage=args.to_stage,
        )
    elif action == "kill":
        if not args.model_id:
            print("model-lifecycle kill requires --model-id")
            return 1
        if getattr(args, "confirm", "") != "KILL_MODEL":
            print("model-lifecycle kill requires --confirm KILL_MODEL")
            return 1
        event = registry.record_event(
            args.model_id,
            EVENT_KILLED,
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
        )
    elif action == "check":
        if not db_path.exists():
            payload = {
                "model_id": args.model_id,
                "available": False,
                "state": "unknown",
                "is_killed": False,
                "demoted_to": None,
                "reasons": ["lifecycle registry not initialized (run init)"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"model-lifecycle check: not initialized for {args.model_id}")
            return 0
        registry = ModelLifecycleRegistry(db_path)
        demotion = registry.latest_demotion(args.model_id)
        payload = {
            "model_id": args.model_id,
            "available": True,
            "state": registry.effective_state(args.model_id),
            "is_killed": registry.is_killed(args.model_id),
            "demoted_to": demotion.to_stage if demotion is not None else None,
            "history_count": len(registry.history(args.model_id)),
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"model-lifecycle check: {args.model_id} state={payload['state']} "
                f"killed={payload['is_killed']} demoted_to={payload['demoted_to']}"
            )
        return 0
    else:
        print(f"unknown lifecycle action: {action}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(event.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"model-lifecycle {action}: {event.model_id} "
            f"receipt={event.receipt_hash[:12]}"
        )
    return 0


def cmd_model_health_check(args) -> int:
    """Sprint 15: read-only advisory model health (never suspends/writes)."""

    import json

    from sigforge.layer2_forecast.lifecycle import evaluate_model_health

    check = evaluate_model_health(
        decay=getattr(args, "decay", None),
        oos_ic_mean=getattr(args, "oos_ic_mean", None),
        walk_forward_passed=(
            True if getattr(args, "walk_forward_passed", False) else None
        ),
        risk_breach=bool(getattr(args, "risk_breach", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(check.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"model-health-check: healthy={check.healthy} "
            f"suspend_recommended={check.suspend_recommended}"
        )
        for reason in check.reasons:
            print(f"  - {reason}")
    return 0


def cmd_audit_reconcile(args) -> int:
    """Sprint 19: read-only runtime audit reconciliation (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.reconciliation import reconcile_runtime_audit

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    report = reconcile_runtime_audit(data_dir)
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"audit-reconcile: ok={report.ok}")
        for finding in report.findings:
            print(f"  [{finding.severity}] {finding.code}: {finding.detail}")
    return 0 if report.ok else 1


def cmd_ensemble_trace(args) -> int:
    """Sprint 20: record/read forecast-ensemble traces (ops-triggered)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.admission_receipt import AdmissionReceiptRegistry
    from sigforge.layer2_forecast.ensemble_governance import EnsembleGovernanceRegistry
    from sigforge.layer2_forecast.ensemble_trace import (
        ForecastEnsembleTraceRegistry,
        build_forecast_ensemble_trace,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    trace_db = data_dir / "model_governance" / "ensemble_trace.db"
    if args.action == "status":
        if not trace_db.exists():
            payload = {
                "trace_id": args.trace_id,
                "available": False,
                "reasons": ["no ensemble trace registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"ensemble-trace status: no trace for {args.trace_id}")
            return 0
        registry = ForecastEnsembleTraceRegistry(trace_db)
        history = registry.history(args.trace_id)
        latest = history[-1] if history else None
        payload = {
            "trace_id": args.trace_id,
            "available": True,
            "count": len(history),
            "latest": latest.to_dict() if latest is not None else None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"ensemble-trace status: {args.trace_id} "
                f"({len(history)} record(s))"
            )
        return 0

    # record: read snapshot + receipts (read-only), then write the trace
    ensemble_registry = EnsembleGovernanceRegistry(
        data_dir / "model_governance" / "ensemble_registry.db"
    )
    receipt_registry = AdmissionReceiptRegistry(
        data_dir / "model_governance" / "admission_receipts.db"
    )
    latest_snapshot = ensemble_registry.latest()
    receipts_by_model: dict[str, Any] = {}
    for receipt in receipt_registry.history():
        if receipt.allowed:
            receipts_by_model.setdefault(receipt.model_id, receipt)
    model_ensemble = (
        json.loads(args.model_ensemble) if args.model_ensemble else {}
    )
    trace = build_forecast_ensemble_trace(
        trace_id=args.trace_id,
        symbol=args.symbol,
        horizon=args.horizon,
        model_ensemble=model_ensemble,
        ensemble_latest=latest_snapshot,
        receipts_by_model=receipts_by_model,
    )
    registry = ForecastEnsembleTraceRegistry(trace_db)
    registry.record(trace)
    if getattr(args, "json", False):
        print(json.dumps(trace.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"ensemble-trace record: {trace.trace_id} reconciled={trace.reconciled}"
        )
    return 0


def cmd_model_revalidation_status(args) -> int:
    """Sprint 21: read-only revalidation status (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.lifecycle import (
        ModelLifecycleRegistry,
        evaluate_model_health,
    )
    from sigforge.layer2_forecast.revalidation import build_revalidation_status

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "model_lifecycle.db"
    if not db_path.exists():
        payload = {
            "model_id": args.model_id,
            "available": False,
            "reasons": ["lifecycle registry not initialized (run init)"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"model-revalidation-status: not initialized for {args.model_id}")
        return 0
    lifecycle = ModelLifecycleRegistry(db_path)
    health = evaluate_model_health(
        decay=getattr(args, "decay", None),
        oos_ic_mean=getattr(args, "oos_ic_mean", None),
        walk_forward_passed=(
            True if getattr(args, "walk_forward_passed", False) else None
        ),
        risk_breach=bool(getattr(args, "risk_breach", False)),
    )
    status = build_revalidation_status(
        model_id=args.model_id,
        lifecycle_registry=lifecycle,
        health_check=health,
        max_interval_days=getattr(args, "max_interval_days", 30),
    )
    payload = {"available": True, **status.to_dict()}
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"model-revalidation-status: {args.model_id} state={payload['state']} "
            f"due={payload['revalidation_due']} "
            f"suspend_recommended={payload['recommend_suspend']}"
        )
        for reason in payload["reasons"]:
            print(f"  - {reason}")
    return 0


def cmd_online_learning(args) -> int:
    """Sprint 22: online learning governance (policy/tick/proposal/status)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.online_governance import (
        OnlineLearningGovernanceRegistry,
        build_online_governance_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    registry = OnlineLearningGovernanceRegistry(
        data_dir / "model_governance" / "online_learning.db"
    )
    action = args.action
    if action == "status":
        status = build_online_governance_status(registry)
        if getattr(args, "json", False):
            print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(
                f"online-learning status: guarded={status.guarded} "
                f"ticks={status.tick_count} proposals={status.proposal_count}"
            )
        return 0
    if action == "policy":
        policy = registry.register_policy(
            enabled=str(getattr(args, "enabled", "false")).lower() == "true",
            mode=getattr(args, "mode", "dry_run"),
            scope=getattr(args, "scope", ""),
            config_fingerprint=getattr(args, "config_fingerprint", ""),
            operator=getattr(args, "operator", "ops"),
        )
        event = policy.to_dict()
    elif action == "tick":
        model_ids = [
            m.strip() for m in str(getattr(args, "model_ids", "")).split(",") if m.strip()
        ]
        decay = json.loads(args.decay_json) if getattr(args, "decay_json", None) else {}
        tick = registry.record_tick(
            model_ids=model_ids,
            decay_metrics=decay,
            operator=getattr(args, "operator", "ops"),
        )
        event = tick.to_dict()
    elif action == "proposal":
        if getattr(args, "status", ""):
            resolution = registry.resolve_proposal(
                args.proposal_id,
                status=args.status,
                operator=getattr(args, "operator", "ops"),
            )
            event = resolution.to_dict()
        else:
            proposal = registry.submit_proposal(
                model_id=args.model_id,
                patch_fingerprint=getattr(args, "patch_fingerprint", ""),
                operator=getattr(args, "operator", "ops"),
            )
            event = proposal.to_dict()
    else:
        print(f"unknown online-learning action: {action}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(event, ensure_ascii=False, indent=2))
    else:
        print(
            f"online-learning {action}: "
            f"{event.get('tick_id') or event.get('policy_id') or event.get('proposal_id') or ''}"
        )
    return 0


def cmd_portfolio_snapshot(args) -> int:
    """Sprint 23: record an append-only multi-asset portfolio snapshot."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.lifecycle import ModelLifecycleRegistry
    from sigforge.layer7_evolution.portfolio_governance import (
        MultiAssetPortfolioRegistry,
        build_portfolio_snapshot,
    )
    from sigforge.layer7_evolution.promotion.registry import PromotionRegistry

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    promo_path = data_dir / "promotion" / "promotion_registry.db"
    lifecycle_path = data_dir / "model_governance" / "model_lifecycle.db"
    promotion_registry = PromotionRegistry(promo_path) if promo_path.exists() else None
    lifecycle_registry = (
        ModelLifecycleRegistry(lifecycle_path) if lifecycle_path.exists() else None
    )
    snapshot = build_portfolio_snapshot(
        universe=json.loads(args.universe),
        membership=json.loads(args.membership),
        allocation=json.loads(args.allocation),
        correlation_evidence=(
            json.loads(args.correlation_json)
            if getattr(args, "correlation_json", None)
            else {}
        ),
        target_stage=args.target_stage,
        config_fingerprint=getattr(args, "config_fingerprint", ""),
        promotion_registry=promotion_registry,
        lifecycle_registry=lifecycle_registry,
    )
    registry = MultiAssetPortfolioRegistry(
        data_dir / "model_governance" / "portfolio.db"
    )
    recorded = registry.record_snapshot(snapshot)
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"portfolio-snapshot: v{recorded.version} "
            f"universe={len(recorded.universe)} "
            f"excluded={len(recorded.excluded_members)}"
        )
    return 0


def cmd_portfolio_status(args) -> int:
    """Sprint 23: read-only portfolio status (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.portfolio_governance import (
        MultiAssetPortfolioRegistry,
        build_portfolio_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "portfolio.db"
    if not db_path.exists():
        payload = {
            "available": False,
            "latest": None,
            "count": 0,
            "reasons": ["no portfolio registry for profile"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("portfolio-status: no registry (read-only)")
        return 0
    status = build_portfolio_status(MultiAssetPortfolioRegistry(db_path))
    if getattr(args, "json", False):
        print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
    else:
        latest = status.latest
        print(
            f"portfolio-status: {status.count} snapshot(s) "
            f"latest=v{latest.version if latest else '-'}"
        )
    return 0


def cmd_regime_model(args) -> int:
    """Sprint 24: regime/HMM detector register/status."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.regime_governance import (
        RegimeModelRegistry,
        build_regime_governance_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "regime_models.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "available": False,
                "latest_available": False,
                "latest": None,
                "evidence_count": 0,
                "reasons": ["no regime registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("regime-model status: no registry (read-only)")
            return 0
        status = build_regime_governance_status(RegimeModelRegistry(db_path))
        if getattr(args, "json", False):
            print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(
                f"regime-model status: latest_available={status.latest_available}"
            )
        return 0
    registry = RegimeModelRegistry(db_path)
    detector = registry.register(
        engine_type=args.engine_type,
        params_fingerprint=getattr(args, "params_fingerprint", ""),
        trained_on=getattr(args, "trained_on", ""),
        registered_by=getattr(args, "operator", "ops"),
    )
    if getattr(args, "json", False):
        print(json.dumps(detector.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"regime-model register: v{detector.version} "
            f"engine={detector.engine_type}"
        )
    return 0


def cmd_regime_evidence(args) -> int:
    """Sprint 24: emit regime evidence envelope (advisory, scope=system)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.regime_governance import (
        RegimeEvidenceReport,
        RegimeModelRegistry,
        emit_regime_evidence_envelope,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    evidence_dir = Path(
        getattr(args, "evidence_dir", None) or (data_dir / "promotion" / "evidence")
    )
    registry = RegimeModelRegistry(
        data_dir / "model_governance" / "regime_models.db"
    )
    detector = next(
        (d for d in registry.history() if d.version == args.detector_version),
        None,
    )
    if detector is None:
        print(f"regime-evidence: detector v{args.detector_version} not found")
        return 1
    report = RegimeEvidenceReport(
        detector_version=args.detector_version,
        engine_type=detector.engine_type,
        dominant_regime=args.dominant,
        confidence=args.confidence,
        regime_probability=json.loads(args.probabilities_json),
        transition_matrix_fingerprint=getattr(
            args, "transition_matrix_fingerprint", None
        ),
        simulated=bool(getattr(args, "simulated", False)),
    )
    fingerprint = emit_regime_evidence_envelope(
        report, evidence_dir=evidence_dir
    )
    registry.record_evidence(args.detector_version, fingerprint)
    payload = {"fingerprint": fingerprint, "report": report.to_dict()}
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"regime-evidence emit: detector v{args.detector_version} "
            f"fingerprint={fingerprint[:12]}"
        )
    return 0


def cmd_regime_status(args) -> int:
    """Sprint 24: read-only regime governance status (never writes)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.regime_governance import (
        RegimeModelRegistry,
        build_regime_governance_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "regime_models.db"
    if not db_path.exists():
        payload = {
            "available": False,
            "latest_available": False,
            "latest": None,
            "evidence_count": 0,
            "reasons": ["no regime registry for profile"],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("regime-status: no registry (read-only)")
        return 0
    status = build_regime_governance_status(RegimeModelRegistry(db_path))
    if getattr(args, "json", False):
        print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"regime-status: latest_available={status.latest_available}")
    return 0


def cmd_alpha_closure(args) -> int:
    """Sprint 25: alpha research lifecycle closure register/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.closure import (
        AlphaClosureRegistry,
        build_alpha_closure,
        build_alpha_closure_status,
    )
    from sigforge.layer7_evolution.alpha.model_hypothesis import (
        ModelHypothesisLinkRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_closure.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "hypothesis_id": args.hypothesis_id,
                "count": 0,
                "latest": None,
                "reasons": ["no alpha closure registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(
                    f"alpha-closure status: no registry for {args.hypothesis_id}"
                )
            return 0
        status = build_alpha_closure_status(
            AlphaClosureRegistry(db_path), args.hypothesis_id
        )
        if getattr(args, "json", False):
            print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(
                f"alpha-closure status: {args.hypothesis_id} "
                f"({status.count} closure(s))"
            )
        return 0
    registry = AlphaClosureRegistry(db_path)
    link_registry = ModelHypothesisLinkRegistry(
        data_dir / "model_governance" / "model_hypothesis_links.db"
    )
    closure = build_alpha_closure(
        hypothesis_id=args.hypothesis_id,
        model_id=getattr(args, "model_id", ""),
        validation_envelopes=(
            json.loads(args.validation_envelopes)
            if getattr(args, "validation_envelopes", None)
            else {}
        ),
        promotion_stage=getattr(args, "promotion_stage", ""),
        promotion_receipt=getattr(args, "promotion_receipt", ""),
        research_evidence_fp=getattr(args, "research_evidence_fp", ""),
        registered_by=getattr(args, "operator", "ops"),
    )
    try:
        recorded = registry.record_closure(
            closure=closure, link_registry=link_registry
        )
    except ValueError as exc:
        print(f"alpha-closure register FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-closure register: {recorded.hypothesis_id} "
            f"closure={recorded.closure_id}"
        )
    return 0


def cmd_alpha_generation(args) -> int:
    """Sprint 26: alpha signal generation governance run/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.generation import (
        AlphaGenerationRegistry,
        build_alpha_generation_run,
        build_alpha_generation_status,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_generation.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "available": False,
                "count": 0,
                "latest": None,
                "reasons": ["no alpha generation registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("alpha-generation status: no registry (read-only)")
            return 0
        status = build_alpha_generation_status(AlphaGenerationRegistry(db_path))
        if getattr(args, "json", False):
            print(json.dumps(status.to_dict(), ensure_ascii=False, indent=2))
        else:
            print(f"alpha-generation status: {status.count} run(s)")
        return 0
    registry = AlphaGenerationRegistry(db_path)
    factor_ids = [
        f.strip()
        for f in str(getattr(args, "factor_ids", "")).split(",")
        if f.strip()
    ]
    drafts = (
        json.loads(args.drafts_json)
        if getattr(args, "drafts_json", None)
        else []
    )
    provenance = {
        "bars": getattr(args, "bars", 0),
        "first_ts": getattr(args, "first_ts", ""),
        "last_ts": getattr(args, "last_ts", ""),
    }
    run = build_alpha_generation_run(
        generator=getattr(args, "generator", ""),
        config_fingerprint=getattr(args, "config_fingerprint", ""),
        symbol=getattr(args, "symbol", ""),
        horizon=getattr(args, "horizon", 0),
        factor_ids=factor_ids,
        signal_count=getattr(args, "signal_count", 0),
        drafts=drafts,
        data_provenance=provenance,
        registered_by=getattr(args, "operator", "ops"),
    )
    try:
        recorded = registry.record_run(run=run)
    except ValueError as exc:
        print(f"alpha-generation run FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-generation run: {recorded.run_id} "
            f"generator={recorded.generator} signals={recorded.signal_count}"
        )
    return 0


def cmd_factor_closure(args) -> int:
    """Sprint 27: factor -> hypothesis -> signal closure register/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.factor_closure import (
        FactorHypothesisSignalClosureRegistry,
        build_factor_hypothesis_closure,
    )
    from sigforge.layer7_evolution.alpha.hypothesis_registry import (
        HypothesisRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "factor_closure.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "hypothesis_id": args.hypothesis_id,
                "count": 0,
                "latest": None,
                "reasons": ["no factor closure registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(
                    f"factor-closure status: no registry for {args.hypothesis_id}"
                )
            return 0
        registry = FactorHypothesisSignalClosureRegistry(db_path)
        history = registry.history(args.hypothesis_id)
        latest = history[-1] if history else None
        payload = {
            "hypothesis_id": args.hypothesis_id,
            "count": len(history),
            "latest": latest.to_dict() if latest is not None else None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"factor-closure status: {args.hypothesis_id} "
                f"({len(history)} closure(s))"
            )
        return 0
    registry = FactorHypothesisSignalClosureRegistry(db_path)
    hypothesis_registry = HypothesisRegistry()
    closure = build_factor_hypothesis_closure(
        factor_id=getattr(args, "factor_id", ""),
        ic_envelope_fp=getattr(args, "ic_envelope_fp", ""),
        hypothesis_id=args.hypothesis_id,
        signal_spec=getattr(args, "signal_spec", ""),
        model_id=getattr(args, "model_id", ""),
        registered_by=getattr(args, "operator", "ops"),
    )
    try:
        recorded = registry.record_closure(
            closure=closure,
            hypothesis_exists=lambda hid: hypothesis_registry.get(hid) is not None,
        )
    except ValueError as exc:
        print(f"factor-closure register FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"factor-closure register: {recorded.factor_id} -> "
            f"{recorded.hypothesis_id} closure={recorded.closure_id}"
        )
    return 0


def cmd_orderbook_evidence(args) -> int:
    """Sprint 28: realtime orderbook alpha evidence (read-only + envelope emit)."""

    import json

    from pathlib import Path

    from sigforge.layer2_forecast.realtime_alpha_evidence import (
        emit_realtime_alpha_evidence,
        realtime_orderbook_evidence,
    )

    store_path = Path(getattr(args, "store_path", "") or "")
    evidence_dir = Path(
        getattr(args, "evidence_dir", None)
        or (Path(getattr(args, "data_dir", "data/soak_testnet_v2")) / "promotion" / "evidence")
    )
    factor_ids = [
        f.strip()
        for f in str(getattr(args, "factor_ids", "")).split(",")
        if f.strip()
    ]
    if not store_path.exists():
        payload = {
            "no_data": True,
            "reasons": ["store path missing (fail-closed)"],
            "ic_mean": {},
            "oos_ic_mean": {},
            "factor_ids": factor_ids,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("orderbook-evidence realtime: NO_DATA (store missing)")
        return 1
    from sigforge.layer2_factor.store import FactorPanelStore

    store = FactorPanelStore(store_path)
    evidence = realtime_orderbook_evidence(
        store,
        factor_ids=factor_ids,
        exchange=getattr(args, "exchange", "binance_futures"),
        horizon=getattr(args, "horizon", "1m"),
        window_days=getattr(args, "window_days", 30),
    )
    fingerprint = None
    if not evidence.no_data:
        fingerprint = emit_realtime_alpha_evidence(
            evidence, evidence_dir=evidence_dir
        )
    payload = evidence.to_dict()
    payload["envelope_fingerprint"] = fingerprint
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"orderbook-evidence realtime: no_data={evidence.no_data} "
            f"windows={evidence.sample_windows}"
        )
    return 0 if not evidence.no_data else 1


def cmd_alpha_produce(args) -> int:
    """Production alpha signal: real factor panel -> signal -> S26/S28/S27."""

    import json

    from pathlib import Path

    from sigforge.layer2_factor.store import FactorPanelStore
    from sigforge.layer7_evolution.alpha.factor_closure import (
        FactorHypothesisSignalClosureRegistry,
    )
    from sigforge.layer7_evolution.alpha.generation import AlphaGenerationRegistry
    from sigforge.layer7_evolution.alpha.lifecycle import LifecycleLedger
    from sigforge.layer7_evolution.alpha.signal_production import (
        ProductionSignalProducer,
        maybe_record_closure,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    store_path = Path(getattr(args, "store_path", "") or (data_dir / "factor_panel.db"))
    if not store_path.exists():
        payload = {
            "signal": None,
            "reasons": ["factor panel store missing (fail-closed)"],
            "generation_run_id": None,
            "evidence_fingerprint": None,
            "closure_id": None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("alpha-produce: NO_DATA (factor panel store missing)")
        return 1

    from sigforge.layer2_forecast.realtime_alpha_evidence import (
        emit_realtime_alpha_evidence,
        realtime_orderbook_evidence,
    )

    store = FactorPanelStore(store_path)
    generation_registry = AlphaGenerationRegistry(
        data_dir / "model_governance" / "alpha_generation.db"
    )
    closure_registry = FactorHypothesisSignalClosureRegistry(
        data_dir / "model_governance" / "factor_closure.db"
    )
    hypothesis_db = Path(
        getattr(args, "hypothesis_db", "")
        or (data_dir / "model_governance" / "hypotheses.db")
    )

    def hypothesis_exists(hypothesis_id: str) -> bool:
        if not hypothesis_db.exists():
            return False
        try:
            from sigforge.layer7_evolution.alpha.hypothesis_registry import (
                restore_from_ledger,
            )

            restored = restore_from_ledger(LifecycleLedger(hypothesis_db))
            return restored.get(hypothesis_id) is not None
        except Exception:  # noqa: BLE001 - fail-closed on ledger errors
            return False

    producer = ProductionSignalProducer(
        factor_store=store,
        generation_registry=generation_registry,
        closure_registry=closure_registry,
        hypothesis_id=getattr(args, "hypothesis_id", "ob_alpha_v1"),
        hypothesis_exists=hypothesis_exists,
    )
    result = producer.produce(
        symbol=getattr(args, "symbol", ""),
        horizon=getattr(args, "horizon", 12),
        exchange=getattr(args, "exchange", "binance_futures"),
        config_fingerprint=getattr(args, "config_fingerprint", ""),
        model_id=getattr(args, "model_id", ""),
        operator=getattr(args, "operator", "ops"),
    )
    if result.signal is None:
        payload = {
            "signal": None,
            "reasons": list(result.reasons),
            "generation_run_id": None,
            "evidence_fingerprint": None,
            "closure_id": None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("alpha-produce: FAIL-CLOSED " + "; ".join(result.reasons))
        return 1

    evidence = realtime_orderbook_evidence(
        store,
        factor_ids=result.signal.factor_ids,
        exchange=getattr(args, "exchange", "binance_futures"),
        horizon=str(result.signal.horizon),
        window_days=getattr(args, "window_days", 7),
        min_windows=getattr(args, "min_windows", 10),
    )
    evidence_fingerprint = None
    closure = None
    if not evidence.no_data:
        evidence_dir = Path(
            getattr(args, "evidence_dir", "")
            or (data_dir / "promotion" / "evidence")
        )
        evidence_fingerprint = emit_realtime_alpha_evidence(
            evidence,
            evidence_dir=evidence_dir,
        )
        try:
            closure = maybe_record_closure(
                closure_registry,
                result.signal,
                ic_envelope_fp=evidence_fingerprint,
                hypothesis_exists=hypothesis_exists,
                operator=getattr(args, "operator", "ops"),
            )
        except ValueError as exc:
            print(f"alpha-produce: closure skipped: {exc}")

    run = result.generation_run
    payload = {
        "signal": result.signal.to_dict(),
        "generation_run_id": run.run_id if run is not None else None,
        "generation_receipt_hash": run.receipt_hash if run is not None else None,
        "evidence": evidence.to_dict(),
        "evidence_fingerprint": evidence_fingerprint,
        "closure_id": closure.closure_id if closure is not None else None,
        "closure_fingerprint": (
            closure.closure_fingerprint if closure is not None else None
        ),
        "reasons": [],
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-produce: alpha_ref={result.signal.alpha_ref} "
            f"run={run.run_id if run else '-'} "
            f"evidence={evidence_fingerprint or 'NO_DATA'} "
            f"closure={closure.closure_id if closure else '-'}"
        )
    return 0


def cmd_alpha_authority_readiness(args) -> int:
    """Wave K Phase 5: read-only authority readiness gate (never auto-enables)."""

    import json

    from sigforge.layer7_evolution.alpha.readiness_authority import (
        evaluate_authority_readiness,
    )

    report = evaluate_authority_readiness(
        state_machine_complete=True,
        resolver_gating_ok=True,
        gate_consumer_ok=True,
        audit_binding_ok=True,
        comparison_ok=True,
        fail_closed_ok=True,
        default_path_zero_change=True,
        frozen_zone_zero_diff=True,
        canonical_hygiene_ok=True,
        expected_edge_bps=getattr(args, "edge_bps", None),
        edge_provenance=getattr(args, "edge_source", "none"),
        human_approved=bool(getattr(args, "approved", False)),
        integration_mode=getattr(args, "integration_mode", "audit_only"),
    )
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-authority-readiness: technically={report.technically_ready} "
            f"evidence={report.evidence_ready} "
            f"operational={report.operationally_ready} "
            f"production_enablement={report.production_enablement_ready}"
        )
        for reason in report.reasons:
            print(f"  - {reason}")
    return 0 if report.production_enablement_ready else 1


def cmd_alpha_learning_triggers(args) -> int:
    """Wave L Phase 3: advisory learning-loop driver + H4 status view."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.learning_driver import (
        LearningLoopDriverConfig,
        h4_action_hint,
        run_learning_loop_driver,
    )
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    registry_db = data_dir / "model_governance" / "alpha_registry.db"
    registry = None
    if registry_db.exists():
        from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
            AlphaLifecycleRegistry,
        )

        registry = AlphaLifecycleRegistry(registry_db)

    action = getattr(args, "action", "run")
    if action == "status":
        records: list[dict] = []
        for row in eval_ledger.by_kind("alpha_learning_trigger"):
            payload = dict(row.get("payload") or {})
            kind = str(payload.get("kind", ""))
            alpha_ref = str(payload.get("alpha_ref", ""))
            advisory = bool(payload.get("advisory_only", True))
            marker = (
                "HUMAN ACTION REQUIRED"
                if advisory
                else "informational"
            )
            records.append(
                {
                    "id": row.get("id"),
                    "created_at": row.get("created_at"),
                    "kind": kind,
                    "alpha_ref": alpha_ref,
                    "advisory_only": advisory,
                    "marker": marker,
                    "hint": h4_action_hint(kind, alpha_ref=alpha_ref or "<alpha_ref>"),
                }
            )
        payload_out = {
            "human_action_required": True,
            "count": len(records),
            "records": records,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload_out, ensure_ascii=False, indent=2))
        else:
            print(
                f"alpha-learning-triggers status: {len(records)} advisory "
                f"record(s) - HUMAN ACTION REQUIRED"
            )
            for record in records:
                print(
                    f"  - [{record['marker']}] {record['alpha_ref']}: "
                    f"{record['kind']} -> {record['hint']}"
                )
        return 0

    # run: operator-invoked on-demand driver call (force; advisory-only).
    result = run_learning_loop_driver(
        eval_ledger=eval_ledger,
        dec_ledger=dec_ledger,
        registry=registry,
        config=LearningLoopDriverConfig(
            operator=getattr(args, "operator", "ops"),
        ),
        force=True,
    )
    if result.skipped:
        payload = {
            "skipped": True,
            "reason": result.reason,
            "triggers": [],
            "no_data": False,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"alpha-learning-triggers run: SKIPPED - {result.reason}")
        return 0
    report = result.report
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        kinds = [t.kind for t in report.triggers]
        print(
            f"alpha-learning-triggers: triggers={len(report.triggers)} "
            f"kinds={sorted(set(kinds))} trades={report.total_trades} "
            f"no_data={report.no_data}"
        )
        for trigger in report.triggers:
            print(
                f"  - {trigger.alpha_ref}: {trigger.kind} (advisory_only=True)"
            )
    return 0


def cmd_alpha_combination_readiness(args) -> int:
    """Wave M Phase 5: read-only combination readiness gate (never enables)."""

    import json

    from sigforge.layer7_evolution.alpha.combination_readiness import (
        evaluate_combination_readiness,
    )

    report = evaluate_combination_readiness(
        combination_core_ok=True,
        decision_context_ok=True,
        weight_wiring_ok=True,
        comparison_ok=True,
        evidence_present=(
            int(getattr(args, "multi_alpha_count", 0) or 0) > 0
        ),
        evidence_source=getattr(args, "evidence_source", "none"),
        multi_alpha_count=int(getattr(args, "multi_alpha_count", 0) or 0),
        human_approved=bool(getattr(args, "approved", False)),
        integration_mode=getattr(args, "integration_mode", "audit_only"),
    )
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-combination-readiness: technically={report.technically_ready} "
            f"evidence={report.evidence_ready} "
            f"operational={report.operationally_ready} "
            f"production_enablement={report.production_enablement_ready}"
        )
        for reason in report.reasons:
            print(f"  - {reason}")
    return 0 if report.production_enablement_ready else 1


def cmd_alpha_runtime_readiness(args) -> int:
    """Wave N P5: read-only shadow runtime enablement readiness (no enable)."""

    import json

    from sigforge.layer7_evolution.alpha.runtime_readiness import (
        evaluate_runtime_enablement_readiness,
    )

    report = evaluate_runtime_enablement_readiness(
        provider_ok=True,
        shadow_runtime_ok=True,
        outcome_closure_ok=True,
        learning_driver_ok=True,
        evidence_source=getattr(args, "evidence_source", "none"),
        production_outcomes=int(
            getattr(args, "production_outcomes", 0) or 0
        ),
        human_approved=bool(getattr(args, "approved", False)),
        profile_enabled=bool(getattr(args, "profile_enabled", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-runtime-readiness: technically={report.technically_ready} "
            f"evidence={report.evidence_ready} "
            f"operational={report.operationally_ready} "
            f"shadow_enablement={report.shadow_runtime_enablement_ready} "
            f"decision_authority={report.decision_authority_enabled}"
        )
        for reason in report.reasons:
            print(f"  - {reason}")
    return 0 if report.shadow_runtime_enablement_ready else 1


def cmd_multi_asset_signal(args) -> int:
    """Sprint 29: multi-asset signal snapshot/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.multi_asset_signal import (
        MultiAssetSignalRegistry,
        build_multi_asset_signal_snapshot,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "multi_asset_signal.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "available": False,
                "count": 0,
                "latest": None,
                "reasons": ["no multi-asset signal registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("multi-asset-signal status: no registry (read-only)")
            return 0
        registry = MultiAssetSignalRegistry(db_path)
        history = registry.history()
        latest = history[-1] if history else None
        payload = {
            "available": bool(history),
            "count": len(history),
            "latest": latest.to_dict() if latest is not None else None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(
                f"multi-asset-signal status: {len(history)} snapshot(s) "
                f"latest=v{latest.version if latest else '-'}"
            )
        return 0
    if not getattr(args, "universe", None) or not getattr(args, "per_symbol", None):
        print("multi-asset-signal snapshot requires --universe and --per-symbol")
        return 1
    registry = MultiAssetSignalRegistry(db_path)
    snapshot = build_multi_asset_signal_snapshot(
        universe=json.loads(args.universe),
        per_symbol=json.loads(args.per_symbol),
        cross_sectional_ic=(
            json.loads(args.cross_sectional_ic)
            if getattr(args, "cross_sectional_ic", None)
            else {}
        ),
        portfolio_version=getattr(args, "portfolio_version", None),
        config_fingerprint=getattr(args, "config_fingerprint", ""),
    )
    recorded = registry.record_snapshot(snapshot)
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"multi-asset-signal snapshot: v{recorded.version} "
            f"universe={len(recorded.universe)} "
            f"excluded={len(recorded.excluded_symbols)}"
        )
    return 0


def cmd_alpha_generation_closure(args) -> int:
    """Sprint 30: generation closure register/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.generation import AlphaGenerationRegistry
    from sigforge.layer7_evolution.alpha.generation_closure import (
        AlphaGenerationClosureRegistry,
        build_alpha_generation_closure,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_generation_closure.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "available": False,
                "count": 0,
                "latest": None,
                "reasons": ["no alpha generation closure registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("alpha-generation-closure status: no registry (read-only)")
            return 0
        registry = AlphaGenerationClosureRegistry(db_path)
        history = registry.history()
        latest = history[-1] if history else None
        payload = {
            "available": bool(history),
            "count": len(history),
            "latest": latest.to_dict() if latest is not None else None,
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"alpha-generation-closure status: {len(history)} closure(s)")
        return 0
    registry = AlphaGenerationClosureRegistry(db_path)
    generation_registry = AlphaGenerationRegistry(
        data_dir / "model_governance" / "alpha_generation.db"
    )
    run_ids = {run.run_id for run in generation_registry.history()}
    closure = build_alpha_generation_closure(
        generation_run_id=args.generation_run_id,
        validation_envelopes=(
            json.loads(args.validation_envelopes)
            if getattr(args, "validation_envelopes", None)
            else {}
        ),
        promotion_stage=getattr(args, "promotion_stage", ""),
        promotion_receipt=getattr(args, "promotion_receipt", ""),
        registered_by=getattr(args, "operator", "ops"),
    )
    try:
        recorded = registry.record_closure(
            closure=closure,
            generation_run_exists=lambda rid: rid in run_ids,
        )
    except ValueError as exc:
        print(f"alpha-generation-closure register FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(recorded.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-generation-closure register: {recorded.generation_run_id} "
            f"closure={recorded.closure_id}"
        )
    return 0


def cmd_online_learning_eligibility(args) -> int:
    """Sprint 30: read-only online-learning eligibility (never enables)."""

    import json

    from sigforge.layer7_evolution.alpha.generation_closure import (
        evaluate_online_learning_eligibility,
    )

    eligibility = evaluate_online_learning_eligibility(
        generation_closed=bool(getattr(args, "generation_closed", False)),
        scorecard_stable=bool(getattr(args, "scorecard_stable", False)),
        drift_monitored=bool(getattr(args, "drift_monitored", False)),
        model_versioning_exists=bool(getattr(args, "model_versioning", False)),
        policy_dry_run=bool(getattr(args, "policy_dry_run", False)),
    )
    if getattr(args, "json", False):
        print(json.dumps(eligibility.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"online-learning-eligibility: eligible={eligibility.eligible}"
        )
        for reason in eligibility.reasons:
            print(f"  - {reason}")
    return 0


def cmd_alpha_attribution(args) -> int:
    """Wave G-A: read-only alpha attribution via decision-ledger trace."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.attribution import (
        build_alpha_attribution,
    )
    from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver
    from sigforge.layer7_evolution.ledger import EvaluationLedger
    from sigforge.persistence.decision_ledger import DecisionLedger

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    eval_ledger = EvaluationLedger(data_dir / "sigforge_evaluation.db")
    dec_ledger = DecisionLedger(data_dir / "sigforge_decision_ledger.db")
    resolver = AlphaTraceResolver(
        events_provider=lambda cid: dec_ledger.get_chain(cid)
    )
    kinds = [
        k.strip()
        for k in str(getattr(args, "kinds", "live_alpha,paper_alpha")).split(",")
        if k.strip()
    ]
    records: list[dict] = []
    for kind in kinds:
        records.extend(eval_ledger.by_kind(kind))
    alpha_refs = None
    if getattr(args, "auto", False):
        registry_db = data_dir / "model_governance" / "alpha_registry.db"
        if not registry_db.exists():
            payload = {
                "available": False,
                "reasons": ["no alpha registry for profile (fail-closed)"],
                "total_trades": 0,
                "resolved_count": 0,
                "unmatched_trades": 0,
                "coverage_ratio": 0.0,
                "per_alpha": {},
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print("alpha-attribution --auto: NO_DATA (no alpha registry)")
            return 1
        from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
            AlphaLifecycleRegistry,
        )

        alpha_refs = AlphaLifecycleRegistry(registry_db).all_refs()
    report = build_alpha_attribution(
        records,
        alpha_refs=alpha_refs,
        alpha_ref_resolver=resolver.resolve,
    )
    if getattr(args, "json", False):
        print(json.dumps(report.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-attribution: total={report.total_trades} "
            f"resolved={report.resolved_count} "
            f"unmatched={report.unmatched_trades} "
            f"coverage={report.coverage_ratio}"
        )
    return 0


def cmd_alpha_readiness(args) -> int:
    """Wave G-A: read-only production alpha readiness (READY != ENABLED)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.generation_closure import (
        evaluate_online_learning_eligibility,
    )
    from sigforge.layer7_evolution.alpha.production_readiness import (
        assess_readiness_from_components,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    dec_db = data_dir / "sigforge_decision_ledger.db"
    eval_db = data_dir / "sigforge_evaluation.db"

    def bridge_ok() -> bool:
        from sigforge.layer7_evolution.alpha.runtime_bridge import (
            AlphaSignalRuntimeBridge,
        )

        return AlphaSignalRuntimeBridge() is not None

    def resolver_ok() -> bool:
        if not dec_db.exists():
            return False
        from sigforge.layer7_evolution.alpha.trace import AlphaTraceResolver
        from sigforge.persistence.decision_ledger import DecisionLedger

        ledger = DecisionLedger(dec_db)
        AlphaTraceResolver(events_provider=lambda cid: ledger.get_chain(cid))
        ledger.get_chain("__probe__")
        return True

    def attribution_ok() -> bool:
        if not eval_db.exists():
            return False
        from sigforge.layer7_evolution.ledger import EvaluationLedger

        EvaluationLedger(eval_db).count("live_alpha")
        return True

    def eligibility_ok() -> bool:
        return evaluate_online_learning_eligibility(
            generation_closed=bool(getattr(args, "generation_closed", False)),
            scorecard_stable=bool(getattr(args, "scorecard_stable", False)),
            drift_monitored=bool(getattr(args, "drift_monitored", False)),
            model_versioning_exists=bool(getattr(args, "model_versioning", False)),
            policy_dry_run=bool(getattr(args, "policy_dry_run", False)),
        ).eligible

    readiness = assess_readiness_from_components(
        bridge_probe=bridge_ok,
        trace_resolver_probe=resolver_ok,
        attribution_probe=attribution_ok,
        eligibility_probe=eligibility_ok,
    )
    if getattr(args, "json", False):
        print(json.dumps(readiness.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"alpha-readiness: ready={readiness.ready} enabled={readiness.enabled}")
        for reason in readiness.reasons:
            print(f"  - {reason}")
    return 0 if readiness.ready else 1


def cmd_alpha_registry(args) -> int:
    """Wave H1: alpha lifecycle registry register/status."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_registry.db"
    if args.action == "status":
        if not db_path.exists():
            payload = {
                "alpha_ref": args.alpha_ref,
                "available": False,
                "state": "unknown",
                "reasons": ["no alpha registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"alpha-registry status: no registry for {args.alpha_ref}")
            return 0
        status = AlphaLifecycleRegistry(db_path).status(args.alpha_ref)
        if getattr(args, "json", False):
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            print(
                f"alpha-registry status: {args.alpha_ref} -> "
                f"{status['state']} (available={status['available']})"
            )
        return 0
    registry = AlphaLifecycleRegistry(db_path)
    evidence = (
        json.loads(args.evidence)
        if getattr(args, "evidence", None)
        else {}
    )
    try:
        record = registry.register(
            alpha_ref=args.alpha_ref,
            hypothesis_id=getattr(args, "hypothesis_id", ""),
            model_id=getattr(args, "model_id", ""),
            source=getattr(args, "source", ""),
            evidence_fingerprints=evidence,
            generation_run_id=getattr(args, "generation_run_id", ""),
            closure_receipt=getattr(args, "closure_receipt", ""),
        )
    except ValueError as exc:
        print(f"alpha-registry register FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(record.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-registry register: {record.alpha_ref} "
            f"state={record.initial_state}"
        )
    return 0


def cmd_alpha_health(args) -> int:
    """Wave H2: read-only alpha health score."""

    import json

    from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
        build_alpha_health,
    )

    validation = (
        json.loads(args.validation_json)
        if getattr(args, "validation_json", None)
        else None
    )
    runtime = (
        json.loads(args.runtime_json)
        if getattr(args, "runtime_json", None)
        else None
    )
    health = build_alpha_health(
        alpha_ref=args.alpha_ref,
        validation=validation,
        runtime=runtime,
        decay=getattr(args, "decay", None),
    )
    if getattr(args, "json", False):
        print(json.dumps(health.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-health: {args.alpha_ref} state={health.state} "
            f"score={health.score}"
        )
    return 0


def cmd_alpha_decay(args) -> int:
    """Wave H3: read-only alpha decay assessment."""

    import json

    from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
        assess_alpha_decay,
    )

    assessment = assess_alpha_decay(
        alpha_ref=args.alpha_ref,
        decay=getattr(args, "decay", None),
        threshold=getattr(args, "threshold", 0.5),
        trend=getattr(args, "trend", None),
        health_state=getattr(args, "health_state", None),
    )
    if getattr(args, "json", False):
        print(json.dumps(assessment.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-decay: {args.alpha_ref} breach={assessment.breach} "
            f"suspend_recommended={assessment.recommend_suspend} "
            f"retire_recommended={assessment.recommend_retire}"
        )
    return 0


def cmd_alpha_lifecycle(args) -> int:
    """Wave H4: alpha promotion governance (human CLI)."""

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_registry.db"
    if args.action == "state":
        if not db_path.exists():
            payload = {
                "alpha_ref": args.alpha_ref,
                "available": False,
                "state": "unknown",
                "reasons": ["no alpha registry for profile"],
            }
            if getattr(args, "json", False):
                print(json.dumps(payload, ensure_ascii=False, indent=2))
            else:
                print(f"alpha-lifecycle state: no registry for {args.alpha_ref}")
            return 0
        status = AlphaLifecycleRegistry(db_path).status(args.alpha_ref)
        if getattr(args, "json", False):
            print(json.dumps(status, ensure_ascii=False, indent=2))
        else:
            print(
                f"alpha-lifecycle state: {args.alpha_ref} -> "
                f"{status['state']}"
            )
        return 0

    registry = AlphaLifecycleRegistry(db_path)
    from sigforge.layer7_evolution.alpha.lifecycle_governance.promotion import (
        AlphaPromotionGovernance,
    )

    gov = AlphaPromotionGovernance(registry)
    to_state = ""
    if args.action == "promote":
        to_state = getattr(args, "to", "")
        if to_state not in ("shadow", "live"):
            print("alpha-lifecycle promote requires --to shadow|live")
            return 1
    elif args.action == "suspend":
        to_state = "suspended"
    elif args.action == "retire":
        to_state = "retired"
        if getattr(args, "confirm", "") != "RETIRE_ALPHA":
            print("alpha-lifecycle retire requires --confirm RETIRE_ALPHA")
            return 1

    health = None
    if getattr(args, "health_json", None):
        from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
            build_alpha_health,
        )

        payload = json.loads(args.health_json)
        health = build_alpha_health(
            alpha_ref=args.alpha_ref,
            validation=payload.get("validation"),
            runtime=payload.get("runtime"),
            decay=payload.get("decay"),
        )
    decay_assessment = None
    if getattr(args, "decay_json", None):
        from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
            assess_alpha_decay,
        )

        payload = json.loads(args.decay_json)
        decay_assessment = assess_alpha_decay(
            alpha_ref=args.alpha_ref,
            decay=payload.get("decay"),
            threshold=payload.get("threshold", 0.5),
            trend=payload.get("trend"),
            health_state=payload.get("health_state"),
        )
    try:
        event = gov.transition(
            args.alpha_ref,
            to_state,
            reason=getattr(args, "reason", ""),
            operator=getattr(args, "operator", "ops"),
            human_approved=bool(getattr(args, "human_approve", False)),
            health=health,
            decay_assessment=decay_assessment,
        )
    except ValueError as exc:
        print(f"alpha-lifecycle {args.action} FAILED: {exc}")
        return 1
    if getattr(args, "json", False):
        print(json.dumps(event.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-lifecycle {args.action}: {args.alpha_ref} "
            f"{event.from_state} -> {event.to_state}"
        )
    return 0


def cmd_alpha_runtime_resolve(args) -> int:
    """Wave I P3: read-only alpha runtime resolver.

    Signals are supplied by the production chain via --signals-json; the
    resolver only filters candidates by governance eligibility. Never invents
    signals.
    """

    import json

    from pathlib import Path

    from sigforge.layer7_evolution.alpha.lifecycle_governance.decay import (
        assess_alpha_decay,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.health import (
        build_alpha_health,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.registry import (
        AlphaLifecycleRegistry,
    )
    from sigforge.layer7_evolution.alpha.lifecycle_governance.runtime_resolver import (
        AlphaRuntimeResolver,
    )
    from sigforge.layer7_evolution.alpha.runtime_bridge import AlphaSignalInput

    data_dir = Path(getattr(args, "data_dir", "data/soak_testnet_v2"))
    db_path = data_dir / "model_governance" / "alpha_registry.db"
    candidate_refs = [
        r.strip()
        for r in str(getattr(args, "candidate_refs", "")).split(",")
        if r.strip()
    ]
    signals = json.loads(args.signals_json)
    health_map = (
        json.loads(args.health_json) if getattr(args, "health_json", None) else {}
    )
    decay_map = (
        json.loads(args.decay_json) if getattr(args, "decay_json", None) else {}
    )
    if not db_path.exists():
        payload = {
            "symbol": args.symbol,
            "regime": getattr(args, "regime", ""),
            "mode": getattr(args, "mode", "live"),
            "eligible": [],
            "rejected": [
                {"alpha_ref": ref, "reasons": ["no alpha registry for profile"]}
                for ref in candidate_refs
            ],
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("alpha-runtime-resolve: no registry (fail-closed)")
        return 1
    registry = AlphaLifecycleRegistry(db_path)

    def signal_provider(alpha_ref: str):
        payload = signals.get(alpha_ref)
        if not payload:
            return None
        return AlphaSignalInput(**payload)

    def health_provider(alpha_ref: str):
        payload = health_map.get(alpha_ref)
        if not payload:
            return None
        return build_alpha_health(
            alpha_ref=alpha_ref,
            validation=payload.get("validation"),
            runtime=payload.get("runtime"),
            decay=payload.get("decay"),
        )

    def decay_provider(alpha_ref: str):
        payload = decay_map.get(alpha_ref)
        if not payload:
            return None
        return assess_alpha_decay(
            alpha_ref=alpha_ref,
            decay=payload.get("decay"),
            threshold=payload.get("threshold", 0.5),
            trend=payload.get("trend"),
            health_state=payload.get("health_state"),
        )

    resolver = AlphaRuntimeResolver(
        registry=registry,
        health_provider=health_provider,
        decay_provider=decay_provider,
        signal_provider=signal_provider,
    )
    resolved = resolver.resolve(
        candidate_refs,
        symbol=getattr(args, "symbol", "BTC/USDT"),
        regime=getattr(args, "regime", ""),
        mode=getattr(args, "mode", "live"),
    )
    if getattr(args, "json", False):
        print(json.dumps(resolved.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"alpha-runtime-resolve: {len(resolved.eligible)} eligible / "
            f"{len(resolved.rejected)} rejected"
        )
    return 0


def cmd_offline_sizing_train(args) -> int:
    from sigforge.application.factory import build_app
    from sigforge.layer7_evolution.rl.offline_sizing import (
        save_offline_sizing_policy,
        train_offline_sizing_policy,
    )

    app = build_app("paper", with_execution=False)
    if app.evaluation_ledger is None or app.settings is None:
        print("offline sizing requires evaluation ledger")
        return 1
    evo = app.settings.evolution
    policy = train_offline_sizing_policy(
        app.evaluation_ledger,
        min_samples=evo.offline_sizing_min_samples,
    )
    path = save_offline_sizing_policy(evo.offline_sizing_path, policy)
    if args.apply:
        print("note: set evolution.offline_sizing_enabled: true in config and restart serve")
    payload = {
        "path": str(path),
        "size_multiplier": policy.size_multiplier,
        "sharpe": policy.sharpe,
        "max_drawdown_pct": policy.max_drawdown_pct,
        "win_rate": policy.win_rate,
        "sample_n": policy.sample_n,
        "message": policy.message,
    }
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"offline-sizing saved to {path}")
        print(
            f"  multiplier={policy.size_multiplier:.3f} samples={policy.sample_n} "
            f"sharpe={policy.sharpe} max_dd_pct={policy.max_drawdown_pct}"
        )
        if policy.message:
            print(f"  {policy.message}")
    return 0 if policy.sample_n >= evo.offline_sizing_min_samples else 1


def print_secrets_block(secrets_report: dict) -> None:
    exists = secrets_report.get("env_file_exists")
    path = secrets_report.get("env_file_path", ".env")
    print(f"env_file={'found' if exists else 'missing'} path={path}")
    for row in secrets_report.get("secrets", []):
        status = row.get("status", "?")
        paid = row.get("paid", "")
        gate = row.get("config_gate")
        active = row.get("active")
        suffix = f" paid={paid}"
        if gate is not None:
            suffix += f" gate={gate} active={active}"
        if note := row.get("note"):
            suffix += f" ({note})"
        print(f"  {row['env_var']}: {status}{suffix}")
        print(f"    {row.get('purpose')}")
        print(f"    {row.get('website')}")
    if comp := secrets_report.get("composites"):
        print("composites:")
        for key, val in sorted(comp.items()):
            print(f"  {key}={val}")


def print_model_health_block(mh: dict) -> None:
    if reg := mh.get("forecast_registry"):
        missing = reg.get("missing") or []
        registered = reg.get("registered") or []
        print(f"L2 models registered={registered}")
        if missing:
            print(f"  missing/not-ready: {missing}")
            ml = reg.get("ml_direction") or {}
            if ml.get("enabled") and not ml.get("registered"):
                print(
                    f"  hint: ml-direction needs artifacts in {ml.get('artifact_dir')} "
                    "(run `sig-forge forecast-train BTC/USDT`)"
                )
    if runtime := mh.get("forecast_runtime"):
        for model_id, info in sorted(runtime.items()):
            status = info.get("status", "?")
            engine = info.get("engine", "")
            suffix = f" engine={engine}" if engine else ""
            if status == "fallback":
                err = info.get("load_error")
                if err:
                    suffix += f" load_error={err!r}"
            print(f"  L2 runtime {model_id}: {status}{suffix}")
    if fb := mh.get("forecast_fallback_models"):
        if fb:
            print(f"  L2 fallback active: {fb}")
    if dp := mh.get("data_providers"):
        for name, row in dp.items():
            print(f"  provider {name}: {row.get('status')}")
    if mem := mh.get("memory"):
        print(f"  memory backend={mem.get('backend')} embedding={mem.get('mode')}")
        if mem.get("model"):
            print(f"  embedding_model={mem.get('model')}")
        if mem.get("warning"):
            print(f"  memory warning: {mem['warning']}")
    if ep := mh.get("embedding_probe"):
        status = ep.get("status", "?")
        extra = ""
        if ep.get("dim"):
            extra = f" dim={ep['dim']} sample={ep.get('sample')}"
        if ep.get("error"):
            extra = f" error={ep['error']!r}"
        print(f"  embedding_probe: {status}{extra}")
    if mq := mh.get("ml_quality"):
        acc = mq.get("direction_accuracy")
        acc_txt = f"{acc:.1%}" if acc is not None else "n/a"
        print(
            f"  ml-quality evaluated={mq['evaluated']} accuracy={acc_txt} "
            f"retrain={mq['should_retrain']} ({mq['reason']})"
        )


def print_layer_health_block(lh: dict) -> None:
    print(f"layer_health enabled={lh.get('enabled')} ok={lh.get('ok')}")
    for check in lh.get("checks") or []:
        status = "OK" if check.get("ok") else "FAIL"
        print(f"  [{status}] {check.get('layer')}: {check.get('message')}")
    if blocked := lh.get("blocked_at"):
        print(f"  blocked_at={blocked}")


def print_ops_gate_doctor_line(ops: dict) -> None:
    if ops.get("status") != "ok":
        print(f"ops_gate unavailable: {ops.get('error', 'unknown')}")
        return
    metrics = [f"live_count={ops.get('live_count')}"]
    if ops.get("soak_days") is not None:
        metrics.append(f"soak_days={ops['soak_days']:.1f}")
    if ops.get("p50_gap_bps") is not None:
        metrics.append(f"p50_gap_bps={ops['p50_gap_bps']:.2f}")
    if ops.get("excess_mean_bps") is not None:
        metrics.append(f"excess_mean_bps={ops['excess_mean_bps']:.2f}")
    print(
        f"ops_gate verdict={ops.get('verdict')} "
        f"reason={ops.get('reason')} "
        + " ".join(metrics)
    )


async def cmd_doctor(args) -> int:
    from pathlib import Path

    from sigforge.application.connectivity import probe_mainnet_market_data, probe_testnet_connectivity
    from sigforge.application.factory import _rebase_artifact_dir
    from sigforge.application.secrets_status import build_secrets_report
    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer1_data.news_feed_check import probe_news_feeds
    from sigforge.layer7_evolution.quality_monitor import quality_report

    # Sprint 2A: doctor honors explicit dirs (defaults to canonical analysis
    # profile for back-compat) and never constructs Chroma for static checks.
    data_dir = Path(getattr(args, "data_dir", "data"))
    config_dir = getattr(args, "config_dir", None)
    settings = (
        load_sigforge_settings(config_dir)
        if config_dir
        else load_sigforge_settings()
    )
    settings = _rebase_artifact_dir(settings, data_dir)
    from sigforge.layer2_forecast.training.manifest import (
        config_fingerprint as forecast_config_fingerprint,
    )

    doctor_config_fp = forecast_config_fingerprint(settings)
    report: dict = {}
    ok = True
    market_data = getattr(args, "market_data", False)
    news_feeds = getattr(args, "news_feeds", False)
    secrets_only = getattr(args, "secrets", False) and not market_data and not news_feeds
    layer_health_only = getattr(args, "layer_health", False)
    model_health_only = (
        getattr(args, "model_health", False)
        or getattr(args, "model_health_runtime", False)
        or getattr(args, "model_health_embedding", False)
        or layer_health_only
    ) and not market_data and not news_feeds and not secrets_only
    run_testnet = not market_data and not news_feeds and not model_health_only and not secrets_only

    if run_testnet:
        from sigforge.core.config.binance_env import resolve_binance_environment

        probe_env = resolve_binance_environment(getattr(args, "env", "demo"))
        report = await probe_testnet_connectivity(
            symbol=args.symbol,
            settings=settings,
            environment=probe_env,
        )
        ok = bool(report.get("ok"))
    else:
        if market_data:
            md = await probe_mainnet_market_data(symbol=args.symbol, settings=settings)
            report["market_data"] = md
            ok = ok and bool(md.get("ok"))
        if news_feeds:
            news_report = probe_news_feeds(settings.news_feeds)
            report["news_feeds"] = news_report
            ok = ok and bool(news_report.get("ok"))

    if getattr(args, "model_health", False) or getattr(args, "model_health_runtime", False) or getattr(
        args, "model_health_embedding", False
    ):
        import os
        from pathlib import Path

        from sigforge.layer1_data.sources.registry import data_providers_status
        from sigforge.layer2_forecast.evaluation import ForecastStore
        from sigforge.layer2_forecast.registry_report import (
            build_forecast_engine_for_doctor,
            build_model_health_runtime,
            forecast_registry_status,
        )
        from sigforge.layer6_memory.embedding import peek_embedding_backend, probe_embedding_smoke

        api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        mh: dict = {}
        engine = None

        if getattr(args, "model_health", False):
            mh["data_providers"] = data_providers_status(settings)
            mh["memory"] = peek_embedding_backend(settings.memory, openai_api_key=api_key)
            from sigforge.layer2_forecast.registry_report import (
                build_ml_direction_admission_status,
            )

            mh["forecast_admission"] = build_ml_direction_admission_status(
                settings,
                data_dir,
                config_dir=config_dir,
                config_fingerprint_value=doctor_config_fp,
            )
            engine = build_forecast_engine_for_doctor(
                settings,
                data_dir,
                config_dir=config_dir,
                config_fingerprint_value=doctor_config_fp,
            )
            mh["forecast_registry"] = forecast_registry_status(settings.forecast, engine)
            forecast_store = ForecastStore(data_dir / "sigforge_forecasts.db")
            pred = settings.forecast.prediction
            rec = quality_report(
                forecast_store,
                min_evaluated=pred.retrain.min_evaluated,
                accuracy_threshold=pred.retrain.accuracy_threshold,
                brier_threshold=pred.retrain.brier_threshold,
            )
            mh["ml_quality"] = {
                "evaluated": rec.evaluated,
                "direction_accuracy": rec.direction_accuracy,
                "brier_score": rec.brier_score,
                "should_retrain": rec.should_retrain,
                "reason": rec.reason,
            }

        if getattr(args, "model_health_embedding", False):
            if "memory" not in mh:
                mh["memory"] = peek_embedding_backend(settings.memory, openai_api_key=api_key)
            mh["embedding_probe"] = await probe_embedding_smoke(
                settings.memory,
                openai_api_key=api_key,
            )

        if getattr(args, "model_health_runtime", False):
            if engine is None:
                engine = build_forecast_engine_for_doctor(
                    settings,
                    data_dir,
                    config_dir=config_dir,
                    config_fingerprint_value=doctor_config_fp,
                )
            runtime_block = await build_model_health_runtime(engine)
            mh["forecast_runtime"] = runtime_block["runtime"]
            mh["forecast_fallback_models"] = runtime_block["fallback_models"]

        report["model_health"] = mh

    if getattr(args, "layer_health", False):
        from pathlib import Path

        from sigforge.application.factory import _build_memory_store
        from sigforge.application.layer_health import assess_static_layer_health
        from sigforge.layer2_forecast.registry_report import build_forecast_engine_for_doctor

        memory = _build_memory_store(settings, data_dir, with_memory=False)
        engine = build_forecast_engine_for_doctor(
            settings,
            data_dir,
            config_dir=config_dir,
            config_fingerprint_value=doctor_config_fp,
        )
        lh_report = assess_static_layer_health(settings, memory=memory, forecast_engine=engine)
        report["layer_health"] = {
            "enabled": settings.layer_health.enabled,
            **lh_report.model_dump(mode="json"),
        }
        ok = ok and lh_report.ok

    if getattr(args, "secrets", False):
        report["secrets"] = build_secrets_report(settings=settings)

    if not secrets_only:
        if ops_gate_summary := _doctor_ops_gate_summary():
            report["ops_gate"] = ops_gate_summary

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        if run_testnet:
            if report.get("ok"):
                print(f"OK testnet connectivity symbol={report['symbol']}")
                print(f"  ohlcv_bars={report['ohlcv_bars']} last_close={report['last_close']}")
                print(f"  funding={report['funding_rate']} oi={report['open_interest']} fgi={report['fear_greed_index']}")
                if mh := report.get("model_health"):
                    print_model_health_block(mh)
                if sec := report.get("secrets"):
                    print_secrets_block(sec)
                if ops := report.get("ops_gate"):
                    print_ops_gate_doctor_line(ops)
            else:
                print(f"FAIL: {report.get('error')}")
                if sec := report.get("secrets"):
                    print_secrets_block(sec)
                if ops := report.get("ops_gate"):
                    print_ops_gate_doctor_line(ops)
                return 1
        else:
            if market_data:
                md = report.get("market_data", {})
                if md.get("ok"):
                    print(
                        f"OK mainnet market data symbol={md['symbol']} "
                        f"mode={md.get('data_market_mode')}"
                    )
                    print(
                        f"  ohlcv_bars={md['ohlcv_bars']} (min={md['min_bars']}) "
                        f"last_close={md['last_close']}"
                    )
                    print(
                        f"  source={md.get('ohlcv_source')} funding={md.get('funding_rate')} "
                        f"oi={md.get('open_interest')} fgi={md.get('fear_greed_index')}"
                    )
                    if md.get("fallback_errors"):
                        print(f"  fallback_errors={md['fallback_errors']}")
                else:
                    print(f"FAIL market data: {md.get('error')}")
                    print(
                        f"  ohlcv_bars={md.get('ohlcv_bars')} min={md.get('min_bars')} "
                        f"mode={md.get('data_market_mode')}"
                    )
                    if md.get("fallback_errors"):
                        print(f"  fallback_errors={md['fallback_errors']}")
            if news_feeds:
                nf = report.get("news_feeds", {})
                if nf.get("ok"):
                    print(
                        f"OK news feeds configured={nf['configured']} "
                        f"ok={nf['ok_count']} fail={nf['fail_count']}"
                    )
                    for item in nf.get("feeds", []):
                        if item.get("ok"):
                            title = console_safe(item.get("sample_title") or "-")
                            print(f"  [OK] {item['url']} entries={item['entries']} sample={title!r}")
                        else:
                            print(f"  [FAIL] {item['url']} error={item.get('error')}")
                else:
                    print(f"FAIL news feeds: {nf.get('error')}")
                    if not nf.get("feedparser_installed"):
                        print("  提示: pip install sigforge[news]")
                    for item in nf.get("feeds", []):
                        if not item.get("ok"):
                            print(f"  [FAIL] {item['url']} error={item.get('error')}")
            if mh := report.get("model_health"):
                print_model_health_block(mh)
            if lh := report.get("layer_health"):
                print_layer_health_block(lh)
            if sec := report.get("secrets"):
                print_secrets_block(sec)
            if ops := report.get("ops_gate"):
                print_ops_gate_doctor_line(ops)
    return 0 if ok else 1


def cmd_freqtrade_backtest(args) -> int:
    from sigforge.application.freqtrade_worker import run_freqtrade_backtest

    return run_freqtrade_backtest(
        config=getattr(args, "config", None),
        timerange=getattr(args, "timerange", None),
    )


def cmd_freqtrade_health(args) -> int:
    from sigforge.application.freqtrade_worker import bridge_health
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings()
    report = bridge_health(settings=settings)
    print(f"bridge_path={report['bridge_path']}")
    print(f"bridge_exists={report['bridge_exists']}")
    print(f"pending_count={report['pending_count']}")
    if report.get("process_mode"):
        print(f"process_mode={report['process_mode']}")
    if report.get("external_process"):
        print("note: execution.freqtrade.process=external — manage Freqtrade process yourself")
    if error := report.get("error"):
        print(f"error={error}")
        return 1
    return 0 if report.get("ok") else 1


def cmd_freqtrade_start(args) -> int:
    from sigforge.application.freqtrade_worker import format_freqtrade_start_command
    from sigforge.core.config.settings import load_sigforge_settings

    settings = load_sigforge_settings()
    testnet = getattr(args, "testnet", False)
    live = getattr(args, "live", False)
    if testnet and live:
        print("choose one of --testnet or --live")
        return 1
    mode = "testnet" if testnet else "live"
    cmd = format_freqtrade_start_command(settings, testnet=testnet)
    print(f"# Run from repo root ({mode}):")
    print(cmd)
    return 0


async def cmd_ft_sync_whitelist(args) -> int:
    from sigforge.application.whitelist_sync import sync_whitelist_from_profile

    app = analysis_app()
    snapshot = await sync_whitelist_from_profile(
        app,
        profile=args.profile,
        timeframe=getattr(args, "timeframe", None),
        top=args.top,
        with_daily=getattr(args, "with_daily", False),
        apply_config=getattr(args, "apply_config", False),
    )
    if args.json:
        print(json.dumps(snapshot.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"whitelist updated profile={snapshot.profile} count={len(snapshot.entries)}")
        for entry in snapshot.entries:
            score = entry.composite_score if entry.composite_score is not None else 0.0
            print(f"  {entry.symbol:16} {entry.pair:20} score={score:+.4f}")
    return 0


async def cmd_freqtrade_export(args) -> int:
    from sigforge.application.freqtrade_export import export_freqtrade_signals, write_freqtrade_export
    from sigforge.application.factory import AnalyzeService

    app = analysis_app()
    result = await AnalyzeService(app).analyze(args.symbol)
    payload = export_freqtrade_signals(
        symbol=result.symbol,
        trace_id=result.trace_id,
        intent=result.intent,
        decision_action=result.decision.action if result.decision else "hold",
        regime=result.regime,
        forecast_trend=result.forecast.trend if result.forecast else None,
        direction_prob=result.forecast.direction_prob if result.forecast else None,
    )
    path = write_freqtrade_export(args.out, payload)
    print(f"exported {path}")
    return 0


async def cmd_finrl_experiment(args) -> int:
    from sigforge.layer7_evolution.rl.experiment import PositionSizingExperiment

    app = analysis_app()
    if app.forecast_store is None:
        print("forecast store not configured")
        return 1
    min_n = app.settings.evolution.finrl_min_forecasts if app.settings else 100
    finrl_cfg = app.settings.evolution.finrl if app.settings else None
    exp = PositionSizingExperiment(
        app.forecast_store,
        min_forecasts=min_n,
        timesteps=finrl_cfg.timesteps if finrl_cfg else 10_000,
        device=finrl_cfg.device if finrl_cfg else "auto",
    )
    result = await exp.run()
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"finrl experiment: {result.get('status')} — {result.get('reason', result.get('experiment', ''))}")
    return 0


async def cmd_news_digest(args) -> int:
    from sigforge.layer1_data.models import SnapshotQuery
    from sigforge.layer3_research.plugins.news_digest import NewsDigestPlugin, format_news_digest_text

    app = analysis_app()
    symbol = args.symbol or "BTC/USDT"
    settings = app.settings
    tf = settings.default_timeframe if settings else "1h"
    limit = settings.ohlcv_limit if settings else 100
    snapshot = await app.hub.get_snapshot(
        SnapshotQuery(symbol=symbol, timeframe=tf, ohlcv_limit=limit)
    )
    # Optional L1.5 enrich for metadata (no trade)
    try:
        from sigforge.intelligence.news_intelligence import NewsIntelligence

        llm_on = bool(settings and settings.forecast.news.llm_enabled) if settings else False
        await NewsIntelligence(llm_enabled=llm_on).enrich(snapshot)
    except Exception:
        pass
    plugin = NewsDigestPlugin()
    partial = await plugin.analyze(symbol, snapshot, list(snapshot.news or []))
    if args.json:
        print(
            json.dumps(
                {
                    "symbol": symbol,
                    "plugin_id": partial.plugin_id,
                    "sentiment_score": partial.sentiment_score,
                    "confidence": partial.confidence,
                    "market_summary": partial.market_summary,
                    "events": [
                        {"title": e.title, "impact": e.impact, "source": e.source}
                        for e in partial.key_events
                    ],
                },
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(console_safe(format_news_digest_text(symbol, partial)))
    return 0


def cmd_etf_sync_farside(args) -> int:
    """Scrape Farside ETF HTML tables into ``data/{etf_flow.dir}/*.json``."""
    from pathlib import Path

    from sigforge.core.config.settings import load_sigforge_settings
    from sigforge.layer1_data.sources.farside_etf import ASSET_URLS, sync_farside_all

    settings = load_sigforge_settings()
    data_dir = Path("data")
    etf_subdir = (settings.data_providers.etf_flow.dir or "etf_flow").strip() or "etf_flow"
    out_dir = data_dir / etf_subdir

    asset = getattr(args, "asset", "all") or "all"
    assets = list(ASSET_URLS.keys()) if asset == "all" else [asset.lower()]
    results = sync_farside_all(assets, out_dir=out_dir)

    payload = {
        "out_dir": str(out_dir),
        "requested": assets,
        "ok": results.get("ok") or [],
        "fail": results.get("fail") or {},
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"etf-sync-farside out_dir={out_dir}")
        for row in payload["ok"]:
            print(f"  OK {row.get('asset')} -> {row.get('path')}")
        for key, err in payload["fail"].items():
            print(f"  FAIL {key}: {err}")
        n_ok, n_fail = len(payload["ok"]), len(payload["fail"])
        print(f"summary ok={n_ok} fail={n_fail}")
    return 0 if not payload["fail"] else 1


def cmd_santiment_sync(args) -> int:
    """Pull Santiment metrics into ``data/{santiment.cache_dir}/{slug}/{metric}.json``."""
    import sys
    from pathlib import Path

    from sigforge.core.config.settings import load_provider_env_settings, load_sigforge_settings
    from sigforge.layer1_data.sources.santiment.sync import sync_santiment_all

    api_key = (load_provider_env_settings().santiment_api_key or "").strip()
    if not api_key:
        payload = {
            "error": "SANTIMENT_API_KEY missing",
            "ok": [],
            "fail": {},
        }
        if getattr(args, "json", False):
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("santiment-sync: SANTIMENT_API_KEY missing", file=sys.stderr)
        return 1

    settings = load_sigforge_settings()
    san = settings.data_providers.santiment
    cache_name = (san.cache_dir or "santiment").strip() or "santiment"
    cache_dir = Path("data") / cache_name

    slug = getattr(args, "slug", None)
    slugs = [str(slug).strip()] if slug else list(san.slugs)
    metrics = list(san.metrics)
    results = asyncio.run(
        sync_santiment_all(
            cache_dir=cache_dir,
            api_key=api_key,
            slugs=slugs,
            metrics=metrics,
        )
    )

    payload = {
        "cache_dir": str(cache_dir),
        "requested": {"slugs": slugs, "metrics": metrics},
        "ok": results.get("ok") or [],
        "fail": results.get("fail") or {},
    }
    if getattr(args, "json", False):
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(f"santiment-sync cache_dir={cache_dir}")
        for row in payload["ok"]:
            print(f"  OK {row.get('slug')}/{row.get('metric')} -> {row.get('path')}")
        for key, err in payload["fail"].items():
            print(f"  FAIL {key}: {err}")
        n_ok, n_fail = len(payload["ok"]), len(payload["fail"])
        print(f"summary ok={n_ok} fail={n_fail}")
    return 0 if not payload["fail"] else 1
