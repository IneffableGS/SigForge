"""SigForge app assembly ? cognitive stack (L2-L4) + forecast weights assembly (D020 behavior-neutral split)."""

from __future__ import annotations

from pathlib import Path

from sigforge.application.alpha_hooks import Layer7AlphaHooks, load_offline_sizing_multiplier
from sigforge.application.factory_paths import _rebase_artifact_dir
from sigforge.core.config.settings import SigForgeSettings, load_provider_env_settings, load_sigforge_settings
from sigforge.core.observability.metrics import Metrics
from sigforge.intelligence.tools.builtins import build_builtin_registry
from sigforge.layer1_data.hub import MarketDataHub
from sigforge.layer2_forecast.engine import ForecastEngine
from sigforge.layer2_forecast.evaluation import ForecastStore
from sigforge.layer2_forecast.registry import register_forecast_models
from sigforge.layer3_research.engine import ResearchEngine
from sigforge.layer3_research.plugin_registry import register_research_plugins
from sigforge.layer4_decision.json_agents.runner import JsonAgentRunner
from sigforge.layer4_decision.orchestrator import DecisionOrchestrator
from sigforge.layer6_memory.store import MemoryStore
from sigforge.layer7_evolution.service import EvolutionService


def _build_cognitive_stack(
    bus,
    config_dir,
    memory: MemoryStore,
    settings: SigForgeSettings | None = None,
    *,
    hub: MarketDataHub | None = None,
    data_dir: Path | None = None,
):
    settings = settings or load_sigforge_settings(config_dir)
    from sigforge.core.config.proxy import apply_data_proxy

    apply_data_proxy(settings)
    resolved_data_dir = data_dir or Path("data")
    # Sprint 2A: rebase prediction artifacts under the active data dir so app
    # builds never write CWD-relative canonical data/models from an isolated
    # profile. Default dir (named "data") keeps the repo-relative path.
    settings = _rebase_artifact_dir(settings, resolved_data_dir)
    from sigforge.layer2_forecast.training.bootstrap import ensure_ml_artifacts

    ensure_ml_artifacts(settings)
    from sigforge.layer2_forecast.training.manifest import (
        config_fingerprint as forecast_config_fingerprint,
    )

    forecast_config_fp = forecast_config_fingerprint(settings)
    metrics = Metrics()
    forecast_engine = ForecastEngine(bus=bus, metrics=metrics)
    forecast_engine.set_direction_qualified_models(settings.forecast.ensemble.direction_qualified_models)
    research_engine = ResearchEngine(bus=bus, memory=memory)
    provider_env = load_provider_env_settings()
    from sigforge.core.config.plugin_flag import resolve_plugin_host_enabled

    host_enabled = resolve_plugin_host_enabled(settings.plugins.host_enabled)
    if host_enabled:
        import sigforge
        from sigforge.application.plugin_builtins.forecast import register_builtin_forecast_manifests
        from sigforge.application.plugin_builtins.research import register_builtin_research_manifests
        from sigforge.plugins.host import PluginHost

        host = PluginHost(engine_version=sigforge.__version__)
        register_builtin_forecast_manifests(
            host,
            settings.forecast,
            env=provider_env,
            data_dir=resolved_data_dir,
            config_dir=config_dir,
            config_fingerprint_value=forecast_config_fp,
        )
        register_builtin_research_manifests(host)
        register_forecast_models(
            forecast_engine,
            settings.forecast,
            env=provider_env,
            data_dir=resolved_data_dir,
            config_dir=config_dir,
            config_fingerprint_value=forecast_config_fp,
            host=host,
            host_enabled=True,
        )
        register_research_plugins(
            research_engine,
            list(settings.research.plugins),
            host=host,
            host_enabled=True,
            settings=settings,
        )
    else:
        register_forecast_models(
            forecast_engine,
            settings.forecast,
            env=provider_env,
            data_dir=resolved_data_dir,
            config_dir=config_dir,
            config_fingerprint_value=forecast_config_fp,
        )
        register_research_plugins(research_engine, list(settings.research.plugins))
    agents_dir = Path(settings.council.json_agents_dir)
    if not agents_dir.is_absolute():
        agents_dir = Path(config_dir) / agents_dir
    json_runner = JsonAgentRunner(
        tools=build_builtin_registry(),
        agents_dir=agents_dir,
        hub=hub,
    )
    from sigforge.layer4_decision.runtime.flags import resolve_m5_flags

    m5_flags = resolve_m5_flags(settings.ai)
    decision = DecisionOrchestrator(
        bus=bus,
        memory=memory,
        debate_llm_enabled=settings.evolution.debate_llm_enabled,
        schools_enabled=settings.evolution.schools_enabled,
        config_dir=str(config_dir),
        offline_sizing_enabled=settings.evolution.offline_sizing_enabled,
        offline_sizing_path=settings.evolution.offline_sizing_path,
        json_runner=json_runner,
        json_seats=settings.council.json_seats,
        agent_runtime_enabled=m5_flags.agent_runtime,
        memory_layers_enabled=m5_flags.memory_layers,
        ai_output_governance_enabled=m5_flags.ai_output_governance,
        alpha_hooks=Layer7AlphaHooks(),
        offline_sizing_loader=load_offline_sizing_multiplier,
    )
    decision._regime_v2_enabled = bool(
        settings.forecast.regime_v2_enabled
    )
    from sigforge.layer4_decision.portfolio_advisor import PortfolioAdvisor
    decision._portfolio_advisor = PortfolioAdvisor()
    evolution = EvolutionService(
        bus=bus,
        memory=memory,
        config_dir=config_dir,
        optimizer_dry_run=settings.evolution.optimizer_dry_run,
        optimizer_auto_apply=settings.evolution.optimizer_auto_apply,
        optimizer_min_trades=settings.evolution.optimizer_min_trades,
        optimizer_use_probabilities=settings.evolution.optimizer_use_probabilities,
        agent_evaluation_enabled=m5_flags.agent_evaluation,
        evolution_propose_enabled=m5_flags.evolution_propose,
    )
    evolution.register(bus)
    return forecast_engine, research_engine, decision, evolution, memory, metrics


def _apply_forecast_weights(
    forecast_engine: ForecastEngine,
    forecast_store: ForecastStore,
    *,
    settings=None,
    data_dir=None,
    config_dir=None,
) -> None:
    weights = forecast_store.model_weights()
    if weights:
        forecast_engine.set_model_weights(weights)
        if settings is not None and data_dir is not None:
            from sigforge.layer2_forecast.ensemble_governance import (
                record_runtime_snapshot,
            )

            record_runtime_snapshot(
                settings=settings,
                data_dir=data_dir,
                weights=weights,
                config_dir=config_dir,
            )
