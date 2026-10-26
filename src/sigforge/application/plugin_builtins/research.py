from __future__ import annotations

from typing import TYPE_CHECKING

from sigforge.plugins.sdk.manifest import PluginManifest

if TYPE_CHECKING:
    from sigforge.plugins.host import PluginHost

_RESEARCH_IDS = (
    "hybrid",
    "crypto_sentiment",
    "rule_based",
    "llm",
    "news_digest",
)


def register_builtin_research_manifests(host: PluginHost) -> None:
    from sigforge.layer3_research.plugin_registry_legacy import create_cognition_plugin

    for plugin_id in _RESEARCH_IDS:
        manifest = PluginManifest(
            plugin_id=plugin_id,
            version="1.0.0",
            binds_engine="research",
            tier=0,
            permissions=["compute.run"],
            contract_version="1",
            engine_version_range="*",
        )
        host.register(
            manifest,
            factory=lambda pid=plugin_id: create_cognition_plugin(pid),
        )
