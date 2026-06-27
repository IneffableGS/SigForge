#!/usr/bin/env python3
"""Copy Freqtrade bundled binance_leverage_tiers.json into user_data."""
from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DST = ROOT / "freqtrade/user_data/binance_leverage_tiers.json"


def main() -> int:
    import freqtrade.exchange.binance as binance_mod

    src = Path(binance_mod.__file__).parent / "binance_leverage_tiers.json"
    if not src.is_file():
        print(f"ERROR: freqtrade bundled tiers not found: {src}")
        return 1
    DST.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, DST)
    print(f"OK: copied to {DST.relative_to(ROOT)} ({DST.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
