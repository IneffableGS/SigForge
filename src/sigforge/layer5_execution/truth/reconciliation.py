"""Execution Truth reconciliation — positions, orders, fills (ETAS §4 / Phase 1D BLK-2)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum


class ReconSeverity(StrEnum):
    """Severity contract (Fail Closed on SEV-1).

    SEV-1: Truth broken — HALT opens (position drift, missing/unexpected order
           or fill, fill economic mismatch, unknown position).
    SEV-2: Eventually-consistent lag with matched sizes / non-blocking metadata
           — never clears a HALT; does not alone authorize opens.
    SEV-3: Report/formatting noise — continue.
    PASS: No findings.
    """

    PASS = "pass"
    SEV3 = "sev3"
    SEV2 = "sev2"
    SEV1 = "sev1"


@dataclass(frozen=True)
class ReconFinding:
    kind: str  # position | order | fill
    key: str  # symbol | order_id | fill_id
    severity: ReconSeverity
    message: str
    local: str = ""
    venue: str = ""

    # Backward-compatible aliases used by CLI / older tests
    @property
    def symbol(self) -> str:
        return self.key

    @property
    def local_size(self) -> Decimal:
        try:
            return Decimal(self.local or "0")
        except Exception:
            return Decimal("0")

    @property
    def venue_size(self) -> Decimal:
        try:
            return Decimal(self.venue or "0")
        except Exception:
            return Decimal("0")


@dataclass(frozen=True)
class ReconciliationReport:
    passed: bool
    severity: ReconSeverity
    sev1_count: int
    findings: tuple[ReconFinding, ...] = field(default_factory=tuple)

    @property
    def reconciliation_pass(self) -> bool:
        return self.passed and self.sev1_count == 0


def _report_from_findings(findings: list[ReconFinding]) -> ReconciliationReport:
    sev1 = [f for f in findings if f.severity is ReconSeverity.SEV1]
    sev2 = [f for f in findings if f.severity is ReconSeverity.SEV2]
    if sev1:
        return ReconciliationReport(
            passed=False,
            severity=ReconSeverity.SEV1,
            sev1_count=len(sev1),
            findings=tuple(findings),
        )
    if sev2:
        return ReconciliationReport(
            passed=True,
            severity=ReconSeverity.SEV2,
            sev1_count=0,
            findings=tuple(findings),
        )
    return ReconciliationReport(
        passed=True,
        severity=ReconSeverity.PASS,
        sev1_count=0,
        findings=(),
    )


def reconcile_positions(
    *,
    local_sizes: dict[str, Decimal],
    venue_sizes: dict[str, Decimal],
) -> ReconciliationReport:
    """Compare projected local sizes to venue sizes; any size drift = Sev-1."""
    symbols = sorted(set(local_sizes) | set(venue_sizes))
    findings: list[ReconFinding] = []
    for symbol in symbols:
        local = Decimal(str(local_sizes.get(symbol, Decimal("0"))))
        venue = Decimal(str(venue_sizes.get(symbol, Decimal("0"))))
        if local == venue:
            continue
        findings.append(
            ReconFinding(
                kind="position",
                key=symbol,
                local=str(local),
                venue=str(venue),
                severity=ReconSeverity.SEV1,
                message=(
                    f"position mismatch for {symbol}: "
                    f"local={local} venue={venue}"
                ),
            )
        )
    return _report_from_findings(findings)


def reconcile_orders(
    *,
    local_orders: dict[str, str],
    venue_orders: dict[str, str],
) -> ReconciliationReport:
    """Reconcile local OMS orders vs venue open orders.

    Keys should be comparable ids (prefer exchange_order_id, else client_order_id).
    Status values are free-form lowercase strings.
    """
    findings: list[ReconFinding] = []
    local_ids = set(local_orders)
    venue_ids = set(venue_orders)

    for oid in sorted(venue_ids - local_ids):
        findings.append(
            ReconFinding(
                kind="order",
                key=oid,
                local="",
                venue=str(venue_orders[oid]),
                severity=ReconSeverity.SEV1,
                message=f"unexpected venue order (missing local): {oid}",
            )
        )

    for oid in sorted(local_ids - venue_ids):
        local_status = str(local_orders[oid]).lower()
        # Recoverable / open local without venue presence = missing venue order
        if local_status in {"submitted", "partial_filled", "partially_filled", "open", "created"}:
            findings.append(
                ReconFinding(
                    kind="order",
                    key=oid,
                    local=local_status,
                    venue="",
                    severity=ReconSeverity.SEV1,
                    message=f"missing venue order for local recoverable order: {oid}",
                )
            )

    for oid in sorted(local_ids & venue_ids):
        local_status = str(local_orders[oid]).lower()
        venue_status = str(venue_orders[oid]).lower()
        # Coarse drift: local still open-ish but venue terminal
        local_openish = local_status in {
            "submitted",
            "partial_filled",
            "partially_filled",
            "open",
            "created",
        }
        venue_terminal = venue_status in {
            "closed",
            "filled",
            "canceled",
            "cancelled",
            "rejected",
            "expired",
        }
        if local_openish and venue_terminal:
            findings.append(
                ReconFinding(
                    kind="order",
                    key=oid,
                    local=local_status,
                    venue=venue_status,
                    severity=ReconSeverity.SEV1,
                    message=(
                        f"order status drift for {oid}: "
                        f"local={local_status} venue={venue_status}"
                    ),
                )
            )

    return _report_from_findings(findings)


def reconcile_fills(
    *,
    local_fills: dict[str, dict],
    venue_fills: dict[str, dict],
    strict_orphan_local: bool = False,
) -> ReconciliationReport:
    """Reconcile fill_id sets and economic fields (amount/price).

    Default: venue fills must be covered by local (missing local = SEV-1).
    Local-only historical fills are ignored unless ``strict_orphan_local``.
    """
    findings: list[ReconFinding] = []
    local_ids = set(local_fills)
    venue_ids = set(venue_fills)

    for fid in sorted(venue_ids - local_ids):
        findings.append(
            ReconFinding(
                kind="fill",
                key=fid,
                local="",
                venue=str(venue_fills[fid]),
                severity=ReconSeverity.SEV1,
                message=f"missing local fill for venue trade: {fid}",
            )
        )

    if strict_orphan_local:
        for fid in sorted(local_ids - venue_ids):
            findings.append(
                ReconFinding(
                    kind="fill",
                    key=fid,
                    local=str(local_fills[fid]),
                    venue="",
                    severity=ReconSeverity.SEV1,
                    message=f"unexpected local fill (missing venue): {fid}",
                )
            )

    for fid in sorted(local_ids & venue_ids):
        local = local_fills[fid]
        venue = venue_fills[fid]
        local_amt = Decimal(str(local.get("amount", "0")))
        venue_amt = Decimal(str(venue.get("amount", "0")))
        local_px = Decimal(str(local.get("price", "0")))
        venue_px = Decimal(str(venue.get("price", "0")))
        if local_amt != venue_amt or local_px != venue_px:
            findings.append(
                ReconFinding(
                    kind="fill",
                    key=fid,
                    local=f"amount={local_amt} price={local_px}",
                    venue=f"amount={venue_amt} price={venue_px}",
                    severity=ReconSeverity.SEV1,
                    message=f"fill mismatch for {fid}",
                )
            )

    return _report_from_findings(findings)


def reconcile_execution(
    *,
    local_sizes: dict[str, Decimal],
    venue_sizes: dict[str, Decimal],
    local_orders: dict[str, str],
    venue_orders: dict[str, str],
    local_fills: dict[str, dict],
    venue_fills: dict[str, dict],
) -> ReconciliationReport:
    """Full Truth reconciliation: positions + orders + fills."""
    findings: list[ReconFinding] = []
    findings.extend(reconcile_positions(local_sizes=local_sizes, venue_sizes=venue_sizes).findings)
    findings.extend(reconcile_orders(local_orders=local_orders, venue_orders=venue_orders).findings)
    findings.extend(reconcile_fills(local_fills=local_fills, venue_fills=venue_fills).findings)
    return _report_from_findings(list(findings))
