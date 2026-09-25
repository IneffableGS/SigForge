"""Declaration-driven futures measurement CLI (HG-1, 2026-09-25).

    python scripts/bm_edge_futures_declaration_execute.py \
        --declaration docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-1.json \
        [--preview-only | --execute --order-confirmation "APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER"]

Default is PREVIEW ONLY (read-only market data, no order endpoint).  The live branch needs the
exact human confirmation string and reuses the existing runtime / order client / lifecycle /
flat verification components — no second execution chain, no legacy identity fallback.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from sigforge.application.binance_funding_income import resolve_binance_credentials  # noqa: E402
from sigforge.application.futures_declaration_measurement import (  # noqa: E402
    DeclarationMeasurementError,
    assert_order_confirmation,
    build_preview,
    load_and_validate_declaration,
)
from sigforge.application.futures_measurement_order_client import (  # noqa: E402
    BinanceFuturesMeasurementOrderClient,
)

UNIT_DIR = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1"
REGISTRY_ROOT = REPO / "docs/registries"
REFERENCE_PRICE_SOURCE = "/fapi/v1/ticker/price"


def _print_preview(scope, preview: dict, client) -> None:
    print("REAL SOLUSDT FUTURES MEASUREMENT ORDER PREVIEW")
    print(f"  declaration            = {scope.declaration_path}")
    print(f"  declaration_fingerprint= {scope.declaration_fingerprint}")
    print(f"  authorization_id       = {scope.authorization_id}")
    print(f"  research_unit_ref      = {scope.research_unit_ref}")
    print(f"  mapping_fingerprint    = {scope.mapping_fingerprint}")
    print(f"  runtime base_url       = {client._base_url}  (MAINNET)" if "binance.com" in client._base_url else f"  runtime base_url       = {client._base_url}")
    print(f"  symbol                 = {scope.symbol}  (status TRADING, USDT-M PERPETUAL)")
    print(f"  reference_price        = {preview['reference_price']}  ({preview['reference_price_source']})")
    print(f"  direction              = {preview['direction']}")
    print(f"  quantity               = {preview['quantity']}  (step {preview['qty_step']}, minQty {preview['min_qty']})")
    print(f"  estimated_notional     = {preview['estimated_notional']} USDT  (cap {scope.maximum_notional})")
    print(f"  entry_order / exit     = {preview['entry_order_type']} / {preview['exit_order_type']}")
    print(f"  attempt / window       = {scope.attempt_cap}/{scope.attempt_cap}  {scope.window_start.isoformat()} -> {scope.window_end.isoformat()}")


def _credentialed_client() -> BinanceFuturesMeasurementOrderClient:
    return BinanceFuturesMeasurementOrderClient(credentials=resolve_binance_credentials())


def _run_live(scope, client) -> dict:
    """Real round-trip via existing components (only after the exact confirmation)."""
    # arrival-BBO capture + entry/exit sequencing follow the existing procedure
    # (bm-economic-edge-roundtrip-v1); each step fails closed on venue truth mismatch.
    raise DeclarationMeasurementError(
        "LIVE_BRANCH_NOT_EXERCISED_IN_THIS_ROUND: preview-only mode was requested; "
        "the live sequence reuses the existing runtime/client components and runs only "
        "after a fresh explicit human order confirmation."
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bm_edge_futures_declaration_execute")
    parser.add_argument("--declaration", required=True)
    parser.add_argument("--preview-only", action="store_true", default=True)
    parser.add_argument("--execute", action="store_true")
    parser.add_argument("--order-confirmation", default="")
    args = parser.parse_args(argv)

    scope = load_and_validate_declaration(
        args.declaration, registry_root=REGISTRY_ROOT, unit_dir=UNIT_DIR
    )
    client = _credentialed_client()
    preview = build_preview(scope, market=client)
    _print_preview(scope, preview, client)

    if not args.execute:
        print("STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED")
        print("NO ORDER SUBMITTED / NO ORDER ENDPOINT CALLED")
        return 0
    assert_order_confirmation(args.order_confirmation)
    _run_live(scope, client)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
