"""BM-EDGE-FUTURES-ROUNDTRIP-1 — Economic Sample #1 offline assembly.

READ-ONLY recovery + assembly of the already-executed real round-trip
(entry orderId 8389766283306704781 / exit orderId 8389766283306711340).
This script submits NO order and touches nothing on the venue beyond signed
read queries: order status, userTrades, positionRisk, funding income.
"""

from __future__ import annotations

import json
import sys
import time
from decimal import Decimal
from pathlib import Path

from sigforge.application.bbo_live_collector import MAX_STALENESS_MS, VENUE
from sigforge.application.bbo_truth import DEFAULT_BBO_DB, ArrivalBboStore
from sigforge.application.binance_funding_income import (
    BinanceFundingIncomeAdapter,
    resolve_binance_credentials,
)
from sigforge.application.futures_account_scope import (
    CANONICAL_ACCOUNT_SCOPE_APPROVED,
    account_scope_evidence,
    canonical_binding_from_record,
)
from sigforge.application.futures_measurement_lifecycle import (
    FuturesMeasurementAuthorization,
    futures_measurement_lifecycle,
)
from sigforge.application.futures_measurement_order_client import (
    BinanceFuturesMeasurementOrderClient,
)
from sigforge.application.futures_measurement_runtime import (
    FuturesMeasurementRuntime,
)
from sigforge.application.futures_preflight import (
    FuturesReadOnlyAccountClient,
    PositionRiskReader,
    collect_account_facts,
)
from sigforge.application.futures_provenance import (
    bind_trade_fill_arrival,
    futures_funding_provenance,
    futures_hedge_flat_verification,
)
from sigforge.contracts.canonical_serialization import canonical_timestamp
from sigforge.contracts.futures_measurement import (
    MeasurementIdentity,
    OrderAcknowledgement,
    OrderSubmission,
    TradeFill,
)
from sigforge.contracts.research_run import compute_research_run_id

UNIT_DIR = Path("docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1")
EVIDENCE_DIR = UNIT_DIR / "evidence"
SYMBOL = "ETHUSDT"
SCOPE_REF = "FUT-ACCT-SCOPE-1"
ENTRY_ORDER_ID = 8389766283306704781
EXIT_ORDER_ID = 8389766283306711340
ENTRY_CLIENT_ID = "BM1-E"  # venue acks echo the recorded client ids
EXIT_CLIENT_ID = "BM1-X"


def _log(message: str) -> None:
    print(f"[assemble] {message}", flush=True)


def _artifact(name: str) -> dict:
    return json.loads((UNIT_DIR / name).read_text(encoding="utf-8"))


def _iso_ms(ms: int) -> str:
    return datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc).isoformat()


def main() -> int:
    identity_binding = _artifact("identity_binding.json")
    authorization_record = _artifact("authorization.json")
    t4 = _artifact("t4_final_declaration.json")
    binding_record = _artifact("account_scope_binding.json")

    credentials = resolve_binance_credentials()
    if credentials is None:
        _log("ABORT: CREDENTIALS_MISSING")
        return 1
    client = BinanceFuturesMeasurementOrderClient(credentials=credentials)

    # -- read-only venue truth: order status + fills -------------------------
    orders: dict[str, dict] = {}
    fills: dict[str, TradeFill] = {}
    venue_rows: dict[str, dict] = {}
    for role, order_id in (("entry", ENTRY_ORDER_ID), ("exit", EXIT_ORDER_ID)):
        order = client._signed_get("/fapi/v1/order", {"symbol": SYMBOL, "orderId": order_id})
        if not isinstance(order, dict) or order.get("status") != "FILLED":
            _log(f"ABORT: {role} order not FILLED: {order}")
            return 1
        rows = client.fetch_user_trades(symbol=SYMBOL, order_id=order_id)
        if len(rows) != 1:
            _log(f"ABORT: {role} has {len(rows)} trade rows (no synthesis possible)")
            return 1
        row = rows[0]
        venue_rows[role] = row
        orders[role] = order
        fills[role] = TradeFill(
            fill_id=str(row["id"]),
            order_id=str(row["orderId"]),
            symbol=str(row["symbol"]),
            side=str(row["side"]).upper(),
            position_side=str(row["positionSide"]).upper(),
            quantity=Decimal(str(row["qty"])),
            price=Decimal(str(row["price"])),
            venue_timestamp=_iso_ms(int(row["time"])),
            local_timestamp=_iso_ms(int(row["time"])),
            commission_amount=Decimal(str(row["commission"])),
            commission_asset=str(row["commissionAsset"]),
        )
    entry, exit = fills["entry"], fills["exit"]
    _log(f"entry fill: id={entry.fill_id} qty={entry.quantity} price={entry.price} fee={entry.commission_amount}{entry.commission_asset}")
    _log(f"exit fill:  id={exit.fill_id} qty={exit.quantity} price={exit.price} fee={exit.commission_amount}{exit.commission_asset}")

    # -- account scope + protocol (fresh read-only facts) --------------------
    facts, _ = collect_account_facts(FuturesReadOnlyAccountClient(credentials=credentials))
    canonical = canonical_binding_from_record(binding_record)
    if canonical is None or not CANONICAL_ACCOUNT_SCOPE_APPROVED:
        _log("ABORT: ACCOUNT_SCOPE_GATE_CLOSED")
        return 1
    evidence = account_scope_evidence(facts=facts, canonical=canonical)
    if not evidence.proven:
        _log(f"ABORT: ACCOUNT_SCOPE_UNPROVEN {evidence.reasons}")
        return 1

    # -- HEDGE flat verification (read-only) ---------------------------------
    reader = PositionRiskReader(FuturesReadOnlyAccountClient(credentials=credentials))
    flat_outcome = futures_hedge_flat_verification(
        reader, symbol=SYMBOL, position_side=entry.position_side, observed_at_utc=_iso_ms(int(time.time() * 1000))
    )
    if not flat_outcome.flat:
        _log(f"ABORT: POSITION_NOT_FLAT {flat_outcome.reasons}")
        return 1
    _log("flat: FLAT (symbol+positionSide verified)")

    # -- funding provenance over [entry, exit) -------------------------------
    funding_outcome = futures_funding_provenance(
        symbol=SYMBOL,
        entry_ts_utc=canonical_timestamp(entry.venue_timestamp),
        exit_ts_utc=canonical_timestamp(exit.venue_timestamp),
        account_scope=SCOPE_REF,
        adapter=BinanceFundingIncomeAdapter(
            client=client, symbol=SYMBOL, account_scope=SCOPE_REF, real_venue=True
        ),
    )
    if funding_outcome.provenance is None:
        _log(f"ABORT: FUNDING_PROVENANCE_INVALID {funding_outcome.reasons}")
        return 1
    _log(f"funding: {funding_outcome.status} amount={funding_outcome.provenance.amount_usdt}")

    # -- arrival-BBO binding from the persisted capture store ----------------
    store = ArrivalBboStore(DEFAULT_BBO_DB)
    entry_bound = bind_trade_fill_arrival(
        entry, store=store, leg_role="ENTRY", arrival_ts_utc=entry.venue_timestamp,
        entry_notional=entry.quantity * entry.price, venue=VENUE,
        max_staleness_ms=MAX_STALENESS_MS,
    )
    exit_bound = bind_trade_fill_arrival(
        exit, store=store, leg_role="EXIT", arrival_ts_utc=exit.venue_timestamp,
        entry_notional=exit.quantity * exit.price, venue=VENUE,
        max_staleness_ms=MAX_STALENESS_MS,
    )
    all_observations = {o.observation_id: o for o in store.iter_all()}
    entry_obs = all_observations.get(entry_bound.arrival_bbo_observation_id)
    exit_obs = all_observations.get(exit_bound.arrival_bbo_observation_id)
    if entry_obs is None or exit_obs is None:
        missing = "entry" if entry_obs is None else "exit"
        _log(f"ABORT: ARRIVAL_BBO_{missing.upper()}_MISSING_OR_STALE (sample NOT COMPLETE)")
        _log(f"entry_bound_id={entry_bound.arrival_bbo_observation_id!r} exit_bound_id={exit_bound.arrival_bbo_observation_id!r}")
        return 1
    _log(f"entry arrival BBO: {entry_obs.observation_id} bid={entry_obs.bid} ask={entry_obs.ask} received={entry_obs.received_at_utc}")
    _log(f"exit arrival BBO:  {exit_obs.observation_id} bid={exit_obs.bid} ask={exit_obs.ask} received={exit_obs.received_at_utc}")

    # -- COMPLETE-only sample assembly ---------------------------------------
    runtime = FuturesMeasurementRuntime(
        filters={SYMBOL: client.fetch_venue_filter(SYMBOL)},
        real_measurement_authorized=True,
    )
    submission_entry = OrderSubmission(
        client_order_id=str(orders["entry"].get("clientOrderId") or ENTRY_CLIENT_ID),
        symbol=entry.symbol, side=entry.side, position_side=entry.position_side,
        quantity=entry.quantity, submitted_at=entry.venue_timestamp,
    )
    ack_entry = OrderAcknowledgement(
        client_order_id=submission_entry.client_order_id,
        exchange_order_id=str(orders["entry"]["orderId"]),
        acknowledged_at=_iso_ms(int(orders["entry"].get("updateTime", 0))),
    )
    submission_exit = OrderSubmission(
        client_order_id=str(orders["exit"].get("clientOrderId") or EXIT_CLIENT_ID),
        symbol=exit.symbol, side=exit.side, position_side=exit.position_side,
        quantity=exit.quantity, submitted_at=exit.venue_timestamp,
    )
    ack_exit = OrderAcknowledgement(
        client_order_id=submission_exit.client_order_id,
        exchange_order_id=str(orders["exit"]["orderId"]),
        acknowledged_at=_iso_ms(int(orders["exit"].get("updateTime", 0))),
    )
    runtime.reconcile_fill(submission_entry, ack_entry, entry_bound)
    runtime.reconcile_fill(submission_exit, ack_exit, exit_bound)

    measurement_identity = MeasurementIdentity(
        research_unit_ref=identity_binding["research_unit_ref"],
        lock_sha256=identity_binding["lock_sha256"],
        dataset_identity_fingerprint=identity_binding["dataset_identity_fingerprint"],
        hypothesis_identity_fingerprint=identity_binding["hypothesis_identity_fingerprint"],
    )
    lifecycle = futures_measurement_lifecycle(
        runtime=runtime,
        authorization=FuturesMeasurementAuthorization.from_approved_record(authorization_record),
        identity=measurement_identity,
        facts=facts,
        canonical_scope=canonical,
    )
    outcome = lifecycle.evaluate(
        entry=entry_bound, exit=exit_bound,
        funding=funding_outcome.provenance, flat=flat_outcome.verification,
    )
    if not outcome.complete:
        _log(f"ABORT: SAMPLE_BLOCKED {outcome.reasons}")
        return 1
    sample = outcome.sample
    research_run_id = compute_research_run_id(
        run_kind="RESEARCH_DECLARATION",
        research_unit_ref=identity_binding["research_unit_ref"],
        lock_sha256=identity_binding["lock_sha256"],
        dataset_identity_fingerprint=identity_binding["dataset_identity_fingerprint"],
        hypothesis_identity_fingerprint=identity_binding["hypothesis_identity_fingerprint"],
        economic_unit_version="hg09-economic-unit-v1",
    )
    sequence = runtime.build_sequence(samples=[sample], research_run_id=research_run_id)

    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "kind": "futures_economic_sample_1_execution_truth",
        "version": "sample1-execution-v1",
        "recovery_note": (
            "Round-trip executed live (2026-09-23T12:42:25/26Z); the live session's"
            " in-memory receive timestamps were lost to an offline assembly bug."
            " All evidence here is re-read read-only from the venue and the"
            " persisted arrival-BBO store; binding uses the venue trade time"
            " (real, sub-second before the lost local receive time). No order"
            " was retried, resubmitted or newly created."
        ),
        "research_unit_ref": identity_binding["research_unit_ref"],
        "authorization_id": authorization_record["authorization_id"],
        "account_scope_ref": SCOPE_REF,
        "measurement_window": {
            "window_start_utc": t4["canonical_scope"]["window_start_utc"],
            "window_end_utc": t4["canonical_scope"]["window_end_utc"],
            "t4_fingerprint": t4["t4_fingerprint"],
        },
        "gate": "HUMAN_GATE_2026-09-23",
        "orders_created": 2,
        "retries": 0,
        "real_measurement_authorized": True,
        "real_trading_eligible": False,
        "symbol": SYMBOL,
        "entry": {
            "order": orders["entry"],
            "ack": json.loads(ack_entry.model_dump_json()),
            "submission": json.loads(submission_entry.model_dump_json()),
            "fill": json.loads(entry_bound.model_dump_json()),
            "venue_trade_row": venue_rows["entry"],
            "arrival_bbo": {
            "observation_id": entry_obs.observation_id,
                "bid_price": str(entry_obs.bid),
                "ask_price": str(entry_obs.ask),
                "received_at_utc": entry_obs.received_at_utc,
                "observed_at_utc": entry_obs.observed_at_utc,
                "slippage_usdt": str(entry_bound.arrival_slippage_usdt),
            },
        },
        "exit": {
            "order": orders["exit"],
            "ack": json.loads(ack_exit.model_dump_json()),
            "submission": json.loads(submission_exit.model_dump_json()),
            "fill": json.loads(exit_bound.model_dump_json()),
            "venue_trade_row": venue_rows["exit"],
            "arrival_bbo": {
                "observation_id": exit_obs.observation_id,
                "bid_price": str(exit_obs.bid),
                "ask_price": str(exit_obs.ask),
                "received_at_utc": exit_obs.received_at_utc,
                "observed_at_utc": exit_obs.observed_at_utc,
                "slippage_usdt": str(exit_bound.arrival_slippage_usdt),
            },
        },
        "funding": funding_outcome.to_payload(),
        "flat": flat_outcome.to_payload(),
        "economic_sample": json.loads(sample.model_dump_json()),
        "canonical_sequence": sequence.canonical_payload(),
        "research_run_id": research_run_id,
        "research_result_status": "BLOCKED_PENDING_HYPOTHESIS_MAPPING_REGISTRATION",
    }
    out_path = EVIDENCE_DIR / "sample1.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _log(f"evidence written: {out_path}")
    _log(f"sample: state={sample.state} entry_notional={sample.entry_notional} net_bps={sample.net_bps}")
    _log("EconomicSample #1 = COMPLETE; STOP")
    return 0


if __name__ == "__main__":
    from datetime import datetime, timezone

    sys.exit(main())
