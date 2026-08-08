"""CredentialProvider for exchange environments (audit-approved Phase 1b).

The provider is the single place that resolves *which* environment variable
holds a credential pair. It never guesses and never falls back across
environments:

- demo     -> BINANCE_DEMO_API_KEY / BINANCE_DEMO_API_SECRET only
- testnet  -> BINANCE_TESTNET_API_KEY / BINANCE_TESTNET_API_SECRET only
- mainnet  -> BINANCE_MAINNET_* preferred, legacy BINANCE_* compatible

This removes the old implicit precedence where ``load_dotenv(override=False)``
and pydantic env-var precedence could let a Windows user-level Mainnet key
shadow the ``.env`` Demo key.
"""

from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Mapping

from sigforge.core.config.binance_env import (
    BinanceEnvironment,
    BinanceEnvironmentProfile,
    DeprecatedTestnetError,
)


class CredentialNotFoundError(ValueError):
    """Required credentials for the environment are missing (fail-closed)."""


@dataclass(frozen=True)
class BinanceCredential:
    api_key: str
    api_secret: str
    environment: BinanceEnvironment
    source: str

    @property
    def fingerprint(self) -> str:
        return fingerprint_api_key(self.api_key)


def fingerprint_api_key(api_key: str) -> str:
    """Stable public audit identifier: SHA-256 of the API key, first 16 hex."""

    if not api_key:
        return ""
    return hashlib.sha256(api_key.encode("utf-8")).hexdigest()[:16]


def _value_from_env(
    source: str,
    environ: Mapping[str, str],
) -> str:
    return str(environ.get(source, "") or "").strip()


class BinanceCredentialProvider:
    """Resolve Binance credentials for one explicit environment.

    The provider owns source resolution: process environment variables first,
    then the ``.env`` file for keys that are absent from the process env. This
    is an explicit merge — it never relies on ``load_dotenv(override=False)``
    implicit precedence, and it never falls back across environments
    (demo/testnet never read ``BINANCE_API_KEY``).

    ``environ`` / ``dotenv_path`` are injectable for tests.
    """

    def __init__(
        self,
        environ: Mapping[str, str] | None = None,
        dotenv_path: str | Path | None = None,
    ) -> None:
        self._environ = dict(environ) if environ is not None else dict(os.environ)
        if dotenv_path is None:
            dotenv_path = Path(".env")
        if dotenv_path:
            self._merge_dotenv(Path(dotenv_path))

    def _merge_dotenv(self, path: Path) -> None:
        """Merge a .env file into the effective env for missing keys only."""
        if not path.is_file():
            return
        try:
            from dotenv import dotenv_values
        except ImportError:  # pragma: no cover - dotenv is a core dependency
            return
        try:
            values = dotenv_values(str(path))
        except Exception:  # noqa: BLE001 - malformed .env must not crash startup
            return
        for key, value in values.items():
            if not key or value is None:
                continue
            if key not in self._environ or not str(self._environ.get(key, "")).strip():
                self._environ[key] = str(value)

    def fingerprint(self, api_key: str) -> str:
        return fingerprint_api_key(api_key)

    def get_credentials(
        self,
        environment: BinanceEnvironment,
    ) -> BinanceCredential:
        if environment is BinanceEnvironment.TESTNET:
            raise DeprecatedTestnetError(
                "classic Binance Futures Testnet (testnet.binancefuture.com) "
                "is retired and fail-closed: no credential fallback is "
                "performed; use --env demo as the test environment"
            )
        profile = BinanceEnvironmentProfile.for_environment(environment)
        key_source, secret_source = self._resolve_sources(profile)
        api_key = _value_from_env(key_source, self._environ)
        api_secret = _value_from_env(secret_source, self._environ)
        if not api_key or not api_secret:
            raise CredentialNotFoundError(
                f"credentials missing for Binance environment "
                f"{environment.value!r}: set {key_source} / {secret_source} "
                "(no cross-environment fallback; demo/testnet never read "
                "BINANCE_API_KEY)"
            )
        return BinanceCredential(
            api_key=api_key,
            api_secret=api_secret,
            environment=environment,
            source=key_source,
        )

    def _resolve_sources(
        self,
        profile: BinanceEnvironmentProfile,
    ) -> tuple[str, str]:
        # Preferred explicit sources first.
        if _value_from_env(profile.api_key_source, self._environ) and _value_from_env(
            profile.secret_source, self._environ
        ):
            return profile.api_key_source, profile.secret_source
        # Mainnet-only legacy compatibility (Windows user-level env / .env).
        if (
            profile.legacy_api_key_source
            and profile.legacy_secret_source
            and _value_from_env(profile.legacy_api_key_source, self._environ)
            and _value_from_env(profile.legacy_secret_source, self._environ)
        ):
            return profile.legacy_api_key_source, profile.legacy_secret_source
        # Deterministic preferred source names for the missing-credential error.
        return profile.api_key_source, profile.secret_source
