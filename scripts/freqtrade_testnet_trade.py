#!/usr/bin/env python3
"""Freqtrade testnet launcher: bundled leverage tiers + passthrough CLI args."""
from __future__ import annotations

import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUNDLED_TIERS = ROOT / "freqtrade/user_data/binance_leverage_tiers.json"


def _patch_binance_leverage_tiers() -> None:
    from freqtrade.enums import TradingMode
    from freqtrade.exchange import binance as binance_mod
    from freqtrade.misc import json_load

    original = binance_mod.Binance.load_leverage_tiers

    def load_leverage_tiers(self):  # type: ignore[no-untyped-def]
        if self.trading_mode == TradingMode.FUTURES:
            ex_cfg = self._config.get("exchange", {})
            use_bundled = ex_cfg.get("use_bundled_leverage_tiers") or ex_cfg.get("sandbox")
            if use_bundled and BUNDLED_TIERS.is_file():
                logging.getLogger(__name__).info(
                    "SigForge: using bundled leverage tiers (%s)", BUNDLED_TIERS
                )
                with BUNDLED_TIERS.open(encoding="utf-8") as handle:
                    return json_load(handle)
        return original(self)

    binance_mod.Binance.load_leverage_tiers = load_leverage_tiers  # type: ignore[method-assign]


def main() -> int:
    if not BUNDLED_TIERS.is_file():
        print(f"ERROR: missing {BUNDLED_TIERS}; run: python scripts/freqtrade_copy_leverage_tiers.py")
        return 1
    _patch_binance_leverage_tiers()
    from freqtrade.main import main as ft_main

    sys.argv = ["freqtrade", *sys.argv[1:]]
    return ft_main()


if __name__ == "__main__":
    raise SystemExit(main())
