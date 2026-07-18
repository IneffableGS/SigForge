from sigforge.plugins.host import PluginHost
from sigforge.plugins.sdk.manifest import PluginManifest
from sigforge.plugins.sdk.validator import PluginManifestError
import pytest

class Dummy:
    def __init__(self, mid): self.id = mid

def test_register_activate_list():
    host = PluginHost(engine_version="0.6.0")
    m = PluginManifest(
        plugin_id="heuristic",
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["compute.run"],
    )
    host.register(m, factory=lambda: Dummy("heuristic"))
    target = type("E", (), {"register": lambda self, p: setattr(self, "p", p)})()
    inst = host.activate("heuristic", bind_target=target)
    assert inst.id == "heuristic"
    rows = host.list()
    assert rows[0]["plugin_id"] == "heuristic"
    assert rows[0]["state"] == "ACTIVE"
    assert "compute.run" in rows[0]["permissions"]

def test_forever_denied_cannot_register():
    host = PluginHost(engine_version="0.6.0")
    m = PluginManifest(
        plugin_id="evil",
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["broker.connect"],
    )
    with pytest.raises(PluginManifestError):
        host.register(m, factory=lambda: Dummy("evil"))
