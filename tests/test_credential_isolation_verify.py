"""Production Hardening Task 7: credential isolation verification (read-only).

The verifier must prove, without printing secrets, that the target live
profile resolves credentials only from its own environment sources and that
its evidence output never contains key/secret values.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

spec = importlib.util.spec_from_file_location(
    "credential_isolation_verify", ROOT / "scripts" / "credential_isolation_verify.py"
)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def _provider_with(environ: dict, dotenv_path=None):
    from sigforge.core.secrets.provider import BinanceCredentialProvider

    return BinanceCredentialProvider(environ=environ, dotenv_path=dotenv_path)


def test_verify_requires_no_secret_leak(tmp_path) -> None:
    """Evidence must never contain the key/secret values (booleans/lengths only)."""
    provider = _provider_with(
        {
            "BINANCE_MAINNET_API_KEY": "sk-live-0123456789abcdef",
            "BINANCE_MAINNET_API_SECRET": "secret-live-fedcba9876543210",
        },
        dotenv_path=ROOT / ".env.does-not-exist",
    )
    out = tmp_path / "evidence.json"
    ev = mod.verify_credential_isolation(credential_provider=provider, out=out)
    assert ev["verdict"] == "PASS"
    assert ev["resolved"] is True
    assert ev["resolved_source"] == "BINANCE_MAINNET_API_KEY"
    assert ev["source_allowed"] is True
    assert ev["cross_env_fallback"] is False
    assert ev["evidence_contains_secret"] is False
    serialized = json.dumps(ev)
    assert "sk-live-0123456789abcdef" not in serialized
    assert "secret-live-fedcba9876543210" not in serialized
    assert out.exists()
    assert "sk-live-0123456789abcdef" not in out.read_text(encoding="utf-8")


def test_verify_reports_legacy_mainnet_source_as_allowed() -> None:
    """Legacy BINANCE_API_KEY/SECRET is an allowed mainnet source (no failure)."""
    provider = _provider_with(
        {
            "BINANCE_API_KEY": "legacy-key-abc123",
            "BINANCE_API_SECRET": "legacy-secret-xyz789",
        },
        dotenv_path=ROOT / ".env.does-not-exist",
    )
    ev = mod.verify_credential_isolation(credential_provider=provider)
    assert ev["verdict"] == "PASS"
    assert ev["resolved_source"] == "BINANCE_API_KEY"
    assert ev["source_allowed"] is True


def test_verify_fail_closed_when_credentials_missing() -> None:
    """Missing credentials must fail closed, not silently pass."""
    provider = _provider_with({}, dotenv_path=ROOT / ".env.does-not-exist")
    ev = mod.verify_credential_isolation(credential_provider=provider)
    assert ev["verdict"] == "FAIL"
    assert ev["resolved"] is False
    assert ev["mode"] == "read_only"


def test_verify_never_returns_secret_values() -> None:
    """Output fields are restricted to booleans, lengths and fingerprints."""
    provider = _provider_with(
        {
            "BINANCE_MAINNET_API_KEY": "sk-live-0123456789abcdef",
            "BINANCE_MAINNET_API_SECRET": "secret-live-fedcba9876543210",
        },
        dotenv_path=ROOT / ".env.does-not-exist",
    )
    ev = mod.verify_credential_isolation(credential_provider=provider)
    assert isinstance(ev["key_length"], int)
    assert isinstance(ev["secret_length"], int)
    assert isinstance(ev["key_fingerprint"], str) and len(ev["key_fingerprint"]) == 16
    assert json.dumps(ev).count("sk-live-0123456789abcdef") == 0
