#!/usr/bin/env python3
"""Native Testnet Soak entry — isolated config/data (OV-03C).

Do NOT use default ``sig-forge trade --testnet`` with ``config/sigforge.yaml``
for the 14-day soak: that profile still defaults to freqtrade + flags OFF.

Day0 / Restart (Mandatory) — run recovery before first trade::

    sig-forge admin native-recovery --mode demo --config-dir config/soak_demo --data-dir data/soak_demo --all-symbols

Then::
    python scripts/native_soak_trade.py BTC/USDT
    python scripts/native_soak_trade.py BTC/USDT --confirm
    python scripts/native_soak_trade.py BTC/USDT --dry-run

This wraps TradeService on ``build_demo_app(config_dir=config/soak_demo,
data_dir=data/soak_demo)``. HITL still applies unless ``--confirm`` /
auto_confirm_modes (soak profile keeps auto_confirm empty).
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOAK_CONFIG = ROOT / "config" / "soak_demo"
SOAK_DATA = ROOT / "data" / "soak_demo"


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="Native Testnet Soak trade entry (OV-03C)")
    p.add_argument("symbol", nargs="?", default="BTC/USDT")
    p.add_argument("--confirm", action="store_true", help="Auto-confirm approval (ops use)")
    p.add_argument("--dry-run", action="store_true", help="Analyze/preflight only")
    p.add_argument("--json", action="store_true")
    p.add_argument("--profile", default="live_credible")
    p.add_argument(
        "--config-dir",
        type=Path,
        default=SOAK_CONFIG,
        help="Soak config dir (default: config/soak_demo)",
    )
    p.add_argument(
        "--data-dir",
        type=Path,
        default=SOAK_DATA,
        help="Soak data/ledger dir (default: data/soak_demo)",
    )
    return p.parse_args()


async def _main() -> int:
    args = _parse_args()
    if not (args.config_dir / "sigforge.yaml").is_file():
        print(f"FAIL: missing soak config {args.config_dir / 'sigforge.yaml'}", file=sys.stderr)
        return 2

    # Load .env (LLM / provider keys and other non-pydantic consumers) before
    # building the app; the canonical CLI and API already do this, but this
    # standalone soak entry did not, which made live-preflight report
    # "OPENAI_API_KEY / LLM_API_KEY not set" even though .env contains them.
    from sigforge.core.config.bootstrap import bootstrap_env

    bootstrap_env(env_file=ROOT / ".env")

    from sigforge.application.factory import build_demo_app
    from sigforge.application.trade_service import TradeService
    from sigforge.application.production_evidence import build_production_evidence_provider

    app = build_demo_app(config_dir=args.config_dir, data_dir=args.data_dir)
    pipe = app.pipeline
    assert pipe is not None
    print(
        "SOAK_RUNTIME",
        {
            "mode": app.mode,
            "backend": app.settings.execution.backend,
            "adapter": type(pipe.oms.exchange).__name__,
            "signal_bridge": pipe.signal_bridge,
            "oms_lifecycle_v0": app.settings.execution.oms_lifecycle_v0,
            "native_alpha_projection_v0": app.settings.execution.native_alpha_projection_v0,
            "require_ft_health": app.settings.alpha.ops_gate.require_ft_health,
            "config_dir": str(args.config_dir),
            "data_dir": str(app.data_dir),
        },
    )
    if pipe.signal_bridge is not None or app.settings.execution.backend != "native":
        print("FAIL: not on Native OMS path", file=sys.stderr)
        return 3

    service = TradeService(app)
    result = await service.trade(
        args.symbol,
        auto_confirm=args.confirm,
        dry_run=args.dry_run,
        profile=args.profile,
        evidence_provider=build_production_evidence_provider(app, horizon=6),
    )
    if args.json:
        import json

        payload = {
            "message": result.message,
            "trace_id": result.trace_id,
            "order_success": bool(result.order and result.order.success),
            "order_id": getattr(result.order, "order_id", None) if result.order else None,
            "internal_order_id": getattr(result.order, "internal_order_id", None)
            if result.order
            else None,
            "exchange_order_id": getattr(result.order, "exchange_order_id", None)
            if result.order
            else None,
        }
        print(json.dumps(payload, ensure_ascii=False))
    else:
        print(result.message or "(no message)")
        if result.order is not None:
            print(
                "order",
                result.order.success,
                getattr(result.order, "order_id", None),
                getattr(result.order, "internal_order_id", None),
                getattr(result.order, "exchange_order_id", None),
            )
    return 0 if (args.dry_run or (result.order and result.order.success) or result.proposal) else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(_main()))
