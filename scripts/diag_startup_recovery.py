"""Read-only diagnostic: run the sanctioned mainnet startup recovery and dump
the reconciliation detail (venue vs OMS) plus flat-state probes. No orders.
"""

from __future__ import annotations

from decimal import Decimal

from sigforge.application.factory import build_live_app
from sigforge.application.trading_runtime import run_trading_startup_recovery
from sigforge.core.config.binance_env import BinanceEnvironment


def main() -> int:
    app = build_live_app(
        config_dir="config/pilot",
        data_dir="pilot_data",
        environment=BinanceEnvironment.MAINNET,
        confirm_live=True,
    )
    result = run_trading_startup_recovery(app, venue_connected=True)
    print("=== startup recovery result ===")
    for k, v in result.items():
        print(f"{k}: {v}")
    recon = result.get("reconciliation") or result.get("reconciliation_report")
    if recon is not None:
        print("=== reconciliation detail ===")
        for attr in ("findings", "local_sizes", "venue_sizes", "local_orders", "venue_orders", "local_fills", "venue_fills"):
            val = getattr(recon, attr, None)
            if val:
                print(f"{attr}: {val}")

    print("=== flat-state probes ===")
    pipeline = getattr(app, "pipeline", None)
    exchange = getattr(pipeline, "exchange", None)
    oms = getattr(pipeline, "oms", None)
    symbols = list(getattr(getattr(app, "settings", None), "symbols", []) or [])
    for symbol in symbols:
        pos = exchange.fetch_position_size(symbol)
        reg = len(exchange.fetch_open_orders(symbol) or [])
        algo = len(exchange.fetch_open_conditional_orders(symbol) or [])
        print(f"{symbol}: venue_pos={pos} regular={reg} algo={algo}")
    repo = getattr(oms, "repository", None)
    if repo is not None:
        print("oms open positions:", len(repo.list_open_positions() or []))
        print("oms open orders:", len(repo.list_open_orders() or []))
    return 0 if result.get("truth_verified") else 1


if __name__ == "__main__":
    raise SystemExit(main())
