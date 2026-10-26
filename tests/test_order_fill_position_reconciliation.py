"""Phase 1D BLK-2 — order/fill/position reconciliation."""

from __future__ import annotations

from decimal import Decimal

from sigforge.layer5_execution.truth.reconciliation import (
    ReconSeverity,
    reconcile_execution,
    reconcile_fills,
    reconcile_orders,
    reconcile_positions,
)


def test_reconcile_orders_missing_local_is_sev1() -> None:
    report = reconcile_orders(
        local_orders={"o1": "submitted"},
        venue_orders={"o1": "open", "o2": "open"},
    )
    assert report.passed is False
    assert report.severity is ReconSeverity.SEV1
    assert any("unexpected" in f.message.lower() or "missing local" in f.message.lower() for f in report.findings)


def test_reconcile_orders_missing_venue_recoverable_is_sev1() -> None:
    report = reconcile_orders(
        local_orders={"o1": "submitted"},
        venue_orders={},
    )
    assert report.passed is False
    assert report.sev1_count >= 1


def test_reconcile_fills_missing_local_is_sev1() -> None:
    report = reconcile_fills(
        local_fills={"f1": {"amount": "0.1", "price": "100", "symbol": "BTC/USDT"}},
        venue_fills={
            "f1": {"amount": "0.1", "price": "100", "symbol": "BTC/USDT"},
            "f2": {"amount": "0.05", "price": "101", "symbol": "BTC/USDT"},
        },
    )
    assert report.passed is False
    assert any(f.key == "f2" for f in report.findings)


def test_reconcile_fills_amount_mismatch_is_sev1() -> None:
    report = reconcile_fills(
        local_fills={"f1": {"amount": "0.1", "price": "100", "symbol": "BTC/USDT"}},
        venue_fills={"f1": {"amount": "0.2", "price": "100", "symbol": "BTC/USDT"}},
    )
    assert report.passed is False
    assert report.severity is ReconSeverity.SEV1


def test_reconcile_execution_merges_all_planes() -> None:
    report = reconcile_execution(
        local_sizes={"BTC/USDT": Decimal("0.1")},
        venue_sizes={"BTC/USDT": Decimal("0.1")},
        local_orders={"o1": "submitted"},
        venue_orders={"o1": "open"},
        local_fills={"f1": {"amount": "0.1", "price": "100", "symbol": "BTC/USDT"}},
        venue_fills={"f1": {"amount": "0.1", "price": "100", "symbol": "BTC/USDT"}},
    )
    assert report.passed is True
    assert report.severity is ReconSeverity.PASS


def test_reconcile_execution_position_drift_still_sev1() -> None:
    report = reconcile_execution(
        local_sizes={"BTC/USDT": Decimal("0.1")},
        venue_sizes={"BTC/USDT": Decimal("0.2")},
        local_orders={},
        venue_orders={},
        local_fills={},
        venue_fills={},
    )
    assert report.passed is False
    assert reconcile_positions(
        local_sizes={"BTC/USDT": Decimal("0.1")},
        venue_sizes={"BTC/USDT": Decimal("0.2")},
    ).sev1_count == 1
