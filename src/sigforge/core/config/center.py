from __future__ import annotations

from pathlib import Path

import yaml


class ConfigCenter:
    """Loads YAML config files once and caches them until reload()."""

    def __init__(self, config_dir: str | Path) -> None:
        self._dir = Path(config_dir)
        self._cache: dict[str, dict] = {}

    def load(self, name: str) -> dict:
        if name not in self._cache:
            path = self._dir / f"{name}.yaml"
            with open(path, encoding="utf-8") as handle:
                self._cache[name] = yaml.safe_load(handle) or {}
        return self._cache[name]

    def reload(self, name: str | None = None) -> None:
        if name is None:
            self._cache.clear()
        else:
            self._cache.pop(name, None)
