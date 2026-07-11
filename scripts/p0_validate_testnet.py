#!/usr/bin/env python3
"""Verify Binance USDT-M futures testnet API keys (.env → testnet.binancefuture.com)."""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sigforge.core.config.settings import load_env_settings  # noqa: E402
from sigforge.core.exchange.ccxt_factory import (  # noqa: E402
    create_binance_futures_testnet_exchange,
)


def main() -> int:
    env = load_env_settings()
    if not env.is_configured:
        print("ERROR: set BINANCE_API_KEY / BINANCE_API_SECRET in .env")
        return 1

    exchange = create_binance_futures_testnet_exchange(
        api_key=env.api_key,
        api_secret=env.api_secret,
    )

    try:
        markets = exchange.load_markets()
        print(f"OK: load_markets linear={len(markets)}")
    except Exception as exc:
        print(f"FAIL: load_markets — {exc}")
        print("Hint: use keys from https://testnet.binancefuture.com/ (not mainnet / spot testnet)")
        return 1

    try:
        balance = exchange.fetch_balance()
        usdt = balance.get("USDT") or balance.get("total", {}).get("USDT")
        print(f"OK: fetch_balance USDT={usdt}")
    except Exception as exc:
        print(f"FAIL: fetch_balance — {exc}")
        print("Hint: -2015 = wrong key, IP whitelist, or futures testnet permission")
        print("  1. Create key at https://testnet.binancefuture.com/")
        print("  2. Disable IP whitelist for testnet, or add current egress IP")
        print("  3. Re-run: python scripts/p0_sync_ft_keys.py")
        return 1

    print("Testnet API keys look valid for P0.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
