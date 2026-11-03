"""Single PnL derivation — Position/Balance/PnL Truth (truth invariant T1, ADR-0515).

Canonical rule: ``PnL = fills + fees + funding`` with one implementation.
Fail-closed: incomplete fee/funding/mark-price input yields PARTIAL/UNKNOWN,
never a fabricated precise value. No producer writes ``pnl_pct`` here; this
module is the single derivation authority for realized/unrealized PnL.
"""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal

from sigforge.contracts.pnl_record import PnLRecord


def _dec(value: object) -> Decimal:
    return Decimal(str(value))


def derive_position_pnl(
    fills: list[dict],
    *,
    position_id: str,
    symbol: str,
    funding_usdt: Decimal | None = None,
    mark_price: Decimal | None = None,
) -> PnLRecord:
    """Derive realized/unrealized PnL from an ordered fill list (single impl)."""
    now = datetime.now(timezone.utc)
    if not fills:
        return PnLRecord(
            position_id=position_id,
            symbol=symbol,
            status="unknown",
            missing=["fills"],
            computed_at=now,
        )

    missing: list[str] = []
    fill_ids: list[str] = []
    total_fees = Decimal("0")
    open_fees = Decimal("0")
    closing_fees = Decimal("0")
    qty = Decimal("0")
    avg = Decimal("0")
    realized_price = Decimal("0")

    for f in fills:
        fill_id = str(f.get("fill_id") or "?")
        fill_ids.append(fill_id)
        side = str(f.get("side") or "").lower()
        amount = _dec(f.get("amount") or 0)
        price = _dec(f.get("price") or 0)
        fee = f.get("fee_usdt")
        if fee is None:
            missing.append(f"fee:{fill_id}")
        else:
            fee_dec = _dec(fee)
            total_fees += fee_dec
        signed = amount if side == "buy" else -amount
        if (qty > 0 and signed < 0) or (qty < 0 and signed > 0):
            closed = min(abs(signed), abs(qty))
            if qty > 0:
                realized_price += (price - avg) * closed
            else:
                realized_price += (avg - price) * closed
            qty += signed
            if fee is not None:
                closing_fees += fee_dec
        else:
            new_abs = abs(qty) + abs(signed)
            if new_abs > 0:
                avg = (avg * abs(qty) + price * abs(signed)) / new_abs
            qty += signed
            if fee is not None:
                open_fees += fee_dec

    total_fees = open_fees + closing_fees
    if funding_usdt is None:
        missing.append("funding_usdt")
    if qty != 0 and mark_price is None:
        missing.append("mark_price")

    realized: Decimal | None = None
    unrealized: Decimal | None = None
    has_all_fees = not any(m.startswith("fee:") for m in missing)
    if has_all_fees and funding_usdt is not None:
        if qty == 0:
            # Closed position: all fees and funding realize.
            realized = realized_price - total_fees - funding_usdt
        else:
            # Open position: closing fees + funding realize; open fees remain
            # in unrealized until the position closes.
            realized = realized_price - closing_fees - funding_usdt
            if mark_price is not None:
                if qty > 0:
                    unrealized = (mark_price - avg) * qty - open_fees
                else:
                    unrealized = (avg - mark_price) * abs(qty) - open_fees

    status = "unknown"
    if fills:
        if realized is None or (qty != 0 and unrealized is None):
            status = "partial"
        else:
            status = "complete"

    return PnLRecord(
        position_id=position_id,
        symbol=symbol,
        status=status,
        realized_pnl_usdt=realized,
        unrealized_pnl_usdt=unrealized,
        fees_usdt=total_fees if total_fees is not None else None,
        funding_usdt=funding_usdt,
        source_fill_ids=fill_ids,
        missing=sorted(set(missing)),
        computed_at=now,
    )
