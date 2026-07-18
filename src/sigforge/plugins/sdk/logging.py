from __future__ import annotations

import logging


def get_plugin_logger(plugin_id: str) -> logging.Logger:
    """Return a logger namespaced as ``plugin.<id>``."""
    return logging.getLogger(f"plugin.{plugin_id}")
