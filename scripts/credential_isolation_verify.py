"""Credential isolation verification (read-only, no secrets in output).

Verifies that the target live profile's credential resolution:
  * binds to the MAINNET environment (no demo/testnet fallback);
  * resolves from an allowed mainnet credential source;
  * never appears in logs/evidence (only booleans, lengths, fingerprints).

No network, no orders, no mutation. This is an audit-grade evidence generator:
live credential drills remain REQUIRES_SANCTIONED_LIVE_EXECUTION.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sigforge.core.config.binance_env import (  # noqa: E402
    BinanceEnvironment,
    BinanceEnvironmentProfile,
)
from sigforge.core.secrets.provider import (  # noqa: E402
    BinanceCredentialProvider,
)


def verify_credential_isolation(
    *,
    environment: BinanceEnvironment = BinanceEnvironment.MAINNET,
    credential_provider=None,
    out: Path | None = None,
) -> dict:
    """Resolve the target environment's credentials and audit isolation.

    Returns a sanitized evidence dict: booleans, source names, lengths and a
    public key fingerprint only. Secret values are never included, and the
    serialized output is checked for accidental leakage (fail-closed).
    """

    provider = credential_provider or BinanceCredentialProvider(
        dotenv_path=ROOT / ".env"
    )
    profile = BinanceEnvironmentProfile.for_environment(environment)

    resolved = False
    creds = None
    error: str | None = None
    try:
        creds = provider.get_credentials(environment)
        resolved = True
    except Exception as exc:  # noqa: BLE001 - fail-closed on any resolution error
        error = f"{type(exc).__name__}: {exc}"

    if creds is not None:
        source = creds.source
        source_allowed = source in profile.credential_sources
        cross_env_fallback = not source_allowed
        key_fingerprint = creds.fingerprint
        key_length = len(creds.api_key)
        secret_length = len(creds.api_secret)
    else:
        source = None
        source_allowed = False
        cross_env_fallback = False
        key_fingerprint = ""
        key_length = 0
        secret_length = 0

    verdict_ok = bool(resolved and source_allowed and not cross_env_fallback)
    evidence = {
        "module": "credential_isolation_verify",
        "mode": "read_only",
        "environment": environment.value,
        "endpoint": profile.endpoint,
        "allowed_sources": list(profile.credential_sources),
        "verdict": "PASS" if verdict_ok else "FAIL",
        "resolved": resolved,
        "resolved_source": source,
        "source_allowed": source_allowed,
        "cross_env_fallback": cross_env_fallback,
        "key_fingerprint": key_fingerprint,
        "key_length": key_length,
        "secret_length": secret_length,
        "error": error,
        "evidence_contains_secret": False,
        "note": (
            "Read-only audit: no secrets stored, no network/orders. "
            "Live credential isolation drills remain "
            "REQUIRES_SANCTIONED_LIVE_EXECUTION."
        ),
    }

    # Safety net: if any future field ever embeds a secret value, fail closed.
    if creds is not None:
        serialized = json.dumps(evidence, sort_keys=True)
        if creds.api_key in serialized or creds.api_secret in serialized:
            evidence["evidence_contains_secret"] = True
            evidence["verdict"] = "FAIL"

    if out is not None:
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(
            json.dumps(evidence, indent=2, sort_keys=True), encoding="utf-8"
        )
    return evidence


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only credential isolation verification (no secrets printed)."
    )
    parser.add_argument(
        "--out",
        default=str(
            ROOT
            / "docs/audits/2026-08-30-credential-isolation-verification/evidence.json"
        ),
    )
    parser.add_argument("--env", default="mainnet")
    args = parser.parse_args()
    environment = BinanceEnvironment[args.env.upper()]
    evidence = verify_credential_isolation(
        environment=environment, out=Path(args.out)
    )
    print(json.dumps(evidence, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
