import pytest
from sigforge.plugins.compatibility import CompatibilityError, check_compatibility
from sigforge.plugins.sdk.manifest import PluginManifest


def test_engine_version_mismatch():
    m = PluginManifest(
        plugin_id="x",
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["compute.run"],
        engine_version_range="99.0.0",
    )
    with pytest.raises(CompatibilityError):
        check_compatibility(m, engine_version="0.6.0", contract_version="1")
