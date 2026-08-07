from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

from sigforge.core.config.integrations import load_integrations_registry
from sigforge.core.config.settings import (
    EnvSettings,
    ProviderEnvSettings,
    SigForgeSettings,
    load_env_settings,
    load_provider_env_settings,
    load_sigforge_settings,
)

PaidTier = Literal["free", "freemium", "paid", "n/a"]


def _filled(value: str | None) -> bool:
    return bool(value and str(value).strip())


def _env(name: str) -> str:
    return os.getenv(name, "").strip()


def _resolve_hf_token() -> str:
    return _env("HF_TOKEN") or _env("HUGGINGFACE_HUB_TOKEN")


def _resolve_llm_key() -> str:
    return _env("OPENAI_API_KEY") or _env("LLM_API_KEY")


def _resolve_webhook() -> str:
    return _env("LARK_WEBHOOK_URL") or _env("FEISHU_WEBHOOK_URL")


def _feishu_receive_target(providers: ProviderEnvSettings) -> str:
    return (
        providers.feishu_receive_id
        or providers.feishu_chat_id
        or _env("FEISHU_RECEIVE_ID")
        or _env("FEISHU_CHAT_ID")
    )


def _feishu_app_ready(providers: ProviderEnvSettings) -> bool:
    return (
        _filled(providers.feishu_app_id or _env("FEISHU_APP_ID"))
        and _filled(providers.feishu_app_secret or _env("FEISHU_APP_SECRET"))
        and _filled(_feishu_receive_target(providers))
    )


def _kronos_ready(settings: SigForgeSettings, providers: ProviderEnvSettings, data_dir: Path) -> bool:
    repo = _env("KRONOS_REPO_PATH") or providers.kronos_repo_path.strip()
    if repo and Path(repo).is_dir():
        return True
    if settings.forecast.kronos.auto_clone:
        return (data_dir / "kronos_repo").is_dir()
    return False


def _resolve_gate(settings: SigForgeSettings, gate: str | None) -> bool | None:
    if not gate:
        return None
    gate = gate.strip()
    if " includes " in gate:
        path, _, needle = gate.partition(" includes ")
        obj: Any = settings
        for part in path.strip().split("."):
            obj = getattr(obj, part, None)
            if obj is None:
                return False
        needle = needle.strip()
        if isinstance(obj, (list, tuple, set)):
            return needle in obj
        return False
    if " is " in gate:
        path, _, expected = gate.partition(" is ")
        obj = settings
        for part in path.strip().split("."):
            obj = getattr(obj, part, None)
            if obj is None:
                return False
        return str(obj) == expected.strip()
    obj = settings
    for part in gate.split("."):
        obj = getattr(obj, part, None)
        if obj is None:
            return False
    return bool(obj)


def _resolve_secret_value(
    resolver: str,
    *,
    env: EnvSettings,
    providers: ProviderEnvSettings,
    settings: SigForgeSettings,
    data_dir: Path,
) -> str | bool:
    if resolver == "binance.api_key":
        return env.api_key
    if resolver == "binance.api_secret":
        return env.api_secret
    if resolver == "binance.testnet":
        return env.testnet
    if resolver == "provider.fred_api_key":
        return providers.fred_api_key
    if resolver == "provider.etherscan_api_key":
        return providers.etherscan_api_key
    if resolver == "provider.cryptoquant_api_key":
        return providers.cryptoquant_api_key
    if resolver == "provider.coinalyze_api_key":
        return providers.coinalyze_api_key
    if resolver == "provider.coinglass_api_key":
        return providers.coinglass_api_key
    if resolver == "provider.cryptopanic_api_key":
        return providers.cryptopanic_api_key or _env("CRYPTOPANIC_API_KEY")
    if resolver == "provider.santiment_api_key":
        return providers.santiment_api_key or _env("SANTIMENT_API_KEY")
    if resolver == "provider.feishu_app_id":
        return providers.feishu_app_id
    if resolver == "provider.feishu_app_secret":
        return providers.feishu_app_secret
    if resolver == "provider.feishu_chat_id":
        return providers.feishu_chat_id
    if resolver == "provider.feishu_receive_id":
        return providers.feishu_receive_id
    if resolver == "provider.feishu_receive_id_type":
        return providers.feishu_receive_id_type or "open_id"
    if resolver == "kronos.path_ready":
        return _kronos_ready(settings, providers, data_dir)
    if resolver == "hf.token":
        return _resolve_hf_token()
    if resolver.startswith("env."):
        return _env(resolver.removeprefix("env."))
    return _env(resolver)


def _entry_from_registry(
    spec: dict[str, Any],
    *,
    env: EnvSettings,
    providers: ProviderEnvSettings,
    settings: SigForgeSettings,
    data_dir: Path,
) -> dict[str, Any]:
    resolver = str(spec.get("resolver", ""))
    raw = _resolve_secret_value(
        resolver,
        env=env,
        providers=providers,
        settings=settings,
        data_dir=data_dir,
    )

    always_filled = bool(spec.get("always_filled"))
    if isinstance(raw, bool):
        filled = raw if resolver == "kronos.path_ready" else always_filled or raw
    else:
        filled = always_filled or _filled(str(raw))

    gate = spec.get("config_gate")
    gate_on = _resolve_gate(settings, gate)
    key_ok = filled if isinstance(raw, bool) and resolver == "kronos.path_ready" else _filled(str(raw))
    active = (gate_on and key_ok) if gate else None

    row: dict[str, Any] = {
        "env_var": spec["env_var"],
        "status": "filled" if filled else "missing",
        "paid": spec.get("paid", "n/a"),
        "purpose": spec.get("purpose", ""),
        "website": spec.get("website", ""),
    }
    if gate:
        row["config_gate"] = gate
    if active is not None:
        row["active"] = active
    if signup := spec.get("signup"):
        row["signup"] = signup
    if used_by := spec.get("used_by"):
        row["used_by"] = used_by

    if resolver == "binance.testnet":
        row["note"] = f"value={env.testnet}"
    elif resolver == "binance.api_key" and filled:
        from sigforge.core.secrets.provider import fingerprint_api_key

        row["fingerprint"] = fingerprint_api_key(str(raw))
    elif env_var := spec.get("env_var"):
        if spec.get("note"):
            row["note"] = spec["note"]
        elif spec.get("note_default") and spec["env_var"] == "LLM_MODEL":
            row["note"] = f"effective={_env('LLM_MODEL') or spec['note_default']}"

    return row


def build_secrets_report(
    *,
    settings: SigForgeSettings | None = None,
    env: EnvSettings | None = None,
    providers: ProviderEnvSettings | None = None,
    data_dir: str | Path = "data",
    config_dir: str | Path = "config",
) -> dict[str, Any]:
    """Summarize API keys / secrets without exposing values."""
    settings = settings or load_sigforge_settings(config_dir)
    env = env or load_env_settings()
    providers = providers or load_provider_env_settings()
    data_dir = Path(data_dir)
    registry = load_integrations_registry(config_dir)

    dp = settings.data_providers
    fred_key = providers.fred_api_key
    cq_key = providers.cryptoquant_api_key
    cq_in_stack = "cryptoquant" in dp.onchain.providers

    secrets = [
        _entry_from_registry(
            spec,
            env=env,
            providers=providers,
            settings=settings,
            data_dir=data_dir,
        )
        for spec in registry.get("secrets") or []
    ]

    env_file = Path(".env")
    filled_count = sum(
        1 for s in secrets if s["status"] == "filled" and s["env_var"] != "BINANCE_TESTNET"
    )

    composites = {
        "binance_execution_ready": env.is_configured,
        "llm_any_key": bool(_resolve_llm_key() or _env("ANTHROPIC_API_KEY")),
        "feishu_push_ready": _feishu_app_ready(providers) or bool(_resolve_webhook()),
        "feishu_app_active": _feishu_app_ready(providers),
        "cryptoquant_active": cq_in_stack and _filled(cq_key),
        "fred_active": dp.fred_enabled and _filled(fred_key),
        "timegpt_active": settings.forecast.timegpt.enabled and _filled(_env("NIXTLA_API_KEY")),
        "kronos_repo_ready": _kronos_ready(settings, providers, data_dir),
        "local_embedding_default": settings.memory.local_embedding_model,
        "embedding_backend": settings.memory.embedding_backend,
    }

    return {
        "env_file_exists": env_file.is_file(),
        "env_file_path": str(env_file.resolve()) if env_file.is_file() else str(env_file),
        "registry_version": registry.get("version"),
        "paths": registry.get("paths") or {},
        "public_services": registry.get("public_services") or [],
        "secrets": secrets,
        "composites": composites,
        "summary": {
            "filled": filled_count,
            "total_trackable": len(secrets) - 1,
            "missing_required_for_trade": [],
        },
    }
