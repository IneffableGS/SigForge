"""Declaration-driven futures measurement CLI (HG-1, 2026-09-25).

    python scripts/bm_edge_futures_declaration_execute.py \
        --declaration docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-1.json \
        [--preview-only | --execute --order-confirmation "APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER"]

Default is PREVIEW ONLY (read-only market data, no order endpoint).  The live branch needs the
exact human confirmation string (checked BEFORE any credential/network work) and then hands
control to the ONE canonical application runner
(``application.futures_declaration_measurement.run_measurement``), which owns the entire live
sequence: arrival-BBO capture, entry/exit submission through the measurement order client,
F1 fill projection, F2 pre-order schema probe, F3 protective flatten, funding/flat
verification, the lifecycle sample and the append-only evidence record.

This script is thin orchestration only: it assembles collaborators and the evidence sink.  It
contains no order logic, no direction logic, no risk logic, no flatten logic, no fill
projection and no BBO logic, and it never becomes a second execution chain.  The legacy
sample1 chain (``scripts/bm_edge_futures_sample1_execute.py``, BM-AUTH-2) is never used here.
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
    run_measurement,
)
from sigforge.application.futures_measurement_evidence import persist_evidence  # noqa: E402
from sigforge.application.futures_measurement_attempt_store import (  # noqa: E402
    FuturesMeasurementAttemptStore,
)
from sigforge.application.futures_measurement_order_client import (  # noqa: E402
    BinanceFuturesMeasurementOrderClient,
)

UNIT_DIR = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1"
REGISTRY_ROOT = REPO / "docs/registries"
ACCOUNT_SCOPE_BINDING = UNIT_DIR / "account_scope_binding.json"
REFERENCE_PRICE_SOURCE = "/fapi/v1/ticker/price"

#: Bounded capture upper limit; the round-trip stop signal ends the capture as soon as the
#: exit leg is bound, so one window always covers entry -> exit (Option A).
CAPTURE_SECONDS_MAX = 120.0
POLL_DEADLINE_S = 30.0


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


def _canonical_account_scope() -> str:
    """The approved canonical account-scope ref (funding attribution + evidence)."""
    import json

    from sigforge.application.futures_account_scope import canonical_binding_from_record

    record = json.loads(ACCOUNT_SCOPE_BINDING.read_text(encoding="utf-8"))
    binding = canonical_binding_from_record(record)
    if binding is None:
        raise DeclarationMeasurementError("ACCOUNT_SCOPE_BINDING_INVALID")
    return str(binding.account_scope_ref)


def _run_live(scope, client, *, confirmation: str, credentials=None) -> dict:
    """Run the ONE authorized real round-trip, through the canonical runner only."""
    import asyncio

    from sigforge.application.binance_funding_income import BinanceFundingIncomeAdapter
    from sigforge.application.futures_preflight import (
        FuturesReadOnlyAccountClient,
        PositionRiskReader,
    )

    credentials = credentials or getattr(client, "_credentials", None)
    scope_ref = _canonical_account_scope()
    attempt_store = FuturesMeasurementAttemptStore(scope.research_unit_ref)
    result = asyncio.run(
        run_measurement(
            scope,
            client=client,
            credentials=credentials,
            confirmation=confirmation,
            account_scope=scope_ref,
            capture_seconds=CAPTURE_SECONDS_MAX,
            poll_deadline_s=POLL_DEADLINE_S,
            position_reader=PositionRiskReader(
                FuturesReadOnlyAccountClient(credentials=credentials)
            ),
            funding_adapter=BinanceFundingIncomeAdapter(
                client=client,
                symbol=scope.symbol,
                account_scope=scope_ref,
                real_venue=True,
            ),
            evidence_recorder=lambda record: persist_evidence(
                scope.research_unit_ref, record
            ),
            attempt_store=attempt_store,
        )
    )
    return {
        "research_run_id": result.research_run_id,
        "attempt_id": result.attempt_id,
        "attempt_ledger": str(attempt_store.path),
        "sample_state": getattr(result.sample, "state", ""),
        "evidence_path": result.evidence_path,
        "entry_fill_id": getattr(result.entry_fill, "fill_id", ""),
        "exit_fill_id": getattr(result.exit_fill, "fill_id", ""),
    }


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

    if args.execute:
        # The human gate comes FIRST: no credentials, no network, no preview before it.
        assert_order_confirmation(args.order_confirmation)
        credentials = resolve_binance_credentials()
        client = BinanceFuturesMeasurementOrderClient(credentials=credentials)
        try:
            summary = _run_live(
                scope, client, confirmation=args.order_confirmation, credentials=credentials
            )
        except DeclarationMeasurementError as exc:
            # a denied replay, a persistence failure or an unresolved exposure is a
            # reported failure - never a silent success
            print(f"MEASUREMENT FAILED: {exc}")
            return 2
        print("REAL SOLUSDT FUTURES MEASUREMENT EXECUTION")
        for key, value in summary.items():
            print(f"  {key} = {value}")
        return 0

    client = _credentialed_client()
    preview = build_preview(scope, market=client)
    _print_preview(scope, preview, client)
    print("STATE B — REAL ORDER HUMAN CONFIRMATION REQUIRED")
    print("NO ORDER SUBMITTED / NO ORDER ENDPOINT CALLED")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
