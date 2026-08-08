#!/usr/bin/env python3
"""Verify Binance USDT-M futures environment API keys (profile-driven, Phase 2a).

Usage:
  python scripts/p0_validate_testnet.py --env demo
  python scripts/p0_validate_testnet.py --env testnet  # DEPRECATED / fail-closed
  python scripts/p0_validate_testnet.py --env mainnet (read-only balance)

Environment profile drives both credential source and endpoint; demo/testnet
never fall back to BINANCE_API_KEY.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--env",
        choices=["mainnet", "demo", "testnet"],
        default="demo",
        help="Binance environment (default demo; testnet deprecated/fail-closed)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)

    from sigforge.core.config.binance_env import (
        BinanceEnvironmentProfile,
        resolve_binance_environment,
        validate_environment_consistency,
    )
    from sigforge.core.exchange.ccxt_factory import (
        create_binance_futures_testnet_exchange,
    )
    from sigforge.core.secrets.provider import BinanceCredentialProvider

    environment = resolve_binance_environment(args.env)
    profile = BinanceEnvironmentProfile.for_environment(environment)
    provider = BinanceCredentialProvider()
    try:
        creds = provider.get_credentials(environment)
    except Exception as exc:  # noqa: BLE001
        print(f"ERROR: credentials missing for {environment.value!r}: {exc}")
        return 1
    validate_environment_consistency(
        environment,
        endpoint=profile.endpoint,
        credential_source=creds.source,
        confirm_live=True,  # read-only probe; live gate is for trading startup
    )
    print(
        f"env={environment.value} endpoint={profile.endpoint} "
        f"credential_source={creds.source} fingerprint={creds.fingerprint}"
    )

    exchange = create_binance_futures_testnet_exchange(
        api_key=creds.api_key,
        api_secret=creds.api_secret,
        environment=environment,
    )

    try:
        markets = exchange.load_markets()
        print(f"OK: load_markets linear={len(markets)}")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: load_markets - {exc}")
        print(f"Hint: check credentials for {environment.value!r} at {profile.endpoint}")
        return 1

    try:
        balance = exchange.fetch_balance()
        usdt = balance.get("USDT") or balance.get("total", {}).get("USDT")
        print(f"OK: fetch_balance USDT={usdt}")
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: fetch_balance - {exc}")
        print("Hint: -2015 = wrong key, IP whitelist, or permission")
        print(f"  1. Create key for {environment.value!r} at the matching portal")
        print("  2. Disable IP whitelist or add current egress IP")
        return 1

    print(f"{environment.value} API keys look valid.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
