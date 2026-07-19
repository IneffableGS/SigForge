from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable

from sigforge.plugins.compatibility import check_compatibility
from sigforge.plugins.permissions import (
    PluginPermissionError,
    assert_invoke_allowed,
    grant_permissions,
)
from sigforge.plugins.resolver import DependencyResolver
from sigforge.plugins.sdk.manifest import PluginManifest
from sigforge.plugins.sdk.validator import validate_manifest


@dataclass
class PluginEntry:
    manifest: PluginManifest
    factory: Callable[[], Any]
    state: str = "REGISTERED"
    granted: frozenset[str] = field(default_factory=frozenset)
    instance: Any | None = None


class PluginHost:
    def __init__(self, engine_version: str, contract_version: str = "1") -> None:
        self.engine_version = engine_version
        self.contract_version = contract_version
        self._entries: dict[str, PluginEntry] = {}

    def register(self, manifest: PluginManifest, factory: Callable[[], Any]) -> None:
        validate_manifest(manifest)
        self._entries[manifest.plugin_id] = PluginEntry(
            manifest=manifest,
            factory=factory,
            state="REGISTERED",
        )

    def activate(
        self,
        plugin_id: str,
        *,
        bind_target: Any,
        caller_role: str = "factory",
    ) -> Any:
        del caller_role  # reserved for dual-phase activation audits
        entry = self._require_entry(plugin_id)
        if entry.state == "ACTIVE" and entry.instance is not None:
            return entry.instance

        check_compatibility(
            entry.manifest,
            engine_version=self.engine_version,
            contract_version=self.contract_version,
        )
        granted = grant_permissions(
            list(entry.manifest.permissions),
            tier=int(entry.manifest.tier),
            binds_engine=entry.manifest.binds_engine,
        )
        instance = entry.factory()
        register = getattr(bind_target, "register", None)
        if callable(register):
            register(instance)
        entry.granted = granted
        entry.instance = instance
        entry.state = "ACTIVE"
        return instance

    def activate_many(
        self,
        plugin_ids: list[str],
        *,
        binds_engine: str,
        bind_target: Any,
    ) -> list[str]:
        seen: set[str] = set()
        candidates: list[PluginManifest] = []
        for plugin_id in plugin_ids:
            if plugin_id in seen:
                continue
            seen.add(plugin_id)
            entry = self._entries.get(plugin_id)
            if entry is None:
                continue
            if entry.manifest.binds_engine != binds_engine:
                continue
            candidates.append(entry.manifest)

        if not candidates:
            return []

        order = DependencyResolver().sort_activate_order(candidates)

        activated: list[str] = []
        for plugin_id in order:
            self.activate(plugin_id, bind_target=bind_target)
            activated.append(plugin_id)
        return activated


    def disable(self, plugin_id: str) -> None:
        entry = self._require_entry(plugin_id)
        entry.state = "DISABLED"

    def list(self) -> list[dict[str, Any]]:
        rows: list[dict[str, Any]] = []
        for entry in self._entries.values():
            rows.append(
                {
                    "plugin_id": entry.manifest.plugin_id,
                    "version": entry.manifest.version,
                    "binds_engine": entry.manifest.binds_engine,
                    "permissions": sorted(entry.granted),
                    "tier": int(entry.manifest.tier),
                    "state": entry.state,
                }
            )
        return rows

    def plugin_binds_engine(self, plugin_id: str) -> str:
        """Public metadata for ToolGateway path gates (no invoke side effects)."""
        return self._require_entry(plugin_id).manifest.binds_engine

    def invoke(
        self,
        plugin_id: str,
        method: str,
        *,
        caller_role: str,
        required_permission: str,
        **kwargs: Any,
    ) -> Any:
        entry = self._require_entry(plugin_id)
        if entry.state != "ACTIVE" or entry.instance is None:
            raise PluginPermissionError(f"plugin not active: {plugin_id}")
        assert_invoke_allowed(
            entry.granted,
            required_permission,
            binds_engine=entry.manifest.binds_engine,
            caller_role=caller_role,
        )
        target = getattr(entry.instance, method)
        return target(**kwargs)

    def _require_entry(self, plugin_id: str) -> PluginEntry:
        entry = self._entries.get(plugin_id)
        if entry is None:
            raise KeyError(f"unknown plugin_id: {plugin_id}")
        return entry
