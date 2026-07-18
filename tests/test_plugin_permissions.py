import pytest
from sigforge.plugins.permissions import (
    FOREVER_DENIED,
    assert_invoke_allowed,
    grant_permissions,
    PluginPermissionError,
)

def test_grant_strips_unknown_and_denied():
    granted = grant_permissions(
        ["compute.run", "risk.hard_reject.override", "not.a.real.perm"],
        tier=0,
        binds_engine="forecast",
    )
    assert "compute.run" in granted
    assert "risk.hard_reject.override" not in granted

def test_execution_adapter_rejects_non_execution_caller():
    granted = frozenset({"adapter.external_io"})
    with pytest.raises(PluginPermissionError, match="caller_role"):
        assert_invoke_allowed(
            granted,
            "adapter.external_io",
            binds_engine="execution",
            caller_role="research",
        )

def test_execution_adapter_allows_execution_engine():
    granted = frozenset({"adapter.external_io"})
    assert_invoke_allowed(
        granted,
        "adapter.external_io",
        binds_engine="execution",
        caller_role="execution_engine",
    )
