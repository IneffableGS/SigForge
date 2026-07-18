from __future__ import annotations

from abc import ABC
from typing import Any

from sigforge.plugins.sdk.manifest import PluginManifest


class BasePlugin(ABC):
    plugin_id: str

    def __init__(self, manifest: PluginManifest) -> None:
        self.manifest = manifest
        self.plugin_id = manifest.plugin_id

    def on_load(self) -> None:
        pass

    def on_activate(self) -> None:
        pass

    def on_deactivate(self) -> None:
        pass

    def on_unload(self) -> None:
        pass

    def health(self) -> dict[str, Any]:
        return {"ok": True, "plugin_id": self.plugin_id}
