"""HG-1 F1-F3: real ``/fapi/v1/userTrades`` row -> canonical TradeFill projection.

These tests pin the ONE boundary that broke in HG-1 Attempt #1: the runner fed a
raw Binance venue row into ``trade_fill_from_execution_row()`` (which expects the
internal ``execution_fills`` schema), so the projection defect could only surface
*after* a real entry had already filled.  The rows below are the venue rows the
incident recorded, field for field.

No network, no order endpoint, no EconomicSample: projection + reconciliation only.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

import pytest

from sigforge.application import futures_declaration_measurement as fd
from sigforge.application.futures_measurement_runtime import (
    FuturesMeasurementRuntime,
    hedge_close_side,
)
from sigforge.application.futures_provenance import (
    VENUE_USER_TRADE_FIELDS,
    FuturesProvenanceError,
    futures_fee_provenance,
    trade_fill_from_execution_row,
    trade_fill_from_venue_row,
    validate_venue_row_schema,
)
from sigforge.contracts.futures_measurement import (
    OrderAcknowledgement,
    OrderSubmission,
    VenueFilter,
)

# Venue truth from docs/audits/2026-09-25-hg1-attempt1-incident-record.md
INCIDENT_ENTRY_ROW = {
    "id": 3552680183,
    "orderId": 244405184774,
    "symbol": "SOLUSDT",
    "side": "BUY",
    "positionSide": "LONG",
    "qty": "0.41",
    "price": "120.5000",
    "time": 1790349105890,
    "commission": "0.02470250",
    "commissionAsset": "USDT",
    "realizedPnl": "0",
}
INCIDENT_EXIT_ROW = {
    "id": 3552682854,
    "orderId": 244405309261,
    "symbol": "SOLUSDT",
    "side": "SELL",
    "positionSide": "LONG",
    "qty": "0.41",
    "price": "120.7300",
    "time": 1790349138661,
    "commission": "0.02474965",
    "commissionAsset": "USDT",
    "realizedPnl": "0.09430000",
}
RECEIVED_AT = "2026-09-25T15:11:47.000000Z"


def _without(row: dict, *fields: str) -> dict:
    return {k: v for k, v in row.items() if k not in fields}


# ------------------------------------------------------- Test A: valid venue row


def test_a_real_venue_row_projects_to_the_canonical_trade_fill():
    fill = trade_fill_from_venue_row(INCIDENT_ENTRY_ROW, local_received_at=RECEIVED_AT)
    assert fill.fill_id == "3552680183"
    assert fill.order_id == "244405184774"
    assert fill.symbol == "SOLUSDT"
    assert fill.side == "BUY"
    assert fill.position_side == "LONG"
    assert fill.quantity == Decimal("0.41")
    assert fill.price == Decimal("120.5000")
    # venue millisecond clock -> canonical UTC timestamp; local receive time as given
    assert fill.venue_timestamp == "2026-09-25T15:11:45.890000Z"
    assert fill.local_timestamp == RECEIVED_AT
    assert fill.commission_amount == Decimal("0.02470250")
    assert fill.commission_asset == "USDT"
    assert fill.arrival_bbo_observation_id == ""
    exit_fill = trade_fill_from_venue_row(INCIDENT_EXIT_ROW, local_received_at=RECEIVED_AT)
    assert (exit_fill.side, exit_fill.position_side) == ("SELL", "LONG")
    assert exit_fill.venue_timestamp == "2026-09-25T15:12:18.661000Z"


def test_projection_requires_an_explicit_local_receive_time():
    with pytest.raises(FuturesProvenanceError, match="LOCAL_RECEIVE_TIMESTAMP_REQUIRED"):
        trade_fill_from_venue_row(INCIDENT_ENTRY_ROW, local_received_at="")


def test_venue_schema_contract_covers_the_recorded_real_row():
    """The projection's declared field contract must match the live venue schema."""
    assert set(VENUE_USER_TRADE_FIELDS) <= set(INCIDENT_ENTRY_ROW)


def test_the_execution_row_parser_is_not_the_venue_projection():
    """Root cause of Incident #1: the persisted-row parser cannot read a venue row."""
    with pytest.raises(FuturesProvenanceError, match="EXECUTION_FILL_ROW_MALFORMED"):
        trade_fill_from_execution_row(
            INCIDENT_ENTRY_ROW,
            order_id="244405184774",
            position_side="LONG",
            commission_asset="USDT",
        )


# ------------------------------------------------- fail-closed venue-row variants


@pytest.mark.parametrize(
    "row,code",
    [
        (_without(INCIDENT_ENTRY_ROW, "qty"), "EXECUTION_FILL_ROW_MALFORMED"),  # Test B
        (_without(INCIDENT_ENTRY_ROW, "price"), "EXECUTION_FILL_ROW_MALFORMED"),  # Test C
        (_without(INCIDENT_ENTRY_ROW, "id"), "EXECUTION_FILL_ROW_MALFORMED"),  # Test D
        (_without(INCIDENT_ENTRY_ROW, "orderId"), "EXECUTION_FILL_ROW_MALFORMED"),
        (_without(INCIDENT_ENTRY_ROW, "time"), "EXECUTION_FILL_VENUE_TIMESTAMP_MISSING"),  # Test E
        ({**INCIDENT_ENTRY_ROW, "time": "x"}, "EXECUTION_FILL_VENUE_TIMESTAMP_MISSING"),
        ({**INCIDENT_ENTRY_ROW, "time": 0}, "EXECUTION_FILL_VENUE_TIMESTAMP_MISSING"),
        # Test F: a fee is never zero-filled and a non-USDT fee is never converted
        (_without(INCIDENT_ENTRY_ROW, "commission"), "FEE_PROVENANCE_MISSING"),
        ({**INCIDENT_ENTRY_ROW, "commission": ""}, "FEE_PROVENANCE_MISSING"),
        (_without(INCIDENT_ENTRY_ROW, "commissionAsset"), "FEE_PROVENANCE_MISSING"),
        ({**INCIDENT_ENTRY_ROW, "commissionAsset": "BNB"}, "FEE_ASSET_CONVERSION_MISSING"),
        ({**INCIDENT_ENTRY_ROW, "side": "HOLD"}, "EXECUTION_FILL_ROW_MALFORMED"),
        ({**INCIDENT_ENTRY_ROW, "positionSide": "BOTH"}, "EXECUTION_FILL_ROW_MALFORMED"),
    ],
)
def test_malformed_venue_rows_fail_closed(row, code):
    with pytest.raises(FuturesProvenanceError, match=code):
        validate_venue_row_schema(row)


def test_a_non_mapping_row_fails_closed():
    with pytest.raises(FuturesProvenanceError, match="EXECUTION_FILL_ROW_MALFORMED"):
        validate_venue_row_schema(["not", "a", "row"])  # type: ignore[arg-type]


# --------------------------- Test G: projection feeds the existing reconciliation


def _runtime() -> FuturesMeasurementRuntime:
    return FuturesMeasurementRuntime(
        filters={
            "SOLUSDT": VenueFilter(
                symbol="SOLUSDT",
                min_notional=Decimal("5"),
                min_qty=Decimal("0.01"),
                qty_step=Decimal("0.01"),
                status="TRADING",
            )
        },
        real_measurement_authorized=True,
    )


def test_g_projection_output_reconciles_fill_and_fee():
    runtime = _runtime()
    cases = (
        (INCIDENT_ENTRY_ROW, "BUY", Decimal("0.02470250")),
        (INCIDENT_EXIT_ROW, "SELL", Decimal("0.02474965")),
    )
    for row, side, fee in cases:
        fill = trade_fill_from_venue_row(row, local_received_at=RECEIVED_AT)
        submission = OrderSubmission(
            client_order_id="HG1-x",
            symbol=fill.symbol,
            side=fill.side,
            position_side=fill.position_side,
            quantity=fill.quantity,
            submitted_at=RECEIVED_AT,
        )
        acknowledgement = OrderAcknowledgement(
            client_order_id="HG1-x",
            exchange_order_id=fill.order_id,
            acknowledged_at=RECEIVED_AT,
        )
        assert runtime.reconcile_fill(submission, acknowledgement, fill).ok
        provenance = runtime.reconcile_fee(fill)
        assert (fill.side, provenance.amount, provenance.asset) == (side, fee, "USDT")
    assert futures_fee_provenance(None).observed is False  # no fee is ever invented


def test_hedge_close_side_is_the_single_close_mapping():
    assert hedge_close_side("LONG") == "SELL"
    assert hedge_close_side("SHORT") == "BUY"
    with pytest.raises(Exception, match="HEDGE_POSITION_SIDE_INVALID"):
        hedge_close_side("BOTH")


# ------------- F3 end-to-end: the REAL runtime/client seam sends the protective close


REPO = Path(__file__).resolve().parents[1]
DECLARATION = (
    REPO
    / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1/declarations/hg1-solusdt-roundtrip-3.json"
)
UNIT_DIR = REPO / "docs/research/BM-EDGE-FUTURES-ROUNDTRIP-1"
REGISTRY = REPO / "docs/registries"
IN_WINDOW = datetime(2026, 9, 25, 15, 30, tzinfo=timezone.utc)


class _OrderClient:
    """Records order payloads; the entry FILL row is a malformed venue row."""

    def __init__(self) -> None:
        self.payloads: list[dict] = []

    def fetch_venue_filter(self, symbol: str) -> VenueFilter:
        return VenueFilter(
            symbol="SOLUSDT",
            min_notional=Decimal("5"),
            min_qty=Decimal("0.01"),
            qty_step=Decimal("0.01"),
            status="TRADING",
        )

    def fetch_reference_price(self, symbol: str) -> Decimal:
        return Decimal("120.40")

    def submit_entry(self, payload):
        self.payloads.append(dict(payload))
        return {"orderId": len(self.payloads)}

    def fetch_recent_user_trades(self, symbol: str, *, order_id=None, limit: int = 1):
        if order_id is None:
            return [INCIDENT_ENTRY_ROW]  # history is valid -> probe VERIFIED
        return [_without(INCIDENT_ENTRY_ROW, "qty")]  # the projection must fail closed

    def fetch_user_trades(self, *, symbol: str, order_id: int):
        return self.fetch_recent_user_trades(symbol, order_id=order_id)


class _ScriptedPosition:
    def __init__(self, *amounts: str) -> None:
        self._amounts = list(amounts)

    def fetch_position(self, symbol: str, position_side: str) -> dict:
        amount = self._amounts.pop(0) if len(self._amounts) > 1 else self._amounts[0]
        return {"symbol": symbol, "positionSide": position_side, "positionAmt": amount}


async def _capture(*, symbols, store_path, max_seconds, stop_event=None):
    return {"observations": 0}


def test_real_runtime_and_canonical_client_seam_send_the_protective_close():
    """Incident #1 replay: the entry fills, the projection fails, the close goes out."""
    scope = fd.load_and_validate_declaration(
        DECLARATION, registry_root=REGISTRY, unit_dir=UNIT_DIR, now=IN_WINDOW
    )
    client = _OrderClient()
    with pytest.raises(fd.DeclarationMeasurementError) as exc:
        asyncio.run(
            fd.run_measurement(
                scope,
                client=client,
                confirmation=fd.ORDER_CONFIRMATION,
                capture_runner=_capture,
                capture_seconds=0.4,
                bbo_store=object(),
                position_reader=_ScriptedPosition("0.41", "0"),
                funding_adapter=object(),
                now_fn=lambda: "2026-09-25T15:30:00Z",
                poll_deadline_s=0.2,
            )
        )
    text = str(exc.value)
    assert "POST_ENTRY_FAILURE_FLATTENED" in text
    assert "EXECUTION_FILL_ROW_MALFORMED" in text
    entry, close = client.payloads
    assert entry["client_order_id"].startswith("HG1-E-")
    assert (close["side"], close["position_side"]) == ("SELL", "LONG")
    assert close["quantity"] == "0.41"
    assert close["client_order_id"].startswith("HG1-PF-")
    assert len(client.payloads) == 2  # exactly one protective close, never two
