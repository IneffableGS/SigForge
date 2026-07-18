from __future__ import annotations

from sigforge.plugins.sdk.manifest import PluginManifest


class CompatibilityError(ValueError):
    """Raised when a plugin manifest is incompatible with the host."""


def check_compatibility(
    manifest: PluginManifest,
    *,
    engine_version: str,
    contract_version: str,
) -> None:
    if manifest.contract_version not in {contract_version, "*"}:
        raise CompatibilityError("contract_version mismatch")
    rng = manifest.engine_version_range
    if rng not in {"*", engine_version}:
        raise CompatibilityError(f"engine_version {engine_version} not in {rng}")
