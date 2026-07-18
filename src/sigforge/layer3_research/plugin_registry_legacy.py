from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from sigforge.layer3_research.plugins.base import CognitionPlugin

# Plugins that are already composed inside HybridCognitionStack
_HYBRID_CHILDREN = frozenset({"crypto_sentiment", "rule_based", "llm"})


class UnknownResearchPluginError(ValueError):
    pass


class ConflictingResearchPluginsError(ValueError):
    pass


def validate_research_plugin_ids(plugin_ids: list[str]) -> None:
    ids = list(plugin_ids)
    if not ids:
        raise ValueError("research.plugins must not be empty")
    if "hybrid" in ids and _HYBRID_CHILDREN.intersection(ids):
        overlap = sorted(_HYBRID_CHILDREN.intersection(ids))
        raise ConflictingResearchPluginsError(
            f"research.plugins cannot combine 'hybrid' with {overlap} "
            "(hybrid already embeds sentiment/LLM)"
        )
    unknown = [p for p in ids if p not in KNOWN_PLUGIN_IDS]
    if unknown:
        raise UnknownResearchPluginError(
            f"unknown research.plugins: {unknown}; known={sorted(KNOWN_PLUGIN_IDS)}"
        )


def create_cognition_plugin(plugin_id: str) -> CognitionPlugin:
    validate_research_plugin_ids([plugin_id])
    if plugin_id == "hybrid":
        from sigforge.layer3_research.plugins.crypto_sentiment import HybridCognitionStack

        return HybridCognitionStack()
    if plugin_id == "crypto_sentiment":
        from sigforge.layer3_research.plugins.crypto_sentiment import CryptoSentimentPlugin

        return CryptoSentimentPlugin()
    if plugin_id == "rule_based":
        from sigforge.layer3_research.plugins.rule_based import RuleBasedCognitionPlugin

        return RuleBasedCognitionPlugin()
    if plugin_id == "llm":
        import os

        from sigforge.layer3_research.plugins.llm import LLMCognitionPlugin

        api_key = os.getenv("OPENAI_API_KEY", "") or os.getenv("LLM_API_KEY", "")
        return LLMCognitionPlugin(api_key=api_key)
    if plugin_id == "news_digest":
        from sigforge.layer3_research.plugins.news_digest import NewsDigestPlugin

        return NewsDigestPlugin()
    raise UnknownResearchPluginError(plugin_id)


def register_research_plugins(engine, plugin_ids: list[str]) -> list[str]:
    """Validate, instantiate, and register plugins. Returns registered ids."""
    validate_research_plugin_ids(plugin_ids)
    registered: list[str] = []
    for pid in plugin_ids:
        plugin = create_cognition_plugin(pid)
        engine.register(plugin)
        registered.append(pid)
    return registered


KNOWN_PLUGIN_IDS = frozenset(
    {
        "hybrid",
        "crypto_sentiment",
        "rule_based",
        "llm",
        "news_digest",
    }
)
