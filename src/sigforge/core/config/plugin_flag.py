"""SIGFORGE_PLUGIN_HOST override of ``plugins.host_enabled`` (config concern; ``plugins.flag`` re-exports it)."""

from __future__ import annotations

from collections.abc import Mapping


def resolve_plugin_host_enabled(
    settings_host_enabled: bool,
    *,
    environ: Mapping[str, str] | None = None,
) -> bool:
    import os

    env = environ if environ is not None else os.environ
    raw = env.get("SIGFORGE_PLUGIN_HOST")
    if raw is not None and str(raw).strip() != "":
        v = str(raw).strip().lower()
        if v in {"0", "false", "no", "off"}:
            return False
        if v in {"1", "true", "yes", "on"}:
            return True
        raise ValueError(f"invalid SIGFORGE_PLUGIN_HOST={raw!r}")
    return bool(settings_host_enabled)
