"""Declaration-driven futures measurement seam (HG-1, 2026-09-25).

Everything about one measurement (identity, authorization, symbol, caps, window) is read
from ONE canonical measurement declaration produced by the existing producer
(``bootstrap_measurement_dataset.dataset_declaration_payload``).  No legacy fallback:
the historical chain (186f2cde…), BM-AUTH-2, ETHUSDT and identity_binding.json are never
used as an identity/authorization/symbol source — only as negative-test material.

Fail-closed codes: DECLARATION_FINGERPRINT_MISMATCH · DECLARATION_INVALID · SYMBOL_MISMATCH ·
NOTIONAL_CAP_INVALID · CAPITAL_CAP_INVALID · ATTEMPT_CAP_INVALID · SAMPLE_TARGET_INVALID ·
CONCURRENCY_INVALID · WINDOW_INVALID · MAPPING_MISSING · MAPPING_CONFLICT · MAPPING_MISMATCH ·
UNIT_RESOLUTION_FAILED · UNIT_MISMATCH · LOCK_MISMATCH · IDENTITY_MISMATCH ·
PROCEDURE_MISMATCH · AUTHORIZATION_ID_MISSING · VENUE_NOT_TRADING · QUANTITY_UNAVAILABLE ·
ORDER_CONFIRMATION_MISSING.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from decimal import ROUND_DOWN, Decimal
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol

from sigforge.application.research_registry_store import HypothesisMappingStore
from sigforge.application.research_unit_resolver import resolve_research_unit
from sigforge.contracts.bootstrap_measurement_dataset import (
    dataset_declaration_fingerprint,
    economic_measurement_contract_identity,
    exclusion_contract_identity,
    inclusion_contract_identity,
    procedure_identity as canonical_procedure_identity,
    verify_dataset_declaration,
)
from sigforge.contracts.canonical_serialization import canonical_timestamp

ORDER_CONFIRMATION = "APPROVE REAL SOLUSDT FUTURES MEASUREMENT ORDER"
_WRAPPER_KEYS = frozenset(
    {
        "kind",
        "version",
        "human_decision",
        "approved_by",
        "approved_at_utc",
        "t4_fingerprint",
        "mapping_fingerprint",
        # document-level supersession metadata (not part of the canonical payload)
        "supersedes",
    }
)
_WINDOW = timedelta(hours=24)

#: How long the runner waits for a signalled capture session to close before it
#: cancels the task (the session is bounded anyway, this is only the cleanup grace).
CAPTURE_STOP_GRACE_S = 10.0

#: Smallest window used when both legs' clocks are degenerate (see :func:`funding_window`).
FUNDING_WINDOW_MIN_MS = 1

#: Fail-closed code prefix when the pre-order local-resource guard rejects the environment.
REASON_LOCAL_RESOURCE_UNAVAILABLE = "LOCAL_RESOURCE_UNAVAILABLE"


class DeclarationMeasurementError(RuntimeError):
    """Fail-closed declaration/measurement error (message starts with a code)."""


def funding_window(entry_fill: Any, exit_fill: Any) -> tuple[str, str]:
    """The ``[entry, exit]`` window for funding attribution, from the legs' REAL timestamps.

    Both bounds come from the two reconciled legs - never from a measurement check time.
    Primary source is each leg's local receive timestamp (the measurement clock).  When both
    legs land on the same clock tick (host clocks can be coarse), the legs' venue timestamps
    disambiguate the window; if the pair is still degenerate it is widened by
    :data:`FUNDING_WINDOW_MIN_MS` so the window is always strictly increasing and therefore
    decodable by the venue income adapter's cursor contract.  The window always covers the
    real round-trip.

    The window is finally expressed on the venue income endpoint's own 1 ms grid, in the
    OUTWARD direction (floor the start, ceil the end).  The endpoint cannot be asked for a
    sub-millisecond instant: it answers with the requested window truncated to milliseconds,
    the attribution layer derives its proven coverage from those bounds, and coverage must
    contain the declared window.  A truncated end therefore asks the venue to cover strictly
    *less* than the declared window, so the coverage proof reports
    ``FUNDING_COVERAGE_INCOMPLETE`` for every round trip whose bounds are not already
    millisecond-aligned (HG-1 Attempt #4 proved this against the real venue).  Outward
    quantization keeps the coverage proof satisfiable and changes no coverage, attribution or
    completeness semantics: which events count is still decided by the declared half-open
    ``[entry, exit)`` policy in ``funding_truth``.
    """

    def _ms_bounds(value: str) -> tuple[int, int]:
        """Exact ``(millisecond, sub-millisecond remainder)`` of one canonical timestamp."""
        text = canonical_timestamp(value).replace("Z", "+00:00")
        parsed = datetime.fromisoformat(text)
        milliseconds = int(parsed.timestamp()) * 1000 + parsed.microsecond // 1000
        return milliseconds, parsed.microsecond % 1000

    def _ms(value: str) -> int:
        return _ms_bounds(value)[0]

    def _ms_ceil(value: str) -> int:
        milliseconds, remainder = _ms_bounds(value)
        return milliseconds + (1 if remainder else 0)

    def _iso(ms: int) -> str:
        return canonical_timestamp(
            datetime.fromtimestamp(ms / 1000.0, tz=timezone.utc).isoformat()
        )

    start = canonical_timestamp(str(entry_fill.local_timestamp))
    end = canonical_timestamp(str(exit_fill.local_timestamp))
    if _ms(end) <= _ms(start):
        start = min(start, canonical_timestamp(str(entry_fill.venue_timestamp)))
        end = max(end, canonical_timestamp(str(exit_fill.venue_timestamp)))
    start = _iso(_ms(start))
    end = _iso(_ms_ceil(end))
    if _ms(end) <= _ms(start):
        end = _iso(_ms(start) + FUNDING_WINDOW_MIN_MS)
    return start, end


class MarketData(Protocol):
    def fetch_reference_price(self, symbol: str) -> Decimal: ...

    def fetch_venue_filter(self, symbol: str) -> Any: ...


@dataclass(frozen=True)
class DeclarationScope:
    declaration_path: str
    declaration_fingerprint: str
    research_unit_ref: str
    research_unit_identity_sha256: str
    lock_sha256: str
    mapping_fingerprint: str
    research_hypothesis_ref: str
    production_hypothesis_id: str
    authorization_id: str
    procedure_identity: str
    symbol: str
    maximum_notional: Decimal
    maximum_capital: Decimal
    attempt_cap: int
    valid_sample_target: int
    maximum_concurrent_open_measurement: int
    window_start: datetime
    window_end: datetime
    dataset_identity_fingerprint: str = ""
    declaration_approved_at_utc: str = ""
    measurement_direction: str | None = None
    direction_created_by: str = ""
    direction_created_at_utc: str = ""


def declaration_payload(document: Mapping[str, Any]) -> dict[str, Any]:
    """The canonical declaration payload (wrapper/metadata keys removed)."""
    return {k: v for k, v in document.items() if k not in _WRAPPER_KEYS}


def _ts(value: Any, field: str) -> datetime:
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise DeclarationMeasurementError(f"WINDOW_INVALID:{field}") from exc
    if parsed.tzinfo is None:
        raise DeclarationMeasurementError(f"WINDOW_INVALID:{field}")
    return parsed.astimezone(timezone.utc)


def _int(value: Any, code: str, expected: int) -> int:
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise DeclarationMeasurementError(code) from exc
    if parsed != expected:
        raise DeclarationMeasurementError(code)
    return parsed


def _at_least_one(value: Any, code: str) -> int:
    """HG-MQ-MEASUREMENT-2026-09-26-R8-CONTRACT-EXTENSION: ``>= 1`` per declaration.

    A declaration may carry ``attempt_cap >= 1`` and ``valid_sample_target >= 1``
    (one continuous measurement campaign per authorization). The unit-level ceilings
    are enforced separately against the unit admission budget, so a declaration can
    never widen the campaign beyond what the unit was admitted for.
    """
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise DeclarationMeasurementError(code) from exc
    if parsed < 1:
        raise DeclarationMeasurementError(code)
    return parsed


def _unit_budget(unit_path: Path) -> tuple[int, int]:
    """``(measurement_attempt_cap, valid_sample_target)`` from the unit admission."""
    try:
        admission = json.loads((unit_path / "admission.json").read_text(encoding="utf-8"))
        budget = admission["budget"]
        return int(budget["measurement_attempt_cap"]), int(budget["valid_sample_target"])
    except Exception as exc:  # noqa: BLE001 - unreadable budget is BLOCK
        raise DeclarationMeasurementError("UNIT_BUDGET_MISSING") from exc


def validate_declaration(
    document: Mapping[str, Any],
    *,
    declaration_path: str | Path,
    registry_root: str | Path,
    unit_dir: str | Path,
    now: datetime | None = None,
) -> DeclarationScope:
    """Verify one declaration end-to-end (no network, no writes)."""
    payload = declaration_payload(document)
    fingerprint = dataset_declaration_fingerprint(payload)
    if str(document.get("t4_fingerprint") or "") != fingerprint:
        raise DeclarationMeasurementError("DECLARATION_FINGERPRINT_MISMATCH")
    ok, reasons = verify_dataset_declaration(payload)
    if not ok:
        raise DeclarationMeasurementError("DECLARATION_INVALID:" + ",".join(reasons))

    scope = payload["canonical_scope"]
    symbols = tuple(scope.get("symbol_allowlist") or ())
    if symbols != ("SOLUSDT",):
        raise DeclarationMeasurementError(f"SYMBOL_MISMATCH:{symbols}")
    maximum_notional = Decimal(str(scope["maximum_notional"]))
    maximum_capital = Decimal(str(scope["maximum_capital"]))
    if maximum_notional > Decimal("50") or maximum_notional <= 0:
        raise DeclarationMeasurementError("NOTIONAL_CAP_INVALID")
    if maximum_capital > Decimal("50") or maximum_capital <= 0:
        raise DeclarationMeasurementError("CAPITAL_CAP_INVALID")

    provenance = payload["dataset_provenance"]
    authorization_id = str(provenance.get("authorization_id") or "").strip()
    if not authorization_id:
        raise DeclarationMeasurementError("AUTHORIZATION_ID_MISSING")
    attempt_cap = _at_least_one(provenance.get("attempt_cap"), "ATTEMPT_CAP_INVALID")
    sample_target = _at_least_one(
        provenance.get("valid_sample_target"), "SAMPLE_TARGET_INVALID"
    )
    concurrency = _int(
        provenance.get("maximum_concurrent_open_measurement"), "CONCURRENCY_INVALID", 1
    )

    start = _ts(scope.get("window_start"), "window_start")
    end = _ts(scope.get("window_end"), "window_end")
    moment = now or datetime.now(timezone.utc)
    if start >= end or (end - start) != _WINDOW:
        raise DeclarationMeasurementError("WINDOW_INVALID:span")
    if not (start <= moment <= end):
        raise DeclarationMeasurementError("WINDOW_INVALID:not_open")

    unit_ref = str(payload["research_unit_ref"])
    lock_sha256 = str(payload["research_unit_lock_sha256"])
    identity_sha256 = str(payload["research_unit_identity_sha256"])
    dataset_identity_fingerprint = str(
        (payload.get("dataset_provenance") or {}).get(
            "gate1_dataset_declaration_fingerprint"
        )
        or ""
    )
    document_mapping = str(document.get("mapping_fingerprint") or "")
    declared_mapping = str(payload["hypothesis_mapping_fingerprint"])
    if document_mapping != declared_mapping:
        raise DeclarationMeasurementError("MAPPING_MISMATCH")

    rows = [
        record
        for record in HypothesisMappingStore.from_root(registry_root).records()
        if record.research_unit_ref == unit_ref and record.lock_sha256 == lock_sha256
    ]
    if not rows:
        raise DeclarationMeasurementError("MAPPING_MISSING")
    if len(rows) > 1:
        raise DeclarationMeasurementError("MAPPING_CONFLICT")
    record = rows[0]
    if record.mapping_fingerprint != declared_mapping or record.status != "ACTIVE":
        raise DeclarationMeasurementError("MAPPING_MISMATCH")

    direction_block = payload.get("measurement_direction")
    direction_value: str | None = None
    direction_created_by = ""
    direction_created_at = ""
    if direction_block is not None:
        if not isinstance(direction_block, Mapping):
            raise DeclarationMeasurementError("DIRECTION_INVALID:shape")
        direction_value = str(direction_block.get("direction") or "").strip().upper()
        if direction_value not in ("LONG", "SHORT"):
            raise DeclarationMeasurementError("DIRECTION_INVALID:value")
        direction_created_by = str(direction_block.get("created_by") or "").strip()
        direction_created_at = str(direction_block.get("created_at_utc") or "").strip()
        if not direction_created_by or not direction_created_at:
            raise DeclarationMeasurementError("DIRECTION_INVALID:provenance")

    unit_path = Path(unit_dir)
    unit_attempt_cap, unit_sample_target_budget = _unit_budget(unit_path)
    if attempt_cap > unit_attempt_cap:
        raise DeclarationMeasurementError("ATTEMPT_CAP_INVALID:unit_budget")
    if sample_target > unit_sample_target_budget:
        raise DeclarationMeasurementError("SAMPLE_TARGET_INVALID:unit_budget")
    try:
        unit = resolve_research_unit(
            unit_path / "lock.json", admission_path=unit_path / "admission.json"
        )
    except Exception as exc:  # noqa: BLE001 - unresolvable unit is BLOCK
        raise DeclarationMeasurementError(f"UNIT_RESOLUTION_FAILED:{exc}") from exc
    if unit.research_unit_ref != unit_ref:
        raise DeclarationMeasurementError("UNIT_MISMATCH")
    if unit.research_unit_lock_sha256 != lock_sha256:
        raise DeclarationMeasurementError("LOCK_MISMATCH")
    if unit.research_unit_identity_sha256 != identity_sha256:
        raise DeclarationMeasurementError("IDENTITY_MISMATCH")

    for name, declared, canonical in (
        ("procedure_identity", str(payload["procedure_identity"]), canonical_procedure_identity()),
        ("inclusion_contract_identity", str(payload["inclusion_contract_identity"]), inclusion_contract_identity()),
        ("exclusion_contract_identity", str(payload["exclusion_contract_identity"]), exclusion_contract_identity()),
        (
            "economic_measurement_contract_identity",
            str(payload["economic_measurement_contract_identity"]),
            economic_measurement_contract_identity(),
        ),
    ):
        if declared != canonical:
            raise DeclarationMeasurementError(f"PROCEDURE_MISMATCH:{name}")

    return DeclarationScope(
        declaration_path=str(declaration_path),
        declaration_fingerprint=fingerprint,
        research_unit_ref=unit_ref,
        research_unit_identity_sha256=identity_sha256,
        lock_sha256=lock_sha256,
        mapping_fingerprint=declared_mapping,
        research_hypothesis_ref=record.research_hypothesis_ref,
        production_hypothesis_id=record.production_hypothesis_id,
        authorization_id=authorization_id,
        procedure_identity=str(payload["procedure_identity"]),
        symbol="SOLUSDT",
        maximum_notional=maximum_notional,
        maximum_capital=maximum_capital,
        attempt_cap=attempt_cap,
        valid_sample_target=sample_target,
        maximum_concurrent_open_measurement=concurrency,
        window_start=start,
        window_end=end,
        dataset_identity_fingerprint=dataset_identity_fingerprint,
        declaration_approved_at_utc=str(document.get("approved_at_utc") or ""),
        measurement_direction=direction_value,
        direction_created_by=direction_created_by,
        direction_created_at_utc=direction_created_at,
    )


def load_and_validate_declaration(
    path: str | Path,
    *,
    registry_root: str | Path,
    unit_dir: str | Path,
    now: datetime | None = None,
) -> DeclarationScope:
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return validate_declaration(
        document,
        declaration_path=path,
        registry_root=registry_root,
        unit_dir=unit_dir,
        now=now,
    )


def build_preview(scope: DeclarationScope, *, market: MarketData) -> dict[str, Any]:
    """Live reference sizing (read-only market data; never places an order)."""
    price = Decimal(market.fetch_reference_price(scope.symbol))
    venue = market.fetch_venue_filter(scope.symbol)
    if str(getattr(venue, "status", "")) != "TRADING":
        raise DeclarationMeasurementError(f"VENUE_NOT_TRADING:{getattr(venue, 'status', '')}")
    step = Decimal(getattr(venue, "qty_step", "0"))
    min_qty = Decimal(getattr(venue, "min_qty", "0"))
    min_notional = Decimal(getattr(venue, "min_notional", "0"))
    if step <= 0 or price <= 0:
        raise DeclarationMeasurementError("QUANTITY_UNAVAILABLE:step")
    raw = scope.maximum_notional / price
    quantity = (raw / step).to_integral_value(rounding=ROUND_DOWN) * step
    notional = quantity * price
    if quantity < min_qty or notional < min_notional or notional > scope.maximum_notional:
        raise DeclarationMeasurementError("QUANTITY_UNAVAILABLE:bounds")
    return {
        "reference_price": str(price),
        "reference_price_source": "/fapi/v1/ticker/price",
        "qty_step": str(step),
        "min_qty": str(min_qty),
        "min_notional": str(min_notional),
        "raw_quantity": str(raw),
        "quantity": str(quantity),
        "estimated_notional": str(notional),
        # The direction is a declaration-level parameter (Human Decision 2026-09-25 (b)):
        # report the declared value, and only fall back when the declaration has none.
        "direction": str(scope.measurement_direction or "DETERMINED AT EXECUTION"),
        "entry_order_type": "MARKET (HEDGE)",
        "exit_order_type": "MARKET reduce-only (HEDGE)",
    }


def assert_order_confirmation(text: str) -> None:
    """The only way past the real-order gate."""
    if str(text or "").strip() != ORDER_CONFIRMATION:
        raise DeclarationMeasurementError("ORDER_CONFIRMATION_MISSING")


@dataclass(frozen=True)
class LiveMeasurementResult:
    research_run_id: str
    sample: Any
    sequence: Any
    entry_fill: Any
    exit_fill: Any
    flat: Any
    capture: Any
    projection_probe: dict[str, Any]
    evidence: dict[str, Any]
    evidence_path: str
    attempt_id: str


async def run_measurement(
    scope: DeclarationScope,
    *,
    client: Any,
    credentials: Any = None,
    confirmation: str,
    account_scope: str = "",
    capture_seconds: float = 40.0,
    poll_deadline_s: float = 30.0,
    bbo_db_path: str | None = None,
    max_staleness_ms: int = 1000,
    now_fn: Any | None = None,
    capture_runner: Any | None = None,
    bbo_store: Any | None = None,
    position_reader: Any | None = None,
    account_client: Any | None = None,
    funding_adapter: Any | None = None,
    evidence_recorder: Callable[[Mapping[str, Any]], Any] | None = None,
    attempt_store: Any | None = None,
) -> LiveMeasurementResult:
    """HG-1 live sequence: bounded BBO capture → entry → bind → exit → bind → fee/funding → FLAT → sample.

    Identity comes ONLY from the declaration (unit / lock / dataset / hypothesis mapping /
    direction).  Every leg must obtain a real arrival-BBO binding, a reconciled fee, funding
    provenance != UNKNOWN and a venue-truth FLAT reading, otherwise it fails closed and never
    produces a sample.  External collaborators are injectable so the control flow can be
    exercised with mocks (MOCK != REAL EVIDENCE).

    ``evidence_recorder`` (optional) persists the canonical evidence record of this attempt
    (see ``application/futures_measurement_evidence.py``).  A recorder failure is a hard
    failure (``EVIDENCE_PERSISTENCE_FAILURE``) routed through the post-entry handler, so a
    real execution can never be reported as a success without its record.

    ``attempt_store`` (optional, ``application/futures_measurement_attempt_store.py``) is the
    append-only attempt ledger of this plane.  It is consulted BEFORE any order: an
    authorization whose declared ``attempt_cap`` is already consumed is denied with
    ``ATTEMPT_ALREADY_CONSUMED`` (declaration-plane replay prevention).  The consumption row
    is written immediately before the entry submission, so a crash after that boundary still
    blocks a replay, while a crash before it consumes nothing.
    """
    import asyncio
    import time as _time

    from sigforge.application.bbo_live_collector import MAX_STALENESS_MS, VENUE
    from sigforge.application.bbo_truth import DEFAULT_BBO_DB, ArrivalBboStore
    from sigforge.application.futures_bbo_deployment import run_bounded_capture
    from sigforge.application.futures_measurement_attempt_store import (
        STATE_ABORTED,
        STATE_COMPLETE,
        STATE_SUBMITTED,
        STATE_SUBMITTING,
        AttemptAlreadyConsumedError,
    )
    from sigforge.application.futures_measurement_evidence import (
        bbo_leg_evidence,
        measurement_evidence_record,
    )
    from sigforge.application.futures_measurement_resource_guard import (
        LocalResourceGuardError,
        guard_local_resources,
    )
    from sigforge.application.futures_measurement_lifecycle import (
        FuturesMeasurementAuthorization,
        MeasurementIdentity,
        authorization_fingerprint,
        futures_measurement_lifecycle,
    )
    from sigforge.application.futures_measurement_runtime import (
        FuturesMeasurementRuntime,
        hedge_close_side,
    )
    from sigforge.application.futures_preflight import (
        FuturesReadOnlyAccountClient,
        collect_account_facts,
    )
    from sigforge.application.futures_provenance import (
        bind_trade_fill_arrival,
        futures_funding_provenance,
        futures_hedge_flat_verification,
        trade_fill_from_venue_row,
        validate_venue_row_schema,
    )
    from sigforge.contracts.futures_measurement import (
        OrderAcknowledgement,
        OrderSubmission,
    )
    from sigforge.contracts.research_run import compute_research_run_id

    assert_order_confirmation(confirmation)
    if not scope.dataset_identity_fingerprint:
        raise DeclarationMeasurementError("DATASET_IDENTITY_MISSING")
    now = now_fn or (lambda: __import__("datetime").datetime.now(__import__("datetime").timezone.utc).isoformat())
    venue = VENUE
    staleness = max_staleness_ms or MAX_STALENESS_MS
    store_path = str(bbo_db_path or DEFAULT_BBO_DB)

    # Local resources FIRST: a full temp volume / unwritable or unhealthy store would fail
    # only after the entry order filled (HG-1 Attempt #3 did exactly that).  This runs before
    # the capture session and before any order, and it consumes nothing.
    try:
        resource_report = guard_local_resources(store_path=store_path)
    except LocalResourceGuardError as exc:
        raise DeclarationMeasurementError(
            f"{REASON_LOCAL_RESOURCE_UNAVAILABLE}:{exc}"
        ) from exc

    capture = capture_runner or run_bounded_capture
    # Option A — ONE continuous bounded capture covering the whole round-trip: start it
    # before the entry work, keep it running through the exit leg, stop it right after the
    # exit fill is bound.  ``capture_seconds`` is the hard upper bound and the stop signal
    # is the normal end, so an exit leg can always bind a fresh (<=1000 ms) observation.
    stop_capture = asyncio.Event()
    capture_task = asyncio.create_task(
        capture(
            symbols=(scope.symbol,),
            store_path=store_path,
            max_seconds=capture_seconds,
            stop_event=stop_capture,
        )
    )
    async def _stop_capture_and_wait() -> None:
        """Signal + close the capture session; best effort, never masks a result.

        The capture is bounded anyway (``max_seconds``); this only shortens the wait and
        keeps the lifecycle closed on every exceptional path.  On the success path the
        report is awaited inside the exit phase instead, so a capture failure there is
        never swallowed.
        """
        stop_capture.set()
        if capture_task.done():
            return
        try:
            await asyncio.wait_for(
                asyncio.shield(capture_task), timeout=CAPTURE_STOP_GRACE_S
            )
        except Exception:  # noqa: BLE001 - cleanup must not replace the primary outcome
            if not capture_task.done():
                capture_task.cancel()

    try:
        await asyncio.sleep(min(6.0, capture_seconds / 4))

        venue_filter = client.fetch_venue_filter(scope.symbol)
        # HG-1 Attempt #4 failed with PROTOCOL_METADATA_UNOBSERVED because the lifecycle was
        # built without observed facts.  Observe the canonical protocol metadata ONCE, through
        # the existing read-only preflight, and carry those facts into the lifecycle; the
        # declared/observed comparison itself stays owned by FuturesMeasurementLifecycle.
        account_facts, _account_fact_rows = collect_account_facts(
            account_client
            if account_client is not None
            else FuturesReadOnlyAccountClient(credentials=credentials)
        )
        client_order_id = f"HG1-E-{int(_time.time() * 1000)}"
        plan = entry_plan(scope, market=client, client_order_id=client_order_id)
        runtime = FuturesMeasurementRuntime(
            filters={scope.symbol: venue_filter},
            exchange_client=client,
            real_measurement_authorized=True,
        )
    except Exception:
        await _stop_capture_and_wait()
        raise

    async def _submit_and_receive(payload, *, side_tag, pre_submit=None, post_submit=None):
        """Submit one MARKET order; return payload/ack/venue-row + local receive time.

        ``pre_submit`` runs immediately BEFORE the venue call (the attempt-ledger
        consumption boundary) and ``post_submit`` immediately after the acknowledgement,
        so a crash between them is still recorded as consumed.
        """
        submitted_at = now()
        if pre_submit is not None:
            pre_submit()
        ack_raw = await asyncio.to_thread(runtime.submit_entry, payload)
        if post_submit is not None:
            post_submit(ack_raw)
        acknowledged_at = now()
        rows = await _await_fill(
            client, scope.symbol, int(ack_raw["orderId"]), deadline_s=poll_deadline_s
        )
        if len(rows) != 1:
            raise DeclarationMeasurementError(f"{side_tag}_FILL_AMBIGUOUS:{len(rows)}")
        return {
            "payload": payload,
            "submitted_at": submitted_at,
            "ack_raw": ack_raw,
            "acknowledged_at": acknowledged_at,
            "venue_row": rows[0],
            "received_at": now(),  # the local receive time of this venue row
        }

    def _project_and_reconcile(leg) -> Any:
        payload = leg["payload"]
        submission = OrderSubmission(
            client_order_id=str(payload["client_order_id"]),
            symbol=str(payload["symbol"]),
            side=str(payload["side"]),
            position_side=str(payload["position_side"]),
            quantity=Decimal(str(payload["quantity"])),
            submitted_at=leg["submitted_at"],
        )
        ack = OrderAcknowledgement(
            client_order_id=submission.client_order_id,
            exchange_order_id=str(leg["ack_raw"]["orderId"]),
            acknowledged_at=leg["acknowledged_at"],
        )
        fill = trade_fill_from_venue_row(
            leg["venue_row"], local_received_at=leg["received_at"]
        )
        runtime.reconcile_fill(submission, ack, fill)
        runtime.reconcile_fee(fill)
        return fill

    # -- pre-order projection-schema probe: a venue-row mismatch must surface
    #    BEFORE an order exists.  With no venue history the probe is advisory only.
    projection_probe: dict[str, Any] = {
        "rows_checked": 0,
        "projection": "SCHEMA_UNVERIFIED_NO_HISTORY",
    }
    attempt_row: dict[str, Any] | None = None
    try:
        if hasattr(client, "fetch_recent_user_trades"):
            try:
                recent = await asyncio.to_thread(
                    client.fetch_recent_user_trades, scope.symbol
                )
            except Exception as exc:  # noqa: BLE001 - unreadable history is not a mismatch
                projection_probe = {
                    "rows_checked": 0,
                    "projection": "PROBE_UNAVAILABLE",
                    "reason": type(exc).__name__,
                }
                recent = []
            if recent:
                try:
                    validate_venue_row_schema(recent[0])
                except Exception as exc:  # noqa: BLE001 - fail closed, no order placed
                    raise DeclarationMeasurementError(
                        f"VENUE_ROW_SCHEMA_MISMATCH:{exc}"
                    ) from exc
                projection_probe = {
                    "rows_checked": len(recent),
                    "projection": "VERIFIED",
                }

        # -- declaration-plane attempt guard (replay prevention, BEFORE any order)
        if attempt_store is not None:
            try:
                attempt_row = attempt_store.guard(
                    declaration_fingerprint=scope.declaration_fingerprint,
                    authorization_id=scope.authorization_id,
                    attempt_cap=scope.attempt_cap,
                    unit_ref=scope.research_unit_ref,
                    symbol=scope.symbol,
                    declaration_path=scope.declaration_path,
                    recorded_at_utc=now(),
                )
            except AttemptAlreadyConsumedError as exc:
                raise DeclarationMeasurementError(
                    f"ATTEMPT_ALREADY_CONSUMED:{exc}"
                ) from exc
            except Exception as exc:  # noqa: BLE001 - unreadable/unwritable ledger blocks
                raise DeclarationMeasurementError(
                    f"ATTEMPT_LEDGER_FAILURE:{exc}"
                ) from exc
    except Exception:
        # nothing has been ordered yet: close the capture session and fail closed
        await _stop_capture_and_wait()
        raise

    def _mark_attempt(state: str, *, require_consumed: bool = False, **fields: Any) -> None:
        if attempt_store is None or attempt_row is None:
            return
        if require_consumed and not attempt_store.attempt_crossed_submission(attempt_row):
            # only a RESERVED attempt (no order was ever sent) is not consumed
            return
        attempt_store.mark(attempt_row, state, recorded_at_utc=now(), **fields)

    entry_leg: dict[str, Any] | None = None
    flatten_state = "NONE"  # NONE -> SUBMITTED -> CONFIRMED | UNRESOLVED
    flatten_report: dict[str, Any] | None = None

    async def _protective_flatten(
        reason: str,
        entry_payload: Mapping[str, Any],
        leg: Mapping[str, Any] | None,
    ) -> dict[str, Any]:
        """Return a protective-flatten report; never raises, never closes twice.

        The close order goes through the SAME canonical order client seam as the
        entry/exit legs (``runtime.submit_entry`` -> ``client.submit_entry``), and
        the venue position decides whether and how much to close: an unreadable or
        non-flat position is UNRESOLVED EXPOSURE, never a guessed close.
        """
        nonlocal flatten_state, flatten_report
        if flatten_state in ("SUBMITTED", "CONFIRMED", "UNRESOLVED"):
            return flatten_report or {}  # never flatten twice
        row = dict((leg or {}).get("venue_row") or {})
        ack = dict((leg or {}).get("ack_raw") or {})
        declared_side = str(entry_payload.get("position_side") or "").strip().upper()
        observed_side = str(row.get("positionSide") or "").strip().upper()
        report: dict[str, Any] = {
            "reason": str(reason),
            "entry_order_id": str(ack.get("orderId") or ""),
            "entry_trade_id": str(row.get("id") or ""),
            "position_side": declared_side or observed_side,
            "close_side": "",
            "close_client_order_id": "",
            "close_order_id": "",
            "close_fill_rows": 0,
            "quantity": "0",
            "last_known_position_amt": "",
            "flat_confirmed": False,
            "flatten_failure": "",
        }
        try:
            if declared_side not in ("LONG", "SHORT"):
                report["flatten_failure"] = "PROTECTIVE_FLATTEN_POSITION_UNKNOWN"
            elif observed_side and observed_side != declared_side:
                report["flatten_failure"] = "PROTECTIVE_FLATTEN_POSITION_CONFLICT"
            elif position_reader is None:
                report["flatten_failure"] = "POSITION_READER_UNAVAILABLE"
            else:
                report["close_side"] = hedge_close_side(declared_side)
                live = await asyncio.to_thread(
                    position_reader.fetch_position, scope.symbol, declared_side
                )
                raw_amount = (
                    live.get("positionAmt", live.get("position_amt"))
                    if isinstance(live, Mapping)
                    else None
                )
                if raw_amount in (None, ""):
                    raise DeclarationMeasurementError(
                        "POSITION_QUANTITY_UNKNOWN:protective_flatten"
                    )
                amount = Decimal(str(raw_amount))
                report["last_known_position_amt"] = str(amount)
                if amount == 0:
                    # venue truth: the exposure is already gone (e.g. the exit leg
                    # filled before the failure) - a close order would open a new one
                    report["flat_confirmed"] = True
                    report["note"] = "position already flat; no close order sent"
                else:
                    report["quantity"] = str(abs(amount))
                    report["close_client_order_id"] = f"HG1-PF-{int(_time.time() * 1000)}"
                    flatten_state = "SUBMITTED"
                    close_ack = await asyncio.to_thread(
                        runtime.submit_entry,
                        {
                            "symbol": scope.symbol,
                            "side": report["close_side"],
                            "position_side": declared_side,
                            "quantity": report["quantity"],
                            "client_order_id": report["close_client_order_id"],
                        },
                    )
                    report["close_order_id"] = str(
                        (close_ack or {}).get("orderId") or ""
                    )
                    rows = await _await_fill(
                        client,
                        scope.symbol,
                        int(report["close_order_id"]),
                        deadline_s=poll_deadline_s,
                    )
                    report["close_fill_rows"] = len(rows)
                    after = await asyncio.to_thread(
                        position_reader.fetch_position, scope.symbol, declared_side
                    )
                    flat_amount = Decimal(
                        str(
                            (after or {}).get("positionAmt")
                            if isinstance(after, Mapping)
                            else ""
                        )
                    )
                    report["flat_confirmed"] = flat_amount == 0
                    if not report["flat_confirmed"]:
                        report["flatten_failure"] = "FLATTEN_NOT_CONFIRMED"
        except Exception as exc:  # noqa: BLE001 - an unclean flatten is UNRESOLVED, never "flat"
            report["flatten_failure"] = f"{type(exc).__name__}:{exc}"
        flatten_state = "CONFIRMED" if report["flat_confirmed"] else "UNRESOLVED"
        flatten_report = report
        return report

    async def _flatten_or_raise(exc: Exception, phase: str, payload, leg) -> None:
        """Post-order failure handler: flatten, persist the FAILED evidence, then report."""
        _mark_attempt(STATE_ABORTED, require_consumed=True, failure=f"{phase}:{exc}")
        stop_capture.set()  # stop the session first; it must never outlive the attempt
        report = await _protective_flatten(f"{phase}:{exc}", payload, leg)
        await _stop_capture_and_wait()
        persistence_note = _persist_failure_evidence(phase, exc, report)
        if flatten_state != "CONFIRMED":
            raise DeclarationMeasurementError(
                f"UNRESOLVED_EXPOSURE:{report}{persistence_note}"
            ) from exc
        raise DeclarationMeasurementError(
            f"POST_ENTRY_FAILURE_FLATTENED:{exc}:{report}{persistence_note}"
        ) from exc

    def _evidence_attempt_block(state: str) -> dict[str, Any] | None:
        if attempt_row is None:
            return None
        return {
            "attempt_id": str(attempt_row.get("attempt_id")),
            "attempt_ordinal": attempt_row.get("attempt_ordinal"),
            "authorization_id": str(attempt_row.get("authorization_id")),
            "declaration_fingerprint": str(attempt_row.get("declaration_fingerprint")),
            "ledger_path": str(getattr(attempt_store, "path", "")),
            "state": state,
        }

    def _failure_evidence(
        phase: str, exc: Exception, flatten: Mapping[str, Any]
    ) -> dict[str, Any]:
        """The FAILED-attempt evidence record (same schema, no EconomicSample)."""
        return measurement_evidence_record(
            scope=scope,
            account_scope=account_scope,
            attempt_id=(
                str(attempt_row.get("attempt_id"))
                if attempt_row is not None
                else str(plan["client_order_id"])
            ),
            entry_leg=entry_leg,
            exit_leg=exit_leg,
            entry_fill=entry_bound,
            exit_fill=exit_bound,
            funding=funding_outcome,
            flat=flat_outcome,
            capture=capture_report,
            sample=None,  # a failed measurement never carries an EconomicSample
            sequence=None,
            research_run_id="",
            projection_probe=projection_probe,
            status="FAILED",
            failure=f"{phase}:{exc}",
            recorded_at_utc=now(),
            bbo_legs=(
                bbo_leg_evidence(store, leg_role="ENTRY", fill=entry_bound),
                bbo_leg_evidence(store, leg_role="EXIT", fill=exit_bound),
            ),
            flatten_report=flatten,
            attempt_ledger=_evidence_attempt_block(STATE_ABORTED),
            local_resources=resource_report.to_payload(),
        )

    def _persist_failure_evidence(
        phase: str, exc: Exception, flatten: Mapping[str, Any]
    ) -> str:
        """Persist the FAILED evidence; never mask the primary failure."""
        if evidence_recorder is None:
            return ""
        try:
            evidence_recorder(_failure_evidence(phase, exc, flatten))
        except Exception as persist_exc:  # noqa: BLE001 - the primary failure wins
            return (
                f":EVIDENCE_PERSISTENCE_FAILURE:{type(persist_exc).__name__}:{persist_exc}"
            )
        return ""

    entry_payload = {
        "symbol": plan["symbol"],
        "side": plan["side"],
        "position_side": plan["position_side"],
        "quantity": plan["quantity"],
        "client_order_id": plan["client_order_id"],
    }
    # Facts a FAILED attempt must still be able to report (None until they exist).
    store: Any = None
    exit_leg: dict[str, Any] | None = None
    entry_bound: Any = None
    exit_bound: Any = None
    funding_outcome: Any = None
    flat_outcome: Any = None
    capture_report: Any = None
    try:
        entry_leg = await _submit_and_receive(
            entry_payload,
            side_tag="ENTRY",
            pre_submit=lambda: _mark_attempt(STATE_SUBMITTING),
            post_submit=lambda ack: _mark_attempt(
                STATE_SUBMITTED, exchange_order_id=str((ack or {}).get("orderId") or "")
            ),
        )
        entry_fill = _project_and_reconcile(entry_leg)
        store = bbo_store or ArrivalBboStore(store_path)
        entry_bound = bind_trade_fill_arrival(
            entry_fill,
            store=store,
            leg_role="ENTRY",
            arrival_ts_utc=now(),
            entry_notional=entry_fill.quantity * entry_fill.price,
            venue=venue,
            max_staleness_ms=staleness,
        )
        if not entry_bound.arrival_bbo_observation_id:
            raise DeclarationMeasurementError("ARRIVAL_BBO_MISSING:ENTRY")
    except Exception as exc:  # an order may be live -> protective flatten is mandatory
        await _flatten_or_raise(exc, "ENTRY_PHASE_FAILURE", entry_payload, entry_leg)

    exit_request = runtime.build_normal_exit(entry_bound)
    exit_payload = {
        "symbol": exit_request.symbol,
        "side": exit_request.side,
        "position_side": exit_request.position_side,
        "quantity": str(exit_request.quantity),
        "client_order_id": f"HG1-X-{int(_time.time() * 1000)}",
    }
    try:
        exit_leg = await _submit_and_receive(exit_payload, side_tag="EXIT")
        exit_fill = _project_and_reconcile(exit_leg)
        exit_bound = bind_trade_fill_arrival(
            exit_fill,
            store=store,
            leg_role="EXIT",
            arrival_ts_utc=now(),
            entry_notional=exit_fill.quantity * exit_fill.price,
            venue=venue,
            max_staleness_ms=staleness,
        )
        if not exit_bound.arrival_bbo_observation_id:
            raise DeclarationMeasurementError("ARRIVAL_BBO_MISSING:EXIT")
        # The round-trip is bound end-to-end: close the one capture session that covered
        # both legs and take its report (a capture failure is a hard failure here).
        stop_capture.set()
        capture_report = await capture_task
        # Funding attribution covers the REAL round-trip: the window comes from the two
        # reconciled legs' timestamps, never from the measurement check time (a check-time
        # window is zero-length and can even collapse into an undecodable cursor).
        funding_start, funding_end = funding_window(entry_bound, exit_bound)
        funding_outcome = futures_funding_provenance(
            symbol=scope.symbol,
            entry_ts_utc=funding_start,
            exit_ts_utc=funding_end,
            account_scope=account_scope,
            adapter=funding_adapter,
        )
        if getattr(funding_outcome, "provenance", None) is None:
            raise DeclarationMeasurementError(
                f"FUNDING_PROVENANCE_UNKNOWN:{','.join(getattr(funding_outcome, 'reasons', ()) or ())}"
            )
        if position_reader is None:
            raise DeclarationMeasurementError("POSITION_READER_UNAVAILABLE")
        flat_outcome = futures_hedge_flat_verification(
            position_reader,
            symbol=scope.symbol,
            position_side=exit_request.position_side,
            observed_at_utc=now(),
        )
        if getattr(flat_outcome, "flat", False) is not True:
            raise DeclarationMeasurementError(
                f"POSITION_NOT_FLAT:{','.join(getattr(flat_outcome, 'reasons', ()) or ())}"
            )
    except Exception as exc:
        await _flatten_or_raise(exc, "EXIT_PHASE_FAILURE", entry_payload, entry_leg)

    # Lifecycle/sequence construction happen only after the venue is flat, so the
    # same post-entry handler applies: it re-reads venue truth and sends nothing
    # when the position is already gone.
    evidence: dict[str, Any] = {}
    evidence_path = ""
    try:
        identity = MeasurementIdentity(
            research_unit_ref=scope.research_unit_ref,
            lock_sha256=scope.lock_sha256,
            dataset_identity_fingerprint=scope.dataset_identity_fingerprint,
            hypothesis_identity_fingerprint=scope.mapping_fingerprint,
        )
        authorization_record = {
            "authorization_id": scope.authorization_id,
            "research_unit_ref": scope.research_unit_ref,
            "procedure_identity": scope.procedure_identity,
            "maximum_notional": str(scope.maximum_notional),
            "maximum_capital": str(scope.maximum_capital),
            "window_start_utc": scope.window_start.isoformat(),
            "window_end_utc": scope.window_end.isoformat(),
            "symbol_allowlist": [scope.symbol],
            "approved_by": "human-operator",
            "approved_at_utc": scope.declaration_approved_at_utc or scope.window_start.isoformat(),
        }
        authorization_record["authorization_fingerprint"] = authorization_fingerprint(
            authorization_record
        )
        lifecycle = futures_measurement_lifecycle(
            runtime=runtime,
            authorization=FuturesMeasurementAuthorization.from_approved_record(
                authorization_record
            ),
            identity=identity,
            facts=account_facts,
            canonical_scope=None,
        )
        outcome = lifecycle.evaluate(
            entry=entry_bound,
            exit=exit_bound,
            funding=funding_outcome.provenance,
            flat=flat_outcome.verification,
            identity=identity,
        )
        if not getattr(outcome, "complete", False):
            raise DeclarationMeasurementError(
                f"SAMPLE_BLOCKED:{','.join(getattr(outcome, 'reasons', ()) or ())}"
            )
        run_id = compute_research_run_id(
            run_kind="RESEARCH_DECLARATION",
            research_unit_ref=scope.research_unit_ref,
            lock_sha256=scope.lock_sha256,
            dataset_identity_fingerprint=scope.dataset_identity_fingerprint,
            hypothesis_identity_fingerprint=scope.mapping_fingerprint,
            economic_unit_version="hg09-economic-unit-v1",
        )
        sequence = runtime.build_sequence(samples=[outcome.sample], research_run_id=run_id)
        # Canonical evidence of this attempt: venue truth of both legs, the arrival-BBO
        # binding per leg, funding/flat/sample/sequence status.  A recorder failure is a
        # hard failure routed through the same post-entry handler as every other failure.
        evidence = measurement_evidence_record(
            scope=scope,
            account_scope=account_scope,
            attempt_id=(
                str(attempt_row.get("attempt_id"))
                if attempt_row is not None
                else str(plan["client_order_id"])
            ),
            entry_leg=entry_leg,
            exit_leg=exit_leg,
            entry_fill=entry_bound,
            exit_fill=exit_bound,
            funding=funding_outcome,
            flat=flat_outcome,
            capture=capture_report,
            sample=outcome.sample,
            sequence=sequence,
            research_run_id=run_id,
            projection_probe=projection_probe,
            status="COMPLETE_SAMPLE",
            recorded_at_utc=now(),
            bbo_legs=(
                bbo_leg_evidence(store, leg_role="ENTRY", fill=entry_bound),
                bbo_leg_evidence(store, leg_role="EXIT", fill=exit_bound),
            ),
            attempt_ledger=(
                {
                    "attempt_id": str(attempt_row.get("attempt_id")),
                    "attempt_ordinal": attempt_row.get("attempt_ordinal"),
                    "authorization_id": str(attempt_row.get("authorization_id")),
                    "declaration_fingerprint": str(
                        attempt_row.get("declaration_fingerprint")
                    ),
                    "ledger_path": str(getattr(attempt_store, "path", "")),
                    "state": STATE_COMPLETE,
                }
                if attempt_row is not None
                else None
            ),
            local_resources=resource_report.to_payload(),
        )
        if evidence_recorder is not None:
            try:
                evidence_path = str(evidence_recorder(evidence))
            except Exception as exc:  # noqa: BLE001 - an unrecorded real execution is a failure
                raise DeclarationMeasurementError(
                    f"EVIDENCE_PERSISTENCE_FAILURE:{type(exc).__name__}:{exc}"
                ) from exc
        # The attempt is complete only once its sample, sequence and record are all durable.
        _mark_attempt(
            STATE_COMPLETE,
            detail={
                "research_run_id": run_id,
                "evidence_path": evidence_path,
                "sample_state": str(getattr(outcome.sample, "state", "") or ""),
            },
        )
    except Exception as exc:
        await _flatten_or_raise(exc, "POST_EXIT_FAILURE", entry_payload, entry_leg)
    return LiveMeasurementResult(
        research_run_id=run_id,
        sample=outcome.sample,
        sequence=sequence,
        entry_fill=entry_bound,
        exit_fill=exit_bound,
        flat=flat_outcome,
        capture=capture_report,
        projection_probe=projection_probe,
        evidence=evidence,
        evidence_path=evidence_path,
        attempt_id=str(attempt_row.get("attempt_id")) if attempt_row else "",
    )


async def _await_fill(client: Any, symbol: str, order_id: int, *, deadline_s: float) -> list:
    import asyncio
    import time as _time

    deadline = _time.monotonic() + deadline_s
    while True:
        rows = await asyncio.to_thread(
            client.fetch_user_trades, symbol=symbol, order_id=order_id
        )
        if rows:
            return list(rows)
        if _time.monotonic() >= deadline:
            return []
        await asyncio.sleep(0.05)


_DIRECTIONS = {"LONG": ("BUY", "LONG"), "SHORT": ("SELL", "SHORT")}


def entry_plan(
    scope: DeclarationScope,
    *,
    market: MarketData,
    client_order_id: str,
) -> dict[str, Any]:
    """PRECHECK: the exact entry payload for the live branch (no order is sent here).

    The measurement direction comes ONLY from the declaration
    (``measurement_direction`` + provenance, Human Decision 2026-09-25 (b)).  It is never
    a caller parameter, never inferred from the market, never taken from the historical
    runner; a declaration without it fails closed with DIRECTION_REQUIRED.
    """
    wanted = str(scope.measurement_direction or "").strip().upper()
    if wanted not in _DIRECTIONS:
        raise DeclarationMeasurementError("DIRECTION_REQUIRED:MEASUREMENT_DIRECTION")
    side, position_side = _DIRECTIONS[wanted]
    preview = build_preview(scope, market=market)
    quantity = Decimal(preview["quantity"])
    if quantity <= 0 or quantity * Decimal(preview["reference_price"]) > scope.maximum_notional:
        raise DeclarationMeasurementError("QUANTITY_UNAVAILABLE:cap")
    if not str(client_order_id or "").strip():
        raise DeclarationMeasurementError("CLIENT_ORDER_ID_REQUIRED")
    return {
        "symbol": scope.symbol,
        "side": side,
        "position_side": position_side,
        "quantity": str(quantity),
        "client_order_id": str(client_order_id),
        "direction": wanted,
        "reference_price": preview["reference_price"],
        "estimated_notional": preview["estimated_notional"],
    }
