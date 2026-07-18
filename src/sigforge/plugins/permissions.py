from __future__ import annotations

from sigforge.plugins.sdk.validator import FOREVER_DENIED as _FOREVER_DENIED

FOREVER_DENIED: frozenset[str] = _FOREVER_DENIED

ALLOW_BY_TIER: dict[int, frozenset[str]] = {
    0: frozenset({"compute.run"}),
    1: frozenset({"compute.run", "data.read.market"}),
    2: frozenset({"compute.run", "data.read.market", "adapter.external_io"}),
    3: frozenset({"compute.run", "data.read.market"}),
}


class PluginPermissionError(PermissionError):
    pass


def grant_permissions(
    requested: list[str],
    *,
    tier: int,
    binds_engine: str,
) -> frozenset[str]:
    _ = binds_engine  # reserved for future engine-scoped grants
    allow = ALLOW_BY_TIER.get(tier, frozenset())
    return (frozenset(requested) & allow) - FOREVER_DENIED


def assert_invoke_allowed(
    granted: frozenset[str],
    required: str,
    *,
    binds_engine: str,
    caller_role: str,
) -> None:
    if required not in granted:
        raise PluginPermissionError(f"permission not granted: {required}")
    if binds_engine == "execution" and caller_role != "execution_engine":
        raise PluginPermissionError(
            f"execution adapter requires caller_role=execution_engine, got {caller_role!r}"
        )
