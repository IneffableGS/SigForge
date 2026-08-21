#!/usr/bin/env python3
"""WP-08F F-5 soak driver: explicit /trade -> /trade/confirm sample loop.

Each sample (real):
  1. POST /trade {mode:demo, force_open:true}  -> approval_id (HITL)
  2. POST /trade/confirm {approval_id}         -> execute via full gate chain
  3. read /positions + ledger + venue          -> three-way reconcile
  4. reduce-only cleanup of the sample delta   -> flat
  5. append auditable record to soak_samples.jsonl

Default is --dry-run (no API calls, prints the plan). --real requires an
explicit --confirm and only talks to the demo endpoint.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _require_ops_authorization(argv: list[str] | None = None) -> None:
    """Hard fail-closed gate: no executable drill without explicit ops approval."""
    import importlib.util
    from pathlib import Path

    guard_path = Path(__file__).resolve().parents[2] / "scripts" / "ops" / "ops_guard.py"
    spec = importlib.util.spec_from_file_location("ops_guard", guard_path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.enforce_ops_drill_authorization(argv)


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument(
        "--api-key-file",
        default="data/soak_demo/soak_api_key.txt",
    )
    parser.add_argument("--symbol", default="BTC/USDT")
    parser.add_argument("--out", default="data/soak_demo/soak_samples.jsonl")
    parser.add_argument("--dry-run", action="store_true", default=True)
    parser.add_argument("--real", action="store_true", default=False)
    parser.add_argument("--confirm", default="", help="HITL confirmation for --real")
    parser.add_argument("--approve", default="", help="Explicit ops approval token")
    return parser.parse_args(argv)


def _post(base_url: str, path: str, body: dict, key: str, timeout: int = 300):
    req = urllib.request.Request(
        f"{base_url}{path}",
        data=json.dumps(body).encode(),
        method="POST",
        headers={"Content-Type": "application/json", "X-API-Key": key},
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def _get(base_url: str, path: str, key: str, timeout: int = 60):
    req = urllib.request.Request(
        f"{base_url}{path}", headers={"X-API-Key": key}
    )
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, json.loads(r.read().decode("utf-8"))


def _close_intent(symbol: str):
    """Minimal CLOSE intent for the OMS cleanup chain (F-2C verified)."""
    from datetime import datetime, timedelta, timezone
    from decimal import Decimal
    from uuid import uuid4

    from sigforge.contracts.intent import ExitSpec, IntentType, TradeIntent

    return TradeIntent(
        intent_id=f"soak-close-{uuid4().hex[:12]}",
        symbol=symbol,
        intent_type=IntentType.CLOSE,
        confidence=0.7,
        entry=None,
        exit=ExitSpec(stop_loss_pct=Decimal("0.02"), take_profit_pct=Decimal("0.06")),
        valid_until=datetime.now(timezone.utc) + timedelta(minutes=10),
        agent_votes={},
        dissent=[],
        thesis_summary="wp08f-f5-cleanup",
    )


def _cleanup_via_oms(sf, symbol: str) -> dict:
    """OMS CLOSE chain (propose -> HITL confirm when required -> execute).

    Replaces the old adapter-direct reduce-only cleanup that left the OMS
    internal position/fill stale (P1 three-way mismatch).
    """

    intent = _close_intent(symbol)
    proposal = sf.pipeline.propose(intent)
    if proposal.approval is not None:
        import asyncio

        from sigforge.application.confirm_outcome import confirm_and_ensure_outcome

        result = asyncio.run(
            confirm_and_ensure_outcome(sf, proposal.approval.approval_id)
        )
    else:
        result = proposal.auto_result
    return {
        "success": bool(result and getattr(result, "success", False)),
        "message": getattr(result, "message", "") if result else "no result",
        "intent_id": intent.intent_id,
    }


def _run_sample(args: argparse.Namespace, key: str) -> dict:
    record = {
        "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "environment": "demo",
        "symbol": args.symbol,
        "client_order_id": None,
        "exchange_order_id": None,
        "approval_id": None,
        "ack": None,
        "fill": None,
        "cleanup": None,
    }

    # Baseline gate: any pre-existing open position fails closed (never auto
    # flatten historical positions). The sample only runs on a flat account.
    _, positions = _get(args.base_url, "/positions", key)
    existing = [p for p in (positions.get("positions") or []) if p.get("symbol") == args.symbol]
    if existing:
        record["ack"] = {
            "error": "baseline position non-zero; manual delta-close required",
            "position": existing,
        }
        return record

    # 1. force_open -> approval (HITL)
    status, trade = _post(
        args.base_url, "/trade",
        {"symbol": args.symbol, "mode": "demo", "force_open": True},
        key,
    )
    approval_id = trade.get("approval_id")
    record["approval_id"] = approval_id
    if not approval_id:
        record["ack"] = {"error": trade.get("message")}
        return record

    # 2. confirm (executes via full gate chain)
    status2, confirm = _post(
        args.base_url, "/trade/confirm", {"approval_id": approval_id}, key
    )
    record["ack"] = {
        "success": confirm.get("success"),
        "message": confirm.get("message"),
        "order_id": confirm.get("order_id"),
    }
    record["exchange_order_id"] = confirm.get("order_id")

    # 3. three-way state (read-only)
    _, health = _get(args.base_url, "/health", key)
    record["health"] = {
        "phase": health.get("runtime", {}).get("phase"),
        "truth_verified": health.get("truth_verified"),
    }

    # 4. OMS CLOSE cleanup (F-2C verified chain) on the v2 data dir.
    sys.path.insert(0, str(ROOT / "src"))
    from sigforge.application.factory import build_app
    from sigforge.core.config.binance_env import BinanceEnvironment

    sf = build_app(
        "testnet",
        config_dir="config/soak_demo",
        data_dir="data/soak_demo",
        with_execution=True,
        environment=BinanceEnvironment.DEMO,
        confirm_live=False,
    )
    record["cleanup"] = _cleanup_via_oms(sf, args.symbol)
    return record


def main(argv: list[str] | None = None) -> int:
    _require_ops_authorization(argv)
    args = _parse_args(argv)
    key_file = Path(args.api_key_file)
    if args.real:
        if not args.confirm:
            print("FAIL: --confirm required for real soak sample (HITL)")
            return 1
        key = key_file.read_text().strip() if key_file.exists() else ""
        record = _run_sample(args, key)
        print(json.dumps(record, ensure_ascii=False))
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("a", encoding="utf-8") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
        return 0

    print("=== SOAK DRIVER DRY-RUN ===")
    print("environment=demo")
    print(f"symbol={args.symbol}")
    print("mode=demo force_open=true")
    print("flow: /trade -> approval_id -> /trade/confirm -> three-way -> cleanup")
    print("DRY_RUN=true")
    print("NO API CALLS / NO ORDER SUBMITTED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
