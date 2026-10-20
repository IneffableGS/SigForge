"""Binance multi-environment profile isolation (audit-approved design).

Covers Phase 1a (Environment enum / profile / endpoint / loader / validation)
and Phase 1b (CredentialProvider source isolation + fingerprint).
"""

from __future__ import annotations

import pytest

from sigforge.core.config.binance_env import (
    BinanceEnvironment,
    BinanceEnvironmentProfile,
    EnvironmentValidationError,
    resolve_binance_environment,
    validate_environment_consistency,
)
from sigforge.core.secrets.provider import (
    BinanceCredentialProvider,
    CredentialNotFoundError,
)


# ---------------------------------------------------------------------------
# Phase 1a: Environment enum / profiles / endpoints
# ---------------------------------------------------------------------------


def test_three_independent_environment_profiles():
    for env in (BinanceEnvironment.MAINNET, BinanceEnvironment.DEMO, BinanceEnvironment.TESTNET):
        profile = BinanceEnvironmentProfile.for_environment(env)
        assert isinstance(profile, BinanceEnvironmentProfile)
        assert profile.environment is env
        assert profile.api_key_source != profile.secret_source
        # Demo/Testnet never share mainnet legacy sources.
        if env is not BinanceEnvironment.MAINNET:
            assert "BINANCE_API_KEY" not in (profile.api_key_source, profile.secret_source)
            assert profile.allow_live is False


def test_endpoint_mapping_is_explicit():
    assert BinanceEnvironmentProfile.for_environment(BinanceEnvironment.MAINNET).endpoint == (
        "https://fapi.binance.com"
    )
    assert BinanceEnvironmentProfile.for_environment(BinanceEnvironment.DEMO).endpoint == (
        "https://demo-fapi.binance.com"
    )
    assert BinanceEnvironmentProfile.for_environment(BinanceEnvironment.TESTNET).endpoint == (
        "https://testnet.binancefuture.com"
    )


def test_mainnet_profile_requires_live_safety_gate():
    mainnet = BinanceEnvironmentProfile.for_environment(BinanceEnvironment.MAINNET)
    assert mainnet.allow_live is True
    assert mainnet.live_safety_gate is True


def test_demo_and_testnet_profiles_are_distinct():
    demo = BinanceEnvironmentProfile.for_environment(BinanceEnvironment.DEMO)
    testnet = BinanceEnvironmentProfile.for_environment(BinanceEnvironment.TESTNET)
    assert demo.endpoint != testnet.endpoint
    assert demo.api_key_source != testnet.api_key_source
    assert demo.api_key_source == "BINANCE_DEMO_API_KEY"
    assert testnet.api_key_source == "BINANCE_TESTNET_API_KEY"


def test_resolve_binance_environment_explicit():
    assert resolve_binance_environment("mainnet") is BinanceEnvironment.MAINNET
    assert resolve_binance_environment("demo") is BinanceEnvironment.DEMO
    assert resolve_binance_environment("testnet") is BinanceEnvironment.TESTNET


def test_resolve_binance_environment_legacy_mode_alias():
    assert resolve_binance_environment("live", legacy_mode=True) is BinanceEnvironment.MAINNET
    assert resolve_binance_environment("testnet", legacy_mode=True) is BinanceEnvironment.TESTNET


def test_resolve_unknown_environment_raises():
    with pytest.raises(EnvironmentValidationError):
        resolve_binance_environment("unknown")


def test_resolve_empty_environment_fail_closed():
    with pytest.raises(EnvironmentValidationError):
        resolve_binance_environment("")


# ---------------------------------------------------------------------------
# Phase 1a: validation rules
# ---------------------------------------------------------------------------


def test_validate_demo_credential_demo_endpoint_passes():
    validate_environment_consistency(
        BinanceEnvironment.DEMO,
        endpoint="https://demo-fapi.binance.com",
        credential_source="BINANCE_DEMO_API_KEY",
    )


def test_validate_mainnet_credential_mainnet_endpoint_passes_with_confirm():
    validate_environment_consistency(
        BinanceEnvironment.MAINNET,
        endpoint="https://fapi.binance.com",
        credential_source="BINANCE_MAINNET_API_KEY",
        confirm_live=True,
    )


def test_validate_demo_with_mainnet_credential_fails():
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(
            BinanceEnvironment.DEMO,
            endpoint="https://demo-fapi.binance.com",
            credential_source="BINANCE_MAINNET_API_KEY",
        )


def test_validate_mainnet_with_demo_credential_fails():
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(
            BinanceEnvironment.MAINNET,
            endpoint="https://fapi.binance.com",
            credential_source="BINANCE_DEMO_API_KEY",
        )


def test_validate_demo_with_mainnet_endpoint_fails():
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(
            BinanceEnvironment.DEMO,
            endpoint="https://fapi.binance.com",
            credential_source="BINANCE_DEMO_API_KEY",
        )


def test_validate_mainnet_with_demo_endpoint_fails():
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(
            BinanceEnvironment.MAINNET,
            endpoint="https://demo-fapi.binance.com",
            credential_source="BINANCE_MAINNET_API_KEY",
            confirm_live=True,
        )


def test_validate_mainnet_without_confirm_fails():
    with pytest.raises(EnvironmentValidationError):
        validate_environment_consistency(
            BinanceEnvironment.MAINNET,
            endpoint="https://fapi.binance.com",
            credential_source="BINANCE_MAINNET_API_KEY",
            confirm_live=False,
        )


def test_validate_demo_does_not_require_confirm():
    validate_environment_consistency(
        BinanceEnvironment.DEMO,
        endpoint="https://demo-fapi.binance.com",
        credential_source="BINANCE_DEMO_API_KEY",
        confirm_live=False,
    )


def test_validate_testnet_is_retired_fail_closed():
    from sigforge.core.config.binance_env import DeprecatedTestnetError

    with pytest.raises(DeprecatedTestnetError):
        validate_environment_consistency(
        BinanceEnvironment.TESTNET,
        endpoint="https://testnet.binancefuture.com",
        credential_source="BINANCE_TESTNET_API_KEY",
        confirm_live=False,
    )


# ---------------------------------------------------------------------------
# Phase 1b: CredentialProvider
# ---------------------------------------------------------------------------


def test_demo_provider_uses_demo_source_only(monkeypatch, tmp_path):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "demo-key-123")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "demo-secret-456")
    # Hermetic: never merge the developer's real .env (cwd default).
    creds = BinanceCredentialProvider(
        dotenv_path=tmp_path / "absent.env"
    ).get_credentials(BinanceEnvironment.DEMO)
    assert creds.api_key == "demo-key-123"
    assert creds.api_secret == "demo-secret-456"
    assert creds.source == "BINANCE_DEMO_API_KEY"


def test_demo_provider_never_falls_back_to_legacy_mainnet(monkeypatch):
    # Windows user-level Mainnet env exists, but Demo source is absent:
    # must FAIL CLOSED, never read BINANCE_API_KEY.
    monkeypatch.setenv("BINANCE_API_KEY", "mainnet-key")
    monkeypatch.setenv("BINANCE_API_SECRET", "mainnet-secret")
    monkeypatch.delenv("BINANCE_DEMO_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_DEMO_API_SECRET", raising=False)
    import tempfile
    from pathlib import Path

    empty_dotenv = Path(tempfile.mkdtemp()) / "empty.env"
    with pytest.raises(CredentialNotFoundError):
        BinanceCredentialProvider(dotenv_path=empty_dotenv).get_credentials(
            BinanceEnvironment.DEMO
        )


def test_testnet_provider_is_retired_no_fallback(monkeypatch):
    from sigforge.core.config.binance_env import DeprecatedTestnetError

    monkeypatch.setenv("BINANCE_API_KEY", "mainnet-key")
    monkeypatch.setenv("BINANCE_API_SECRET", "mainnet-secret")
    monkeypatch.delenv("BINANCE_TESTNET_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_TESTNET_API_SECRET", raising=False)
    import tempfile
    from pathlib import Path

    empty_dotenv = Path(tempfile.mkdtemp()) / "empty.env"
    with pytest.raises(DeprecatedTestnetError):
        BinanceCredentialProvider(dotenv_path=empty_dotenv).get_credentials(
            BinanceEnvironment.TESTNET
        )


def test_mainnet_provider_supports_legacy_source(monkeypatch, tmp_path):
    monkeypatch.setenv("BINANCE_API_KEY", "legacy-mainnet-key")
    monkeypatch.setenv("BINANCE_API_SECRET", "legacy-mainnet-secret")
    monkeypatch.delenv("BINANCE_MAINNET_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_MAINNET_API_SECRET", raising=False)
    # Hermetic: never merge the developer's real .env (cwd default).
    creds = BinanceCredentialProvider(
        dotenv_path=tmp_path / "absent.env"
    ).get_credentials(BinanceEnvironment.MAINNET)
    assert creds.api_key == "legacy-mainnet-key"
    assert creds.source == "BINANCE_API_KEY"


def test_mainnet_provider_prefers_explicit_mainnet_source(monkeypatch, tmp_path):
    monkeypatch.setenv("BINANCE_MAINNET_API_KEY", "explicit-mainnet-key")
    monkeypatch.setenv("BINANCE_MAINNET_API_SECRET", "explicit-mainnet-secret")
    monkeypatch.setenv("BINANCE_API_KEY", "legacy-mainnet-key")
    monkeypatch.setenv("BINANCE_API_SECRET", "legacy-mainnet-secret")
    # Hermetic: never merge the developer's real .env (cwd default).
    creds = BinanceCredentialProvider(
        dotenv_path=tmp_path / "absent.env"
    ).get_credentials(BinanceEnvironment.MAINNET)
    assert creds.api_key == "explicit-mainnet-key"
    assert creds.source == "BINANCE_MAINNET_API_KEY"


def test_credential_fingerprint_is_sha16():
    import hashlib

    provider = BinanceCredentialProvider()
    fp = provider.fingerprint("AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA")
    expected = hashlib.sha256(
        "AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA".encode()
    ).hexdigest()[:16]
    assert fp == expected
    assert len(fp) == 16


def test_missing_credentials_fail_closed(monkeypatch):
    monkeypatch.delenv("BINANCE_DEMO_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_DEMO_API_SECRET", raising=False)
    import tempfile
    from pathlib import Path

    empty_dotenv = Path(tempfile.mkdtemp()) / "empty.env"
    with pytest.raises(CredentialNotFoundError):
        BinanceCredentialProvider(dotenv_path=empty_dotenv).get_credentials(
            BinanceEnvironment.DEMO
        )


def test_credential_error_does_not_leak_secret(monkeypatch):
    monkeypatch.setenv("BINANCE_API_KEY", "super-secret-mainnet-key")
    monkeypatch.setenv("BINANCE_API_SECRET", "super-secret-mainnet-secret")
    monkeypatch.delenv("BINANCE_DEMO_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_DEMO_API_SECRET", raising=False)
    import tempfile
    from pathlib import Path

    empty_dotenv = Path(tempfile.mkdtemp()) / "empty.env"
    with pytest.raises(CredentialNotFoundError) as excinfo:
        BinanceCredentialProvider(dotenv_path=empty_dotenv).get_credentials(
            BinanceEnvironment.DEMO
        )
    msg = str(excinfo.value)
    assert "super-secret-mainnet-key" not in msg
    assert "super-secret-mainnet-secret" not in msg


def test_provider_merges_dotenv_for_standalone_callers(tmp_path, monkeypatch):
    """Provider must resolve .env directly (no reliance on load_dotenv)."""
    monkeypatch.delenv("BINANCE_DEMO_API_KEY", raising=False)
    monkeypatch.delenv("BINANCE_DEMO_API_SECRET", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        "BINANCE_DEMO_API_KEY=dotenv-demo-key\n"
        "BINANCE_DEMO_API_SECRET=dotenv-demo-secret\n",
        encoding="utf-8",
    )
    creds = BinanceCredentialProvider(dotenv_path=env_file).get_credentials(
        BinanceEnvironment.DEMO
    )
    assert creds.api_key == "dotenv-demo-key"
    assert creds.source == "BINANCE_DEMO_API_KEY"


def test_provider_process_env_wins_over_dotenv(tmp_path, monkeypatch):
    monkeypatch.setenv("BINANCE_DEMO_API_KEY", "process-demo-key")
    monkeypatch.setenv("BINANCE_DEMO_API_SECRET", "process-demo-secret")
    env_file = tmp_path / ".env"
    env_file.write_text(
        "BINANCE_DEMO_API_KEY=dotenv-demo-key\n"
        "BINANCE_DEMO_API_SECRET=dotenv-demo-secret\n",
        encoding="utf-8",
    )
    creds = BinanceCredentialProvider(dotenv_path=env_file).get_credentials(
        BinanceEnvironment.DEMO
    )
    assert creds.api_key == "process-demo-key"
