from __future__ import annotations

from enum import Enum
from typing import Protocol, runtime_checkable


class PluginState(str, Enum):
    REGISTERED = "registered"
    LOADED = "loaded"
    ACTIVE = "active"
    DISABLED = "disabled"
    FAILED = "failed"


@runtime_checkable
class PluginLifecycleHooks(Protocol):
    def on_load(self) -> None: ...

    def on_activate(self) -> None: ...

    def on_deactivate(self) -> None: ...

    def on_unload(self) -> None: ...
