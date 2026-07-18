from __future__ import annotations

from typing import Any


class PluginMetrics:
    """Namespaced metrics placeholder for a plugin."""

    def __init__(self, plugin_id: str) -> None:
        self.plugin_id = plugin_id
        self.namespace = f"plugin.{plugin_id}"

    def incr(self, name: str, value: int = 1, **_tags: Any) -> None:
        return None

    def gauge(self, name: str, value: float, **_tags: Any) -> None:
        return None
