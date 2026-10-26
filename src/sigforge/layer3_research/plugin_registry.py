from __future__ import annotations

from typing import Any

from sigforge.layer3_research.plugin_registry_legacy import (
    KNOWN_PLUGIN_IDS,
    ConflictingResearchPluginsError,
    UnknownResearchPluginError,
    create_cognition_plugin,
    validate_research_plugin_ids,
)
from sigforge.layer3_research.plugin_registry_legacy import (
    register_research_plugins as _legacy_register_research_plugins,
)

__all__ = [
    "KNOWN_PLUGIN_IDS",
    "ConflictingResearchPluginsError",
    "UnknownResearchPluginError",
    "create_cognition_plugin",
    "register_research_plugins",
    "validate_research_plugin_ids",
]


def register_research_plugins(
    engine: Any,
    plugin_ids: list[str],
    *,
    host: Any = None,
    host_enabled: bool | None = None,
    settings: Any = None,
) -> list[str]:
    """Compatibility facade: legacy path or Host.activate_many (sole authority)."""
    enabled = host_enabled
    if enabled is None:
        from sigforge.core.config.plugin_flag import resolve_plugin_host_enabled

        enabled = resolve_plugin_host_enabled(
            bool(getattr(getattr(settings, "plugins", None), "host_enabled", False))
        )
    if not enabled:
        return _legacy_register_research_plugins(engine, plugin_ids)
    if host is None:
        raise RuntimeError("PluginHost required when host_enabled")
    validate_research_plugin_ids(plugin_ids)
    return host.activate_many(
        plugin_ids,
        binds_engine="research",
        bind_target=engine,
    )
