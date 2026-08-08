"""#015 awaiting_fill_recovery hardening tests (P1 + P2)."""

from __future__ import annotations

import importlib.util
import sys
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _build(tmp_path):
    repo = Repository(tmp_path / "qf.db")
    ex = FakeExchange(
        balance=Decimal("10000"),
        prices={"BTC/USDT": Decimal("64925.4")},
    )
    limits = RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )
    oms = OrderManagementSystem(
        ex,
        RiskEngine(limits),
        repository=repo,
        oms_lifecycle_v0=True,
        fill_immutable_v0=True,
    )
    recovery = FillRecovery(oms, ex, recovery_v0=True)
    return repo, ex, oms, recovery


def _submitted_close_order(
    repo,
    *,
    order_id: str = "oms-ext-cleanup-1",
    exchange_order_id: str = "28531556458",
) -> None:
    repo.save_order_status(
        order_id=order_id,
        symbol="BTC/USDT",
        status=OrderStatus.SUBMITTED,
        client_order_id="f1-cleanup-reduce-1",
        internal_order_id=order_id,
        exchange_order_id=exchange_order_id,
    )


def test_1_awaiting_recovery_records_real_fill(tmp_path, monkeypatch) -> None:
    repo, ex, _oms, recovery = _build(tmp_path)
    _submitted_close_order(repo)

    def _fill_stream(symbol, *, order_id=None, client_order_id=None):
        return [
            {
                "amount": "0.0008",
                "price": "64925.4",
                "side": "sell",
            }
        ]

    monkeypatch.setattr(ex, "fill_stream", _fill_stream)
    monkeypatch.setattr(
        ex,
        "query_order",
        lambda *a, **kw: {
            "status": "closed",
            "filled": "0.0008",
            "amount": "0.0008",
        },
    )
    recovered = recovery.recover_open_orders()
    assert recovered == 1
    fills = repo.list_fills()
    assert any(f["fill_id"] == "recovery:oms-ext-cleanup-1:fill" for f in fills)
    row = repo.get_order("oms-ext-cleanup-1")
    assert OrderStatus(row["status"]) == OrderStatus.FILLED


def test_2_recovery_idempotent(tmp_path, monkeypatch) -> None:
    repo, ex, _oms, recovery = _build(tmp_path)
    _submitted_close_order(repo)

    def _fill_stream(symbol, *, order_id=None, client_order_id=None):
        return [{"amount": "0.0008", "price": "64925.4", "side": "sell"}]

    monkeypatch.setattr(ex, "fill_stream", _fill_stream)
    assert recovery.recover_open_orders() == 1
    # Second pass: order now FILLED -> not recoverable -> no duplicate write.
    assert recovery.recover_open_orders() == 0
    fills = repo.list_fills()
    assert (
        sum(1 for f in fills if f["fill_id"] == "recovery:oms-ext-cleanup-1:fill")
        == 1
    )


def test_3_recovery_race_multiple_orders(tmp_path, monkeypatch) -> None:
    repo, ex, _oms, recovery = _build(tmp_path)
    _submitted_close_order(
        repo, order_id="oms-ext-a", exchange_order_id="28531556458"
    )
    _submitted_close_order(
        repo, order_id="oms-ext-b", exchange_order_id="28531556459"
    )

    def _fill_stream(symbol, *, order_id=None, client_order_id=None):
        price = "64925.4" if order_id == "28531556458" else "64926.0"
        return [{"amount": "0.0008", "price": price, "side": "sell"}]

    monkeypatch.setattr(ex, "fill_stream", _fill_stream)
    assert recovery.recover_open_orders() == 2
    fills = repo.list_fills()
    assert {f["fill_id"] for f in fills} == {
        "recovery:oms-ext-a:fill",
        "recovery:oms-ext-b:fill",
    }


def _load_drill():
    path = Path("scripts/ops/f1_demo_order_drill.py").resolve()
    spec = importlib.util.spec_from_file_location("f1_drill", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _sf(venue_pos: Decimal, local_size: Decimal | None) -> SimpleNamespace:
    return SimpleNamespace(
        pipeline=SimpleNamespace(
            exchange=SimpleNamespace(
                fetch_position_size=lambda s: venue_pos,
                fetch_open_orders=lambda s: [],
            )
        ),
        repository=SimpleNamespace(
            get_open_position_for_symbol=lambda s: (
                SimpleNamespace(size=local_size, side="long")
                if local_size is not None
                else None
            )
        ),
    )


def test_4_drill_recovery_pending_not_failure(capsys) -> None:
    drill = _load_drill()
    sf = _sf(Decimal("0"), Decimal("0.0008"))  # venue flat, local residual
    drill._final_safety_gate(
        sf,
        "BTC/USDT",
        Decimal("0"),
        awaiting_fill_recovery=True,
    )
    out = capsys.readouterr().out
    assert "RECOVERY_PENDING=true" in out


def test_5_non_recovery_mismatch_still_fails(capsys) -> None:
    drill = _load_drill()
    sf = _sf(Decimal("0"), Decimal("0.0008"))
    with pytest.raises(RuntimeError, match="FINAL SAFETY GATE FAILED"):
        drill._final_safety_gate(
            sf,
            "BTC/USDT",
            Decimal("0"),
            awaiting_fill_recovery=False,
        )
