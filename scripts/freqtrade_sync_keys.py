#!/usr/bin/env python3
"""Copy Binance keys from .env into gitignored Freqtrade local config."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT / "src") not in sys.path:
    sys.path.insert(0, str(ROOT / "src"))

from sigforge.core.config.settings import load_env_settings  # noqa: E402

BASE = ROOT / "freqtrade/user_data/config/sigforge_testnet.json"
LOCAL = ROOT / "freqtrade/user_data/config/sigforge_testnet.local.json"


def main() -> int:
    env = load_env_settings()
    if not env.is_configured:
        print("ERROR: BINANCE_API_KEY / BINANCE_API_SECRET missing in .env")
        return 1
    if not BASE.exists():
        print(f"ERROR: base config not found: {BASE}")
        return 1

    data = json.loads(BASE.read_text(encoding="utf-8"))
    exchange = data.setdefault("exchange", {})
    exchange["key"] = env.api_key
    exchange["secret"] = env.api_secret
    exchange["sandbox"] = True
    LOCAL.write_text(json.dumps(data, indent=4) + "\n", encoding="utf-8")
    print(f"OK: wrote {LOCAL.relative_to(ROOT)} (gitignored)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
