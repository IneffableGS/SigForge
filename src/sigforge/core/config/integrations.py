from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Any

from sigforge.core.config.center import ConfigCenter

DEFAULT_CONFIG_DIR = Path("config")


@lru_cache(maxsize=4)
def load_integrations_registry(config_dir: str | Path = DEFAULT_CONFIG_DIR) -> dict[str, Any]:
    """Load config/integrations.yaml (metadata only, no secrets)."""
    center = ConfigCenter(config_dir)
    return center.load("integrations")


def integrations_secrets(config_dir: str | Path = DEFAULT_CONFIG_DIR) -> list[dict[str, Any]]:
    reg = load_integrations_registry(config_dir)
    return list(reg.get("secrets") or [])


def integrations_paths(config_dir: str | Path = DEFAULT_CONFIG_DIR) -> dict[str, Any]:
    reg = load_integrations_registry(config_dir)
    return dict(reg.get("paths") or {})


def integrations_public_services(config_dir: str | Path = DEFAULT_CONFIG_DIR) -> list[dict[str, Any]]:
    reg = load_integrations_registry(config_dir)
    return list(reg.get("public_services") or [])


def clear_integrations_cache() -> None:
    load_integrations_registry.cache_clear()
