from sigforge.plugins.catalog import catalog_rows
from sigforge.plugins.host import PluginHost
from sigforge.plugins.sdk.manifest import PluginManifest


def test_catalog_rows_equals_host_list():
    host = PluginHost(engine_version="0.6.0")
    host.register(
        PluginManifest(
            plugin_id="heuristic",
            version="1.0.0",
            binds_engine="forecast",
            tier=0,
            permissions=["compute.run"],
        ),
        factory=lambda: object(),
    )
    assert catalog_rows(host) == host.list()
