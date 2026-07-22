"""Configuration validation errors."""

from __future__ import annotations


class ConfigurationError(ValueError):
    """Invalid SigForge configuration detected at startup."""


def validate_recovery_risk_guard_interlock(
    *,
    recovery_v0: bool,
    risk_guard_v0: bool,
    mode: str,
) -> None:
    """Fail-closed recovery requires RiskGuard on testnet/live execution paths."""
    if not recovery_v0:
        return
    if mode not in {"testnet", "live"}:
        return
    if risk_guard_v0:
        return
    raise ConfigurationError(
        "recovery_v0=true on testnet/live requires risk_guard_v0=true: "
        "PositionSync fail-closed is enforced via RiskGuard; "
        "risk_guard_v0=false would bypass opens_blocked checks"
    )
