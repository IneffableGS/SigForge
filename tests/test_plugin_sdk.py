import pytest
from sigforge.plugins.sdk.manifest import PluginManifest
from sigforge.plugins.sdk.validator import PluginManifestError, validate_manifest


def _ok(**kwargs):
    base = dict(
        plugin_id="heuristic",
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["compute.run"],
    )
    base.update(kwargs)
    return PluginManifest(**base)


def test_valid_manifest_passes():
    validate_manifest(_ok())


def test_forever_denied_permission_rejected():
    m = _ok(permissions=["compute.run", "risk.hard_reject.override"])
    with pytest.raises(PluginManifestError, match="forever denied"):
        validate_manifest(m)


def test_tier3_rejects_decision_permission():
    m = _ok(tier=3, permissions=["alpha.decide"])
    with pytest.raises(PluginManifestError, match="tier"):
        validate_manifest(m)


def test_approval_grant_forever_denied():
    m = _ok(permissions=["approval.grant"])
    with pytest.raises(PluginManifestError, match="forever denied"):
        validate_manifest(m)
