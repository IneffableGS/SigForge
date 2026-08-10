from __future__ import annotations

import asyncio
from sigforge.cli.helpers import analysis_app

# D021 split: command handlers moved to focused modules and re-exported here so
# the public surface of ``sigforge.cli.admin`` is unchanged.
from sigforge.cli.admin_alpha_commands import (  # noqa: F401
    cmd_alpha_attribution,
    cmd_alpha_authority_readiness,
    cmd_alpha_closure,
    cmd_alpha_combination_readiness,
    cmd_alpha_decay,
    cmd_alpha_evidence,
    cmd_alpha_generation,
    cmd_alpha_generation_closure,
    cmd_alpha_health,
    cmd_alpha_learning_triggers,
    cmd_alpha_lifecycle,
    cmd_alpha_optimize,
    cmd_alpha_produce,
    cmd_alpha_readiness,
    cmd_alpha_registry,
    cmd_alpha_report,
    cmd_certification_decide,
    cmd_strategy_definition_register,
    cmd_alpha_runtime_readiness,
    cmd_alpha_runtime_resolve,
    cmd_audit_reconcile,
    cmd_daily_alpha,
    cmd_ensemble_snapshot,
    cmd_ensemble_status,
    cmd_ensemble_trace,
    cmd_execution_gap,
    cmd_factor_closure,
    cmd_first_order_evidence,
    cmd_hitl_gate,
    cmd_leaderboard,
    cmd_model_health_check,
    cmd_model_hypothesis_link,
    cmd_model_hypothesis_links,
    cmd_model_lifecycle,
    cmd_model_manifest,
    cmd_model_promote,
    cmd_model_revalidation_status,
    cmd_model_validation,
    cmd_multi_asset_signal,
    cmd_observability_status,
    cmd_offline_sizing_train,
    cmd_online_learning,
    cmd_online_learning_eligibility,
    cmd_ops_gate,
    cmd_orderbook_evidence,
    cmd_portfolio_snapshot,
    cmd_portfolio_status,
    cmd_promotion_history,
    cmd_regime_evidence,
    cmd_regime_model,
    cmd_regime_status,
    cmd_weights_status,
)
from sigforge.cli.admin_ops_commands import (  # noqa: F401
    cmd_doctor,
    cmd_live_gate,
    cmd_live_preflight,
    cmd_observation_log,
)
from sigforge.cli.admin_freqtrade_commands import (  # noqa: F401
    cmd_fill_ingest,
    cmd_finrl_experiment,
    cmd_freqtrade_backtest,
    cmd_freqtrade_export,
    cmd_freqtrade_health,
    cmd_freqtrade_start,
    cmd_ft_sync_whitelist,
)
from sigforge.cli.admin_data_commands import (  # noqa: F401
    cmd_etf_sync_farside,
    cmd_news_digest,
    cmd_santiment_sync,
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

    certification_decide = _add(
        "certification-decide",
        help=f"{prefix}Run the unique Certification Authority on a sealed EvidencePackage (DEC-CERTAUTH-2026-09-16)",
    )

    # D7 (HG-D7-PRODUCTION-EXECUTION-AUTHORIZATION-001): the only sanctioned
    # operator entry that can write a ProductionExecutionAuthorization.
    if not legacy:
        from sigforge.cli.production_authorization import register_parsers as _d7_parsers

        _d7_parsers(parent)
    if certification_decide is not None:
        certification_decide.add_argument("--package", required=True, help="Path to an EvidencePackage artifact")
        certification_decide.add_argument(
            "--out",
            required=True,
            help="Output decision artifact path (append-only; same decision_id is idempotent)",
        )
        certification_decide.add_argument("--json", action="store_true")

    strategy_definition_register = _add(
        "strategy-definition-register",
        help=f"{prefix}Register a human-authored CanonicalStrategyDefinition (CORE-CONVERGENCE SG-02)",
    )
    if strategy_definition_register is not None:
        strategy_definition_register.add_argument(
            "--file",
            required=True,
            help="Path to a CanonicalStrategyDefinition JSON document (human-authored values)",
        )
        strategy_definition_register.add_argument(
            "--registry",
            default="config/production/strategy_definitions.jsonl",
            help="Append-only definition catalog (default: config/production/strategy_definitions.jsonl)",
        )
        strategy_definition_register.add_argument("--json", action="store_true")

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
        alpha_produce.add_argument(
            "--edge-from-evidence",
            action="store_true",
            help="P0-A: stamp expected_edge_bps from the certified measured "
            "edge in the profile evaluation ledger (fail-closed when missing)",
        )
        alpha_produce.add_argument(
            "--min-edge-bps",
            type=float,
            default=22.0,
            help="P0-A minimum certified measured edge in bps (default 22.0)",
        )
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
        alpha_attribution.add_argument(
            "--min-coverage",
            type=float,
            default=1.0,
            help="P0-G coverage gate minimum coverage ratio (default 1.0)",
        )
        alpha_attribution.add_argument(
            "--max-unmatched",
            type=int,
            default=0,
            help="P0-G coverage gate maximum allowed unmatched trades (default 0)",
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
        alpha_health.add_argument(
            "--auto", action="store_true", help="assemble evidence from profile ledgers"
        )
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
            "--auto", action="store_true", help="assemble health/decay from profile ledgers"
        )
        alpha_runtime_resolve.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_runtime_resolve.add_argument("--json", action="store_true")

    alpha_evidence = _add(
        "alpha-evidence",
        help=f"{prefix}Read-only alpha evidence assembly (Wave J)",
    )
    if alpha_evidence is not None:
        alpha_evidence.add_argument("--alpha-ref", required=True)
        alpha_evidence.add_argument("--window-days", type=int, default=0)
        alpha_evidence.add_argument("--min-coverage", type=float, default=0.0)
        alpha_evidence.add_argument(
            "--data-dir",
            default="data/soak_testnet_v2",
            help="profile data dir (default: soak ops profile)",
        )
        alpha_evidence.add_argument("--json", action="store_true")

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
    live_pf.add_argument(
        "--alpha",
        action="store_true",
        help="P0-H: run the alpha decision-chain preflight (read-only, "
        "additive to the existing gate)",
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
    if cmd == "certification-decide":
        return cmd_certification_decide(args)
    if cmd == "strategy-definition-register":
        return cmd_strategy_definition_register(args)
    from sigforge.cli.production_authorization import dispatch as _d7_dispatch

    d7_result = _d7_dispatch(cmd, args)
    if d7_result is not None:
        return d7_result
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
    if cmd == "alpha-evidence":
        return cmd_alpha_evidence(args)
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
