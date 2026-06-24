from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Literal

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


def _kronos_ready(settings: SigForgeSettings, providers: ProviderEnvSettings, data_dir: Path) -> bool:
    repo = _env("KRONOS_REPO_PATH") or providers.kronos_repo_path.strip()
    if repo and Path(repo).is_dir():
        return True
    if settings.forecast.kronos.auto_clone:
        return (data_dir / "kronos_repo").is_dir()
    return False


def _entry(
    *,
    env_var: str,
    filled: bool,
    paid: PaidTier,
    purpose: str,
    website: str,
    config_gate: str | None = None,
    active: bool | None = None,
    note: str | None = None,
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "env_var": env_var,
        "status": "filled" if filled else "missing",
        "paid": paid,
        "purpose": purpose,
        "website": website,
    }
    if config_gate:
        row["config_gate"] = config_gate
    if active is not None:
        row["active"] = active
    if note:
        row["note"] = note
    return row


def build_secrets_report(
    *,
    settings: SigForgeSettings | None = None,
    env: EnvSettings | None = None,
    providers: ProviderEnvSettings | None = None,
    data_dir: str | Path = "data",
) -> dict[str, Any]:
    """Summarize API keys / secrets without exposing values."""
    settings = settings or load_sigforge_settings()
    env = env or load_env_settings()
    providers = providers or load_provider_env_settings()
    data_dir = Path(data_dir)

    dp = settings.data_providers
    cg_key = providers.coinglass_api_key
    gn_key = providers.glassnode_api_key
    fred_key = providers.fred_api_key

    secrets: list[dict[str, Any]] = [
        _entry(
            env_var="BINANCE_API_KEY",
            filled=_filled(env.api_key),
            paid="free",
            purpose="Testnet/live trade execution; authenticated CCXT when not on mainnet public data",
            website="https://www.binance.com/en/my/settings/api-management",
        ),
        _entry(
            env_var="BINANCE_API_SECRET",
            filled=_filled(env.api_secret),
            paid="free",
            purpose="Pairs with BINANCE_API_KEY",
            website="https://www.binance.com/en/my/settings/api-management",
        ),
        _entry(
            env_var="BINANCE_TESTNET",
            filled=True,
            paid="n/a",
            purpose="Use Binance testnet for execution (default true)",
            website="https://testnet.binancefuture.com",
            note=f"value={env.testnet}",
        ),
        _entry(
            env_var="OPENAI_API_KEY",
            filled=_filled(_env("OPENAI_API_KEY")),
            paid="paid",
            purpose="L2 news LLM, L3 research/scenario, L4 debate, optional Chroma embeddings",
            website="https://platform.openai.com/api-keys",
        ),
        _entry(
            env_var="LLM_API_KEY",
            filled=_filled(_env("LLM_API_KEY")),
            paid="paid",
            purpose="Generic LLM key alias (fallback when OPENAI_API_KEY unset)",
            website="https://platform.openai.com/api-keys",
        ),
        _entry(
            env_var="ANTHROPIC_API_KEY",
            filled=_filled(_env("ANTHROPIC_API_KEY")),
            paid="paid",
            purpose="L3 LLMCognitionPlugin when provider=anthropic",
            website="https://console.anthropic.com/settings/keys",
        ),
        _entry(
            env_var="LLM_MODEL",
            filled=_filled(_env("LLM_MODEL")),
            paid="n/a",
            purpose="Narrative model override (default gpt-4o-mini in code)",
            website="https://platform.openai.com/docs/models",
            note=f"effective={_env('LLM_MODEL') or 'gpt-4o-mini'}",
        ),
        _entry(
            env_var="COINGLASS_API_KEY",
            filled=_filled(cg_key),
            paid="freemium",
            purpose="On-chain inflow, liquidations, long/short ratio",
            website="https://www.coinglass.com/pricing",
            config_gate="data_providers.coinglass_enabled",
            active=dp.coinglass_enabled and _filled(cg_key),
        ),
        _entry(
            env_var="GLASSNODE_API_KEY",
            filled=_filled(gn_key),
            paid="freemium",
            purpose="On-chain address / distribution metrics",
            website="https://studio.glassnode.com/settings/api",
            config_gate="data_providers.glassnode_enabled",
            active=dp.glassnode_enabled and _filled(gn_key),
        ),
        _entry(
            env_var="FRED_API_KEY",
            filled=_filled(fred_key),
            paid="free",
            purpose="DXY and US 10Y treasury via FRED (Frankfurter proxy if missing)",
            website="https://fred.stlouisfed.org/docs/api/api_key.html",
            config_gate="data_providers.fred_enabled",
            active=dp.fred_enabled and _filled(fred_key),
        ),
        _entry(
            env_var="NIXTLA_API_KEY",
            filled=_filled(_env("NIXTLA_API_KEY")),
            paid="freemium",
            purpose="L2 TimeGPT forecast model",
            website="https://dashboard.nixtla.io/",
            config_gate="forecast.timegpt.enabled",
            active=settings.forecast.timegpt.enabled and _filled(_env("NIXTLA_API_KEY")),
        ),
        _entry(
            env_var="LARK_WEBHOOK_URL",
            filled=_filled(_env("LARK_WEBHOOK_URL")),
            paid="free",
            purpose="Feishu/Lark group bot webhook for report push",
            website="https://open.feishu.cn/document/client-docs/bot-v3/add-custom-bot",
        ),
        _entry(
            env_var="FEISHU_WEBHOOK_URL",
            filled=_filled(_env("FEISHU_WEBHOOK_URL")),
            paid="free",
            purpose="Alias for LARK_WEBHOOK_URL",
            website="https://open.feishu.cn/document/client-docs/bot-v3/add-custom-bot",
        ),
        _entry(
            env_var="KRONOS_REPO_PATH",
            filled=_kronos_ready(settings, providers, data_dir),
            paid="free",
            purpose="Kronos inference code path (optional; auto_clone uses data/kronos_repo)",
            website="https://github.com/shiyu-coder/Kronos",
            note="ready if path set or data/kronos_repo exists with auto_clone",
        ),
        _entry(
            env_var="HF_TOKEN",
            filled=_filled(_resolve_hf_token()),
            paid="freemium",
            purpose="Optional HuggingFace download token (BGE-M3, Kronos, TimesFM weights)",
            website="https://huggingface.co/settings/tokens",
        ),
    ]

    env_file = Path(".env")
    filled_count = sum(1 for s in secrets if s["status"] == "filled" and s["env_var"] != "BINANCE_TESTNET")
    missing_required: list[str] = []

    composites = {
        "binance_execution_ready": env.is_configured,
        "llm_any_key": bool(_resolve_llm_key() or _env("ANTHROPIC_API_KEY")),
        "feishu_push_ready": bool(_resolve_webhook()),
        "coinglass_active": dp.coinglass_enabled and _filled(cg_key),
        "glassnode_active": dp.glassnode_enabled and _filled(gn_key),
        "fred_active": dp.fred_enabled and _filled(fred_key),
        "timegpt_active": settings.forecast.timegpt.enabled and _filled(_env("NIXTLA_API_KEY")),
        "kronos_repo_ready": _kronos_ready(settings, providers, data_dir),
        "local_embedding_default": settings.memory.local_embedding_model,
        "embedding_backend": settings.memory.embedding_backend,
    }

    return {
        "env_file_exists": env_file.is_file(),
        "env_file_path": str(env_file.resolve()) if env_file.is_file() else str(env_file),
        "secrets": secrets,
        "composites": composites,
        "summary": {
            "filled": filled_count,
            "total_trackable": len(secrets) - 1,  # exclude BINANCE_TESTNET pseudo-key
            "missing_required_for_trade": missing_required,
        },
    }
