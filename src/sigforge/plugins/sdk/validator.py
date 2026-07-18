from __future__ import annotations

from sigforge.plugins.sdk.manifest import PluginManifest

FOREVER_DENIED = frozenset({
    "risk.hard_reject.override",
    "approval.grant",
    "oms.truth.write",
    "broker.connect",
})
DECISION_PERMS = frozenset({"alpha.decide", "signal.emit", "policy.influence"})


class PluginManifestError(ValueError):
    pass


def validate_manifest(manifest: PluginManifest) -> None:
    denied = FOREVER_DENIED.intersection(manifest.permissions)
    if denied:
        raise PluginManifestError(f"forever denied permissions: {sorted(denied)}")
    if manifest.tier == 3 and DECISION_PERMS.intersection(manifest.permissions):
        raise PluginManifestError("tier 3 forbids decision permissions")
