"""Binance multi-environment profiles (audit-approved Phase 1a).

Trading environment is a first-class configuration value, never inferred from
an endpoint or a boolean ``testnet`` flag. Three independent environments:

- ``mainnet``  -> fapi.binance.com          (LIVE, requires explicit confirm)
- ``demo``     -> demo-fapi.binance.com     (Demo Trading, isolated credentials)
- ``testnet``  -> testnet.binancefuture.com (Classic Testnet, LEGACY/DEPRECATED)

Fail-closed rules (see ``validate_environment_consistency``):
environment <-> credential source <-> endpoint must all match. No implicit
fallback, no guessing, no silently overriding one environment with another.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable


class EnvironmentValidationError(ValueError):
    """Environment / credential / endpoint consistency failure (fail-closed)."""


class DeprecatedTestnetError(EnvironmentValidationError):
    """Classic Binance Futures Testnet is retired and must fail closed.

    Raised whenever a caller resolves credentials, validates consistency or
    constructs an endpoint/exchange for ``BinanceEnvironment.TESTNET`` — even
    when a classic-testnet key pair is configured. No alias to demo and no
    fallback to any other credential source.
    """


class BinanceEnvironment(str, Enum):
    MAINNET = "mainnet"
    DEMO = "demo"
    TESTNET = "testnet"

    @classmethod
    def _missing_(cls, value: object) -> "BinanceEnvironment | None":
        # Case-insensitive resolution for CLI ergonomics.
        if isinstance(value, str):
            lowered = value.strip().lower()
            for member in cls:
                if member.value == lowered:
                    return member
        return None


@dataclass(frozen=True)
class BinanceEnvironmentProfile:
    """Explicit binding of environment -> endpoint -> credential sources -> safety."""

    environment: BinanceEnvironment
    label: str
    endpoint: str
    allow_live: bool
    live_safety_gate: bool
    api_key_source: str
    secret_source: str
    legacy_api_key_source: str | None = None
    legacy_secret_source: str | None = None
    deprecated: bool = False

    @property
    def credential_sources(self) -> tuple[str, ...]:
        sources = [self.api_key_source]
        if self.legacy_api_key_source:
            sources.append(self.legacy_api_key_source)
        return tuple(sources)

    @classmethod
    def for_environment(cls, environment: BinanceEnvironment) -> "BinanceEnvironmentProfile":
        try:
            return PROFILES[environment]
        except KeyError as exc:  # pragma: no cover - defensive
            raise EnvironmentValidationError(
                f"no profile registered for Binance environment {environment!r}"
            ) from exc


PROFILES: dict[BinanceEnvironment, BinanceEnvironmentProfile] = {
    BinanceEnvironment.MAINNET: BinanceEnvironmentProfile(
        environment=BinanceEnvironment.MAINNET,
        label="LIVE",
        endpoint="https://fapi.binance.com",
        allow_live=True,
        live_safety_gate=True,
        api_key_source="BINANCE_MAINNET_API_KEY",
        secret_source="BINANCE_MAINNET_API_SECRET",
        legacy_api_key_source="BINANCE_API_KEY",
        legacy_secret_source="BINANCE_API_SECRET",
        deprecated=False,
    ),
    BinanceEnvironment.DEMO: BinanceEnvironmentProfile(
        environment=BinanceEnvironment.DEMO,
        label="DEMO",
        endpoint="https://demo-fapi.binance.com",
        allow_live=False,
        live_safety_gate=False,
        api_key_source="BINANCE_DEMO_API_KEY",
        secret_source="BINANCE_DEMO_API_SECRET",
        deprecated=False,
    ),
    BinanceEnvironment.TESTNET: BinanceEnvironmentProfile(
        environment=BinanceEnvironment.TESTNET,
        label="CLASSIC_TESTNET",
        endpoint="https://testnet.binancefuture.com",
        allow_live=False,
        live_safety_gate=False,
        api_key_source="BINANCE_TESTNET_API_KEY",
        secret_source="BINANCE_TESTNET_API_SECRET",
        deprecated=True,  # LEGACY / DEPRECATED: keep for compatibility, removal deferred
    ),
}


_LEGACY_MODE_ALIASES: dict[str, BinanceEnvironment] = {
    "live": BinanceEnvironment.MAINNET,
    "testnet": BinanceEnvironment.TESTNET,
}


def resolve_binance_environment(
    env_name: str | None,
    *,
    legacy_mode: bool = False,
) -> BinanceEnvironment:
    """Resolve an explicit environment name (or legacy ``--mode`` alias).

    Never guesses. Missing / unknown values raise EnvironmentValidationError.
    """

    if env_name is None or not str(env_name).strip():
        raise EnvironmentValidationError(
            "Binance environment is required: specify --env mainnet | demo | testnet "
            "(no implicit default; never defaults to mainnet)"
        )
    if isinstance(env_name, BinanceEnvironment):
        return env_name
    value = str(env_name).strip().lower()
    try:
        return BinanceEnvironment(value)
    except ValueError:
        if legacy_mode and value in _LEGACY_MODE_ALIASES:
            return _LEGACY_MODE_ALIASES[value]
        raise EnvironmentValidationError(
            f"unknown Binance environment {env_name!r}; "
            "must be one of: mainnet, demo, testnet"
        ) from None


def _credential_source_matches_environment(
    environment: BinanceEnvironment,
    credential_source: str,
) -> bool:
    profile = BinanceEnvironmentProfile.for_environment(environment)
    allowed: set[str] = set(profile.credential_sources)
    if environment is BinanceEnvironment.MAINNET:
        # Legacy mainnet variables remain valid compatibility sources.
        allowed.update({"BINANCE_MAINNET_API_KEY", "BINANCE_API_KEY"})
    return credential_source in allowed


def validate_environment_consistency(
    environment: BinanceEnvironment,
    *,
    endpoint: str | None = None,
    credential_source: str | None = None,
    confirm_live: bool = False,
) -> None:
    """Fail-closed consistency check: environment <-> endpoint <-> credential source.

    Raises EnvironmentValidationError on any mismatch. Mainnet additionally
    requires an explicit live confirmation (never inferred from key presence
    or endpoint).
    """

    profile = BinanceEnvironmentProfile.for_environment(environment)

    if environment is BinanceEnvironment.TESTNET:
        raise DeprecatedTestnetError(
            "classic Binance Futures Testnet (testnet.binancefuture.com) is "
            "retired and fail-closed; use --env demo as the test environment "
            "(mainnet requires --confirm-live)"
        )

    if endpoint is not None and endpoint.rstrip("/") != profile.endpoint.rstrip("/"):
        raise EnvironmentValidationError(
            f"endpoint mismatch for environment {environment.value!r}: "
            f"got {endpoint!r}, expected {profile.endpoint!r}"
        )

    if credential_source is not None and not _credential_source_matches_environment(
        environment, credential_source
    ):
        raise EnvironmentValidationError(
            f"credential source mismatch for environment {environment.value!r}: "
            f"source {credential_source!r} is not allowed "
            f"(allowed: {', '.join(profile.credential_sources) or 'none'})"
        )

    if environment is BinanceEnvironment.MAINNET and not confirm_live:
        raise EnvironmentValidationError(
            "mainnet/live requires explicit confirmation: pass --confirm-live "
            "(detecting a mainnet API key or endpoint is NOT confirmation)"
        )


def iter_environments() -> Iterable[BinanceEnvironment]:
    return tuple(PROFILES)
