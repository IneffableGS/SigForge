"""Position reconciliation report — ETAS §4."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from enum import StrEnum


class ReconSeverity(StrEnum):
    PASS = "pass"
    SEV2 = "sev2"
    SEV1 = "sev1"


@dataclass(frozen=True)
class ReconFinding:
    symbol: str
    local_size: Decimal
    venue_size: Decimal
    severity: ReconSeverity
    message: str


@dataclass(frozen=True)
class ReconciliationReport:
    passed: bool
    severity: ReconSeverity
    sev1_count: int
    findings: tuple[ReconFinding, ...] = field(default_factory=tuple)

    @property
    def reconciliation_pass(self) -> bool:
        return self.passed and self.sev1_count == 0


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
                symbol=symbol,
                local_size=local,
                venue_size=venue,
                severity=ReconSeverity.SEV1,
                message=(
                    f"position mismatch for {symbol}: "
                    f"local={local} venue={venue}"
                ),
            )
        )

    sev1_count = sum(1 for f in findings if f.severity is ReconSeverity.SEV1)
    if sev1_count:
        return ReconciliationReport(
            passed=False,
            severity=ReconSeverity.SEV1,
            sev1_count=sev1_count,
            findings=tuple(findings),
        )
    return ReconciliationReport(
        passed=True,
        severity=ReconSeverity.PASS,
        sev1_count=0,
        findings=(),
    )
