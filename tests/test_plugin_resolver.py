import pytest
from sigforge.plugins.resolver import CycleError, DependencyResolver
from sigforge.plugins.sdk.manifest import PluginManifest


def _m(pid, deps):
    return PluginManifest(
        plugin_id=pid,
        version="1.0.0",
        binds_engine="forecast",
        tier=0,
        permissions=["compute.run"],
        dependencies=deps,
    )


def test_cycle_rejected():
    r = DependencyResolver()
    with pytest.raises(CycleError):
        r.sort_activate_order([_m("a", ["b"]), _m("b", ["a"])])


def test_topo_order():
    r = DependencyResolver()
    order = r.sort_activate_order([_m("a", ["b"]), _m("b", [])])
    assert order.index("b") < order.index("a")
