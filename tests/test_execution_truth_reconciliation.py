"""Phase 1B — Position reconciliation report (ETAS §4)."""

from __future__ import annotations

from decimal import Decimal

from sigforge.layer5_execution.truth.reconciliation import (
    ReconSeverity,
    reconcile_positions,
)


def test_reconcile_positions_pass_when_sizes_match() -> None:
    report = reconcile_positions(
        local_sizes={"BTC/USDT": Decimal("0.1")},
        venue_sizes={"BTC/USDT": Decimal("0.1")},
    )
    assert report.passed is True
    assert report.severity is ReconSeverity.PASS
    assert report.sev1_count == 0


def test_reconcile_positions_sev1_on_drift() -> None:
    report = reconcile_positions(
        local_sizes={"BTC/USDT": Decimal("0.1")},
        venue_sizes={"BTC/USDT": Decimal("0.2")},
    )
    assert report.passed is False
    assert report.severity is ReconSeverity.SEV1
    assert report.sev1_count == 1
    assert report.findings[0].symbol == "BTC/USDT"


def test_reconcile_positions_sev1_when_venue_has_extra_symbol() -> None:
    report = reconcile_positions(
        local_sizes={},
        venue_sizes={"ETH/USDT": Decimal("1")},
    )
    assert report.passed is False
    assert report.severity is ReconSeverity.SEV1


def test_reconcile_flat_both_sides_pass() -> None:
    report = reconcile_positions(
        local_sizes={"BTC/USDT": Decimal("0")},
        venue_sizes={"BTC/USDT": Decimal("0")},
    )
    assert report.passed is True
