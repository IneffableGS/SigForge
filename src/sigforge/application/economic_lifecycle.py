"""HG-13 economic lifecycle construction + event partition proof (C4).

Turns raw execution events into canonical ``EconomicSample`` objects and an
``EventPartitionProof``. Pure functions only: no I/O, no store writes, no
evidence, no ``alpha_validation``, no execution-spine access.

Cost policy boundary (HG-13 / C4 instruction): this module uses ONLY
already-defined runtime semantics. ``execution_fills`` supplies the fee
(``fee_usdt``); slippage and funding are NOT present in the runtime fill store,
so they must be supplied by the caller's declared model. When any required cost
component is absent the sample is ``FAIL`` — this module never invents a
slippage / funding / execution model (those belong to HG-01 / HG-11).

GROUPING: the lifecycle grouping rule is declared (``grouping_rule_ref``) and
recorded in the lifecycle identity. ``runtime-fill-pairing-v1`` is the
chronological per-symbol pairing rule implemented here; ``positions.position_id``
is deliberately NOT used as a sample identity.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import ROUND_HALF_EVEN, Decimal

from sigforge.contracts.canonical_sequence import (
    CanonicalSequence,
    EventPartitionProof,
    build_canonical_sequence,
)
from sigforge.contracts.economic_execution_event import EconomicExecutionEvent
from sigforge.contracts.economic_sample import (
    ECONOMIC_UNIT_VERSION_DEFAULT,
    EconomicSample,
)
from sigforge.contracts.lifecycle_identity import LifecycleIdentity

RUNTIME_FILL_PAIRING_RULE = "runtime-fill-pairing-v1"
REAL_FILL_SOURCE_KIND = "execution_fills"

REASON_INVALID_QTY = "INVALID_QUANTITY"
REASON_INVALID_PRICE = "INVALID_PRICE"
REASON_INVALID_NOTIONAL = "INVALID_ENTRY_NOTIONAL"
REASON_UNCLOSED_LIFECYCLE = "UNCLOSED_LIFECYCLE"
REASON_PARTIAL_CLOSE = "PARTIAL_CLOSE_NOT_A_COMPLETE_LIFECYCLE"
REASON_MISSING_FEE = "MISSING_FEE"
REASON_MISSING_FUNDING = "MISSING_FUNDING"
REASON_MISSING_SLIPPAGE = "MISSING_SLIPPAGE"
REASON_MISSING_FILL = "FILL_NOT_FOUND"

_BPS = Decimal("10000")
_BPS_QUANTUM = Decimal("0.000001")


@dataclass(frozen=True)
class SampleBinding:
    """The economic-interpretation binding required to compute a sample id."""

    research_unit_ref: str
    lock_sha256: str
    dataset_identity_fingerprint: str
    hypothesis_identity_fingerprint: str
    economic_unit_version: str = ECONOMIC_UNIT_VERSION_DEFAULT


@dataclass(frozen=True)
class RealFill:
    """One runtime execution fill (read-only projection of ``execution_fills``).

    HG12-D FINAL CLOSE: the projection now carries the execution-truth and
    arrival-BBO provenance columns written by the HG12-C seam, so a consumer can
    actually READ what the execution path persisted. Only additive optional
    fields were introduced: the HG-13 identity components (``fill_id``) and the
    net-bps arithmetic inputs (``amount`` / ``price`` / ``filled_at`` /
    ``fee_usdt``) keep their exact meaning, and a NULL provenance column stays
    ``None`` / ``""`` instead of being defaulted to a fabricated value.
    """

    fill_id: str
    symbol: str
    side: str
    amount: Decimal
    price: Decimal
    filled_at: str
    fee_usdt: Decimal | None = None
    # -- HG12-C execution-truth provenance (NULL stays NULL) ------------------
    venue_trade_id: str | None = None
    venue_filled_at: str | None = None
    fee_source: str = ""
    # -- HG12-B/C arrival-BBO binding (measured at the execution seam) --------
    arrival_bbo_observation_id: str = ""
    arrival_bbo_received_at: str = ""
    arrival_slippage_bps: Decimal | None = None


@dataclass(frozen=True)
class FillLegSpec:
    """Declared lifecycle legs (the grouping outcome, not a position id)."""

    entry_fill_ids: tuple[str, ...]
    exit_fill_ids: tuple[str, ...] = ()
    slippage: Decimal | None = None
    funding: Decimal | None = None
    extra: dict[str, str] = field(default_factory=dict)


def parse_execution_fill(row: Mapping[str, object]) -> RealFill:
    """Parse one ``execution_fills`` row (fail-closed on malformed values)."""
    fill_id = str(row.get("fill_id") or "")
    symbol = str(row.get("symbol") or "")
    side = str(row.get("side") or "").lower()
    if not fill_id or not symbol or side not in ("buy", "sell"):
        raise ValueError(f"MALFORMED_FILL:{fill_id or 'unknown'}")
    amount = _decimal_or_none(row.get("amount"))
    price = _decimal_or_none(row.get("price"))
    filled_at = str(row.get("filled_at") or "")
    if amount is None or price is None or not filled_at:
        raise ValueError(f"MALFORMED_FILL:{fill_id}")
    return RealFill(
        fill_id=fill_id,
        symbol=symbol,
        side=side,
        amount=amount,
        price=price,
        filled_at=_canonical_ts(filled_at),
        fee_usdt=_decimal_or_none(row.get("fee_usdt")),
        venue_trade_id=_text_or_none(row.get("venue_trade_id")),
        venue_filled_at=_text_or_none(row.get("venue_filled_at"), timestamp=True),
        fee_source=_text(row.get("fee_source")),
        arrival_bbo_observation_id=_text(row.get("arrival_bbo_observation_id")),
        arrival_bbo_received_at=_text(
            row.get("arrival_bbo_received_at"), timestamp=True
        ),
        arrival_slippage_bps=_decimal_or_none(row.get("arrival_slippage_bps")),
    )


def _text(value: object, *, timestamp: bool = False) -> str:
    """Read one optional text column; an absent/NULL value stays empty."""
    if value is None:
        return ""
    text = str(value).strip()
    if not text:
        return ""
    return _canonical_ts(text) if timestamp else text


def _text_or_none(value: object, *, timestamp: bool = False) -> str | None:
    text = _text(value, timestamp=timestamp)
    return text or None


def _decimal_or_none(value: object) -> Decimal | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, float):
        # runtime stores are TEXT columns; a float here means a caller bug
        raise ValueError("FLOAT_NOT_ALLOWED_FOR_FILL_VALUES")
    try:
        parsed = Decimal(str(value))
    except ArithmeticError as exc:
        raise ValueError("INVALID_DECIMAL") from exc
    if not parsed.is_finite():
        raise ValueError("NON_FINITE_FILL_VALUE")
    return parsed


def _canonical_ts(value: str) -> str:
    parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if parsed.tzinfo is None:
        raise ValueError("NAIVE_FILL_TIMESTAMP")
    return parsed.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f") + "Z"


def source_is_monotonic(fills: Sequence[RealFill]) -> bool:
    """True when the source event stream is non-decreasing in ``filled_at``."""
    stamps = [fill.filled_at for fill in fills]
    return all(a <= b for a, b in zip(stamps, stamps[1:]))


def _aggregate_leg(
    fills: Sequence[RealFill], *, role: str
) -> tuple[EconomicExecutionEvent | None, Decimal | None, tuple[str, ...]]:
    """Aggregate one leg: VWAP, summed qty, summed fee (HG-09 L4)."""
    if not fills:
        return None, None, ()
    total_qty = sum((fill.amount for fill in fills), Decimal("0"))
    notional = sum((fill.amount * fill.price for fill in fills), Decimal("0"))
    vwap = (notional / total_qty) if total_qty > 0 else Decimal("0")
    fees = [fill.fee_usdt for fill in fills]
    fee = None if any(value is None for value in fees) else sum(fees, Decimal("0"))
    ordered_ids = sorted(fill.fill_id for fill in fills)
    timestamps = sorted(_canonical_ts(fill.filled_at) for fill in fills)
    event_ts = timestamps[0] if role == "ENTRY" else timestamps[-1]
    event = EconomicExecutionEvent(
        event_role=role,
        provenance="REAL_EXCHANGE_FILL",
        event_ts=event_ts,
        price_vwap=vwap,
        qty=total_qty,
        components=tuple(ordered_ids),
        source_ref={"fill_id": ordered_ids[0], "source_kind": REAL_FILL_SOURCE_KIND},
    )
    reasons: list[str] = []
    if any(fill.amount <= 0 for fill in fills):
        reasons.append(REASON_INVALID_QTY)
    if any(fill.price <= 0 for fill in fills):
        reasons.append(REASON_INVALID_PRICE)
    return event, fee, tuple(reasons)


def build_sample_from_fills(
    *,
    entry_fills: Sequence[RealFill],
    exit_fills: Sequence[RealFill] = (),
    binding: SampleBinding,
    grouping_rule_ref: str = RUNTIME_FILL_PAIRING_RULE,
    slippage: Decimal | None = None,
    funding: Decimal | None = None,
) -> EconomicSample:
    """Build one economic sample from declared lifecycle legs (fail-closed)."""
    if not entry_fills:
        raise ValueError(REASON_MISSING_FILL)
    symbol = entry_fills[0].symbol
    entry_side = entry_fills[0].side
    if entry_side not in ("buy", "sell"):
        raise ValueError("INVALID_FILL_SIDE")
    side = "long" if entry_side == "buy" else "short"
    exit_side = "sell" if entry_side == "buy" else "buy"
    seen: set[str] = set()
    movements: dict[str, Decimal] = {}
    for leg, expected_side in ((entry_fills, entry_side), (exit_fills, exit_side)):
        for fill in leg:
            if fill.symbol != symbol or fill.side != expected_side:
                raise ValueError("INCONSISTENT_LIFECYCLE_LEG")
            if fill.fill_id in seen:
                raise ValueError("DUPLICATE_FILL_ID_IN_LIFECYCLE")
            seen.add(fill.fill_id)
            if any(v is not None and not v.is_finite() for v in (fill.amount, fill.price, fill.fee_usdt)):
                raise ValueError("NON_FINITE_FILL_VALUE")
            if fill.amount < 0 or fill.price < 0:
                raise ValueError("NEGATIVE_FILL_VALUE")
            timestamp = _canonical_ts(fill.filled_at)
            delta = fill.amount if expected_side == entry_side else -fill.amount
            movements[timestamp] = movements.get(timestamp, Decimal(0)) + delta
    # The source cannot establish intra-timestamp ordering. Net each UTC bucket.
    position = Decimal(0)
    for timestamp in sorted(movements):
        position += movements[timestamp]
        if position < 0:
            raise ValueError("EXIT_EXCEEDS_AVAILABLE_INVENTORY")

    entry_event, entry_fee, entry_reasons = _aggregate_leg(entry_fills, role="ENTRY")
    exit_event, exit_fee, exit_reasons = _aggregate_leg(exit_fills, role="EXIT")
    if entry_event is None:
        raise ValueError("ENTRY_LEG_EMPTY")

    lifecycle = LifecycleIdentity(
        lifecycle_grouping_rule_ref=grouping_rule_ref,
        symbol=symbol,
        side=side,
        entry_components=entry_event.components,
        exit_components=exit_event.components if exit_event else ("none",),
    )
    common = dict(
        research_unit_ref=binding.research_unit_ref,
        lock_sha256=binding.lock_sha256,
        dataset_identity_fingerprint=binding.dataset_identity_fingerprint,
        hypothesis_identity_fingerprint=binding.hypothesis_identity_fingerprint,
        economic_unit_version=binding.economic_unit_version,
        lifecycle_identity=lifecycle,
        entry_event=entry_event,
        exit_event=exit_event,
        provenance="REAL_EXCHANGE_FILL",
    )

    # -- INVALID: the lifecycle can never become an economic sample -----------
    if entry_reasons or exit_reasons:
        return EconomicSample(
            **common, state="INVALID", reason_code=(entry_reasons or exit_reasons)[0]
        )

    # -- EXCLUDE: no exit leg at all ------------------------------------------
    if exit_event is None:
        return EconomicSample(
            **common, state="EXCLUDE", reason_code=REASON_UNCLOSED_LIFECYCLE
        )

    entry_notional = entry_event.price_vwap * entry_event.qty
    if entry_notional <= 0:
        return EconomicSample(
            **common, state="INVALID", reason_code=REASON_INVALID_NOTIONAL
        )

    # -- EXCLUDE: partially closed (not one complete lifecycle) ---------------
    if exit_event.qty != entry_event.qty:
        return EconomicSample(
            **common,
            entry_notional=entry_notional,
            state="EXCLUDE",
            reason_code=REASON_PARTIAL_CLOSE,
        )

    # -- FAIL: settlement expected but a required cost input is missing -------
    if entry_fee is None or exit_fee is None:
        fee: Decimal | None = None
    else:
        fee = entry_fee + exit_fee
    missing_reasons: list[str] = []
    if fee is None:
        missing_reasons.append(REASON_MISSING_FEE)
    if funding is None:
        missing_reasons.append(REASON_MISSING_FUNDING)
    if slippage is None:
        missing_reasons.append(REASON_MISSING_SLIPPAGE)

    direction = Decimal("1") if side == "long" else Decimal("-1")
    gross_pnl = (
        direction * (exit_event.price_vwap - entry_event.price_vwap) * entry_event.qty
    )
    if missing_reasons:
        return EconomicSample(
            **common,
            entry_notional=entry_notional,
            gross_pnl=gross_pnl,
            state="FAIL",
            reason_code=",".join(missing_reasons),
        )

    net_pnl = gross_pnl - fee - slippage - funding  # type: ignore[operator]
    net_bps = (net_pnl / entry_notional * _BPS).quantize(
        _BPS_QUANTUM, rounding=ROUND_HALF_EVEN
    )
    return EconomicSample(
        **common,
        entry_notional=entry_notional,
        gross_pnl=gross_pnl,
        fee=fee,
        slippage=slippage,
        funding=funding,
        net_pnl=net_pnl,
        net_bps=net_bps,
        state="COMPLETE",
    )


def group_fills_chronologically(fills: Sequence[RealFill]) -> tuple[FillLegSpec, ...]:
    """The ``runtime-fill-pairing-v1`` grouping rule (declared, not position_id).

    Chronological per-symbol pairing: a ``buy`` opens the next lifecycle and the
    following ``sell`` for the same symbol closes it. An unclosed buy stays as a
    lifecycle with an empty exit leg (→ EXCLUDE) and is never dropped.
    """
    pending: dict[str, list[RealFill]] = {}
    specs: list[FillLegSpec] = []
    for fill in sorted(fills, key=lambda f: (f.filled_at, f.fill_id)):
        if fill.side == "buy":
            pending.setdefault(fill.symbol, []).append(fill)
            continue
        open_fills = pending.get(fill.symbol) or []
        if not open_fills:
            specs.append(FillLegSpec(entry_fill_ids=(), exit_fill_ids=(fill.fill_id,)))
            continue
        entry = open_fills.pop(0)
        specs.append(
            FillLegSpec(entry_fill_ids=(entry.fill_id,), exit_fill_ids=(fill.fill_id,))
        )
    for _symbol, open_fills in pending.items():
        for entry in open_fills:
            specs.append(FillLegSpec(entry_fill_ids=(entry.fill_id,)))
    return tuple(specs)


def build_samples_and_partition(
    *,
    fills: Sequence[RealFill],
    legs: Sequence[FillLegSpec],
    binding: SampleBinding,
) -> tuple[tuple[EconomicSample, ...], EventPartitionProof]:
    """Build every sample plus the event partition proof (fail-closed)."""
    by_id = {fill.fill_id: fill for fill in fills}
    if len(by_id) != len(fills):
        raise ValueError("DUPLICATE_FILL_ID_IN_SOURCE")

    samples: list[EconomicSample] = []
    consumed: set[str] = set()
    excluded: set[str] = set()
    duplicated: set[str] = set()

    for leg in legs:
        missing = [fid for fid in leg.entry_fill_ids if fid not in by_id]
        if missing:
            raise ValueError(f"{REASON_MISSING_FILL}:{missing[0]}")
        missing_exit = [fid for fid in leg.exit_fill_ids if fid not in by_id]
        if missing_exit:
            raise ValueError(f"{REASON_MISSING_FILL}:{missing_exit[0]}")
        entry_fills = [by_id[fid] for fid in leg.entry_fill_ids]
        exit_fills = [by_id[fid] for fid in leg.exit_fill_ids]
        if not entry_fills:
            # an exit-only leg cannot form a lifecycle: the event is an orphan
            for fid in leg.exit_fill_ids:
                duplicated.discard(fid)
            continue
        sample = build_sample_from_fills(
            entry_fills=entry_fills,
            exit_fills=exit_fills,
            binding=binding,
            slippage=leg.slippage,
            funding=leg.funding,
        )
        samples.append(sample)
        entry_ids = set(leg.entry_fill_ids)
        all_ids = entry_ids | set(leg.exit_fill_ids)
        for fill_id in all_ids:
            if fill_id in consumed or fill_id in excluded:
                duplicated.add(fill_id)
        if sample.state == "EXCLUDE":
            excluded |= all_ids
        else:
            consumed |= all_ids
        consumed -= duplicated
        excluded -= duplicated

    referenced = consumed | excluded | duplicated
    orphans = sorted(set(by_id) - referenced)
    proof = EventPartitionProof(
        total_source_events=len(fills),
        consumed_events=len(consumed),
        excluded_events=len(excluded),
        duplicated_events=tuple(sorted(duplicated)),
        orphan_events=tuple(orphans),
    )
    return tuple(samples), proof


def build_sequence_from_fills(
    *,
    fills: Sequence[RealFill],
    legs: Sequence[FillLegSpec],
    binding: SampleBinding,
    research_run_id: str,
) -> tuple[CanonicalSequence, tuple[EconomicSample, ...]]:
    """Convenience: samples + partition proof + canonical sequence (BLOCK-aware)."""
    samples, proof = build_samples_and_partition(
        fills=fills, legs=legs, binding=binding
    )
    sequence = build_canonical_sequence(
        research_run_id=research_run_id,
        samples=samples,
        event_partition_proof=proof,
        source_ordered=source_is_monotonic(list(fills)),
    )
    return sequence, samples
