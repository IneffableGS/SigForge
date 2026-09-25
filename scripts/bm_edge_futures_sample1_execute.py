"""BM-EDGE-FUTURES-ROUNDTRIP-1 — Economic Sample #1 (Human Gate 2026-09-23).

ONE bounded real Futures round-trip, executed exactly once:

    bounded arrival-BBO capture -> MARKET HEDGE entry -> real fill
    -> MARKET HEDGE reduce-only exit -> real fill -> flat verification
    -> funding provenance -> COMPLETE-only EconomicSample -> CanonicalSequence.

Every gate is fail-closed. If any real evidence is missing the script stops and
writes no synthetic fallback. There is no retry of any order and no loop.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal, ROUND_DOWN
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
    DECLARED_PROTOCOL_METADATA,
    FuturesMeasurementAuthorization,
    futures_measurement_lifecycle,
)
from sigforge.application.futures_measurement_order_client import (
    BinanceFuturesMeasurementOrderClient,
    FuturesOrderClientError,
)
from sigforge.application.futures_measurement_runtime import (
    FuturesMeasurementRuntime,
    FuturesMeasurementRuntimeError,
)
from sigforge.application.futures_preflight import (
    FuturesReadOnlyAccountClient,
    PositionRiskReader,
    collect_account_facts,
    run_preflight,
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
)
from sigforge.contracts.research_run import compute_research_run_id
from sigforge.application.futures_account_scope import FuturesAccountFacts

UNIT_DIR = Path("docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1")
EVIDENCE_DIR = UNIT_DIR / "evidence"
UNIT = "BM-EDGE-FUTURES-ROUNDTRIP-1"
PROCEDURE = "bm-economic-edge-roundtrip-v1"
AUTH_ID = "BM-AUTH-2"
SCOPE_REF = "FUT-ACCT-SCOPE-1"
SYMBOL = "ETHUSDT"  # venue min notional 20 < BM-AUTH-2 max 50 (headroom)
MAX_NOTIONAL = Decimal("50")
CAPTURE_SECONDS = 90.0
POLL_SECONDS = 0.25
POLL_DEADLINE_S = 30.0


class Sample1Abort(RuntimeError):
    """Fail-closed abort: stop the sample, write no synthetic evidence."""


def _artifact(name: str) -> dict:
    return json.loads((UNIT_DIR / name).read_text(encoding="utf-8"))


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iso_ms(ms: int) -> str:
    return (
        datetime.fromtimestamp(int(ms) / 1000, tz=timezone.utc)
        .isoformat()
        .replace("+00:00", "Z")
    )


def _log(message: str) -> None:
    print(f"[sample1] {message}", flush=True)


def _check_window(now_iso: str, t4: dict) -> None:
    start = t4["canonical_scope"]["window_start_utc"]
    end = t4["canonical_scope"]["window_end_utc"]
    if not (start <= now_iso.replace("+00:00", "Z") < end):
        raise Sample1Abort(f"WINDOW_VIOLATION: {now_iso} outside [{start}, {end})")


def _quantity_for_notional(price: Decimal, step: Decimal) -> Decimal:
    raw = MAX_NOTIONAL / price
    units = (raw / step).to_integral_value(rounding=ROUND_DOWN)
    quantity = (units * step).quantize(step)
    if quantity <= 0 or quantity * price > MAX_NOTIONAL:
        raise Sample1Abort(f"QUANTITY_SIZING_FAILED: raw={raw} qty={quantity}")
    return quantity


def _await_fill(client: BinanceFuturesMeasurementOrderClient, symbol: str, order_id: int, deadline: float) -> list[dict]:
    """Poll userTrades for the order's fills (evidence collection, no retry)."""
    while time.monotonic() < deadline:
        rows = client.fetch_user_trades(symbol=symbol, order_id=order_id)
        filled = [row for row in rows if int(row.get("orderId", 0)) == order_id]
        if filled:
            return filled
        time.sleep(POLL_SECONDS)
    raise Sample1Abort(f"FILL_NOT_OBSERVED: order {order_id} produced no trade rows in time")


def _fill_from_row(row: dict, *, received_at: str) -> dict:
    return {
        "fill_id": str(row.get("id", "")),
        "order_id": str(row.get("orderId", "")),
        "symbol": str(row.get("symbol", "")),
        "side": str(row.get("side", "")).upper(),
        "position_side": str(row.get("positionSide", "")).upper(),
        "quantity": row.get("qty"),
        "price": row.get("price"),
        "venue_timestamp": _iso_ms(int(row.get("time", 0))),
        "local_timestamp": received_at,
        "commission_amount": row.get("commission"),
        "commission_asset": str(row.get("commissionAsset", "")),
    }


async def _run() -> dict:
    started = _now_iso()
    identity_binding = _artifact("identity_binding.json")
    authorization_record = _artifact("authorization.json")
    t4 = _artifact("t4_final_declaration.json")
    binding_record = _artifact("account_scope_binding.json")

    if t4["research_unit_ref"] != UNIT or t4["procedure_contract_version"] != PROCEDURE:
        raise Sample1Abort("IDENTITY_MISMATCH: t4 artifact does not bind this unit")

    credentials = resolve_binance_credentials()
    if credentials is None:
        raise Sample1Abort("CREDENTIALS_MISSING")
    client = BinanceFuturesMeasurementOrderClient(credentials=credentials)

    # -- preconditions: fresh account facts + account scope PROVEN -----------
    facts, _rows = collect_account_facts(
        FuturesReadOnlyAccountClient(credentials=credentials)
    )
    canonical = canonical_binding_from_record(binding_record)
    if canonical is None:
        raise Sample1Abort("ACCOUNT_SCOPE_BINDING_INVALID")
    if not CANONICAL_ACCOUNT_SCOPE_APPROVED:
        raise Sample1Abort("ACCOUNT_SCOPE_GATE_CLOSED")
    evidence = account_scope_evidence(facts=facts, canonical=canonical)
    if not evidence.proven:
        raise Sample1Abort(f"ACCOUNT_SCOPE_UNPROVEN: {evidence.reasons}")

    # -- protocol metadata must still match the observed account -------------
    facts_model = FuturesAccountFacts.from_mapping(facts)
    for field, declared in DECLARED_PROTOCOL_METADATA.items():
        observed = getattr(facts_model, field)
        if observed is None:
            raise Sample1Abort(f"PROTOCOL_UNOBSERVED:{field}")
        if field == "leverage":
            if int(observed) != int(declared):
                raise Sample1Abort(f"PROTOCOL_MISMATCH:{field}:{observed}!={declared}")
        elif str(observed).strip().upper() != str(declared).strip().upper():
            raise Sample1Abort(f"PROTOCOL_MISMATCH:{field}:{observed}!={declared}")

    # -- venue filter + sizing ----------------------------------------------
    venue_filter = client.fetch_venue_filter(SYMBOL)
    if venue_filter.status != "TRADING":
        raise Sample1Abort(f"SYMBOL_NOT_TRADING:{venue_filter.status}")
    reference_price = await asyncio.to_thread(client.fetch_reference_price, SYMBOL)
    quantity = _quantity_for_notional(reference_price, venue_filter.qty_step)
    if quantity < venue_filter.min_qty or quantity * reference_price < venue_filter.min_notional:
        raise Sample1Abort("VENUE_FILTER_PRECHECK_FAILED")
    _log(f"plan: {SYMBOL} qty={quantity} ref_price={reference_price} notional<={MAX_NOTIONAL}")

    # -- runtime + lifecycle assembly (this gate authorizes REAL execution) --
    runtime = FuturesMeasurementRuntime(
        filters={SYMBOL: venue_filter},
        exchange_client=client,
        real_measurement_authorized=True,
    )
    authorization = FuturesMeasurementAuthorization.from_approved_record(
        authorization_record
    )
    measurement_identity = MeasurementIdentity(
        research_unit_ref=identity_binding["research_unit_ref"],
        lock_sha256=identity_binding["lock_sha256"],
        dataset_identity_fingerprint=identity_binding["dataset_identity_fingerprint"],
        hypothesis_identity_fingerprint=identity_binding["hypothesis_identity_fingerprint"],
    )
    lifecycle = futures_measurement_lifecycle(
        runtime=runtime,
        authorization=authorization,
        identity=measurement_identity,
        facts=facts,
        canonical_scope=canonical,
    )

    # -- bounded arrival-BBO capture (existing B3 loop, no daemon) -----------
    from sigforge.application.futures_bbo_deployment import run_bounded_capture

    capture_task = asyncio.create_task(
        run_bounded_capture(
            symbols=(SYMBOL,),
            store_path=str(DEFAULT_BBO_DB),
            max_seconds=CAPTURE_SECONDS,
        )
    )
    await asyncio.sleep(6.0)  # let the stream produce fresh observations

    # -- bounded entry -------------------------------------------------------
    now_iso = _now_iso()
    _check_window(now_iso, t4)
    entry_client_id = f"BM1-E-{int(time.time() * 1000)}"
    entry_ack_raw = await asyncio.to_thread(
        runtime.submit_entry,
        {
            "symbol": SYMBOL,
            "side": "BUY",
            "position_side": "LONG",
            "quantity": str(quantity),
            "client_order_id": entry_client_id,
        },
    )
    entry_ack = OrderAcknowledgement(
        client_order_id=entry_client_id,
        exchange_order_id=str(entry_ack_raw["orderId"]),
        acknowledged_at=_now_iso(),
    )
    entry_submission = OrderSubmission(
        client_order_id=entry_client_id,
        symbol=SYMBOL,
        side="BUY",
        position_side="LONG",
        quantity=quantity,
        submitted_at=now_iso,
    )
    _log(f"entry ack: orderId={entry_ack.exchange_order_id}")
    entry_rows = await asyncio.to_thread(
        _await_fill, client, SYMBOL, int(entry_ack_raw["orderId"]),
        time.monotonic() + POLL_DEADLINE_S,
    )
    if len(entry_rows) != 1:
        raise Sample1Abort(f"MULTIPLE_ENTRY_FILLS: {len(entry_rows)} rows (no synthesis)")
    entry_received = _now_iso()
    entry_fill_raw = _fill_from_row(entry_rows[0], received_at=entry_received)
    from sigforge.contracts.futures_measurement import TradeFill

    entry_fill = TradeFill.model_validate(entry_fill_raw)
    runtime.reconcile_fill(entry_submission, entry_ack, entry_fill)
    _log(f"entry fill: id={entry_fill.fill_id} qty={entry_fill.quantity} price={entry_fill.price}")

    # -- bounded exit (HEDGE close via positionSide) -------------------------
    exit_request = runtime.build_normal_exit(entry_fill)
    exit_client_id = f"BM1-X-{int(time.time() * 1000)}"
    exit_submission = OrderSubmission(
        client_order_id=exit_client_id,
        symbol=exit_request.symbol,
        side=exit_request.side,
        position_side=exit_request.position_side,
        quantity=exit_request.quantity,
        submitted_at=_now_iso(),
    )
    exit_ack_raw = await asyncio.to_thread(
        client.submit_entry,
        {
            "symbol": exit_request.symbol,
            "side": exit_request.side,
            "position_side": exit_request.position_side,
            "quantity": str(exit_request.quantity),
            "client_order_id": exit_client_id,
        },
    )
    exit_ack = OrderAcknowledgement(
        client_order_id=exit_client_id,
        exchange_order_id=str(exit_ack_raw["orderId"]),
        acknowledged_at=_now_iso(),
    )
    _log(f"exit ack: orderId={exit_ack.exchange_order_id}")
    exit_rows = await asyncio.to_thread(
        _await_fill, client, SYMBOL, int(exit_ack_raw["orderId"]),
        time.monotonic() + POLL_DEADLINE_S,
    )
    if len(exit_rows) != 1:
        raise Sample1Abort(f"MULTIPLE_EXIT_FILLS: {len(exit_rows)} rows (no synthesis)")
    exit_received = _now_iso()
    exit_fill = TradeFill.model_validate(_fill_from_row(exit_rows[0], received_at=exit_received))
    runtime.reconcile_fill(exit_submission, exit_ack, exit_fill)
    _log(f"exit fill: id={exit_fill.fill_id} qty={exit_fill.quantity} price={exit_fill.price}")

    # -- capture session ends; then bind arrival BBO -------------------------
    capture_report = await capture_task
    store = ArrivalBboStore(DEFAULT_BBO_DB)
    entry_bound = bind_trade_fill_arrival(
        entry_fill,
        store=store,
        leg_role="ENTRY",
        arrival_ts_utc=entry_received,
        entry_notional=entry_fill.quantity * entry_fill.price,
        venue=VENUE,
        max_staleness_ms=MAX_STALENESS_MS,
    )
    exit_bound = bind_trade_fill_arrival(
        exit_fill,
        store=store,
        leg_role="EXIT",
        arrival_ts_utc=exit_received,
        entry_notional=exit_fill.quantity * exit_fill.price,
        venue=VENUE,
        max_staleness_ms=MAX_STALENESS_MS,
    )
    if not entry_bound.arrival_bbo_observation_id:
        raise Sample1Abort("ARRIVAL_BBO_MISSING: entry leg unbound (sample NOT COMPLETE)")
    if not exit_bound.arrival_bbo_observation_id:
        raise Sample1Abort("ARRIVAL_BBO_MISSING: exit leg unbound (sample NOT COMPLETE)")

    # -- HEDGE flat verification (symbol + positionSide, read-only) ----------
    reader = PositionRiskReader(
        FuturesReadOnlyAccountClient(credentials=credentials)
    )
    flat_outcome = futures_hedge_flat_verification(
        reader,
        symbol=SYMBOL,
        position_side=entry_fill.position_side,
        observed_at_utc=_now_iso(),
    )
    if not flat_outcome.flat:
        raise Sample1Abort(f"POSITION_NOT_FLAT: {flat_outcome.reasons} (sample NOT COMPLETE)")

    # -- funding provenance over [entry, exit) -------------------------------
    funding_outcome = futures_funding_provenance(
        symbol=SYMBOL,
        entry_ts_utc=canonical_timestamp(entry_received),
        exit_ts_utc=canonical_timestamp(exit_received),
        account_scope=SCOPE_REF,
        adapter=BinanceFundingIncomeAdapter(
            client=client,
            symbol=SYMBOL,
            account_scope=SCOPE_REF,
            real_venue=True,
        ),
    )
    if funding_outcome.provenance is None:
        raise Sample1Abort(f"FUNDING_PROVENANCE_INVALID: {funding_outcome.reasons}")

    # -- COMPLETE-only sample ------------------------------------------------
    outcome = lifecycle.evaluate(
        entry=entry_bound,
        exit=exit_bound,
        funding=funding_outcome.provenance,
        flat=flat_outcome.verification,
    )
    if not outcome.complete:
        raise Sample1Abort(f"SAMPLE_BLOCKED: {outcome.reasons}")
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

    # -- persist the real evidence chain (append-only artifacts) -------------
    EVIDENCE_DIR.mkdir(parents=True, exist_ok=True)
    report = {
        "kind": "futures_economic_sample_1_execution_truth",
        "version": "sample1-execution-v1",
        "research_unit_ref": UNIT,
        "authorization_id": AUTH_ID,
        "account_scope_ref": SCOPE_REF,
        "measurement_window": {
            "window_start_utc": t4["canonical_scope"]["window_start_utc"],
            "window_end_utc": t4["canonical_scope"]["window_end_utc"],
            "t4_fingerprint": t4["t4_fingerprint"],
        },
        "gate": "HUMAN_GATE_2026-09-23",
        "real_measurement_authorized": True,
        "real_trading_eligible": False,
        "symbol": SYMBOL,
        "entry": {
            "submission": json.loads(entry_submission.model_dump_json()),
            "ack": json.loads(entry_ack.model_dump_json()),
            "fill": json.loads(entry_bound.model_dump_json()),
            "venue_row": entry_rows[0],
        },
        "exit": {
            "submission": json.loads(exit_submission.model_dump_json()),
            "ack": json.loads(exit_ack.model_dump_json()),
            "fill": json.loads(exit_bound.model_dump_json()),
            "venue_row": exit_rows[0],
        },
        "funding": funding_outcome.to_payload(),
        "flat": flat_outcome.to_payload(),
        "capture": capture_report,
        "economic_sample": json.loads(sample.model_dump_json()),
        "canonical_sequence": sequence.canonical_payload(),
        "research_run_id": research_run_id,
        "research_result_status": (
            "BLOCKED_PENDING_HYPOTHESIS_MAPPING_REGISTRATION"
        ),
        "started_at_utc": started,
        "completed_at_utc": _now_iso(),
    }
    out_path = EVIDENCE_DIR / f"sample1-{int(time.time() * 1000)}.json"
    out_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    _log(f"evidence written: {out_path}")
    return report


def main() -> int:
    try:
        report = asyncio.run(_run())
    except (Sample1Abort, FuturesOrderClientError, FuturesMeasurementRuntimeError) as exc:
        _log(f"ABORT: {exc}")
        _log("EconomicSample #1 = NOT COMPLETE; STOP (no retry, no synthesis)")
        return 1
    sample = report["economic_sample"]
    _log("EconomicSample #1 = COMPLETE")
    _log(f"sample: state={sample['state']} net_bps={sample.get('net_bps')}")
    _log(f"net: entry={sample.get('entry_notional')} net_bps={sample.get('net_bps')}")
    _log("STOP - one bounded measurement finished; next step is Human analysis")
    return 0


if __name__ == "__main__":
    sys.exit(main())
