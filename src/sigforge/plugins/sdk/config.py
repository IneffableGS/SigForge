from __future__ import annotations

from collections.abc import Mapping
from typing import Any


class PluginConfigView:
    """Read-only configuration slice for a plugin (placeholder)."""

    def __init__(self, data: Mapping[str, Any] | None = None) -> None:
        self._data = dict(data or {})

    def get(self, key: str, default: Any = None) -> Any:
        return self._data.get(key, default)

    def as_dict(self) -> dict[str, Any]:
        return dict(self._data)
