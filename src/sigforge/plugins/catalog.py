"""Plugin catalog placeholder — thin view over PluginHost.list()."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from sigforge.plugins.host import PluginHost


def catalog_rows(host: PluginHost) -> list[dict[str, Any]]:
    """Return catalog rows; identical to ``host.list()`` (no metrics enrichment)."""
    return host.list()
