"""WP-08 T5: Fill recovery via OMS.record_fill only; idempotent under recovery_v0."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import MagicMock

from sigforge.contracts.order_lifecycle import OrderStatus
from sigforge.core.config.settings import ExecutionSettings
from sigforge.layer5_execution.exchange.fake import FakeExchange
from sigforge.layer5_execution.oms import OrderManagementSystem
from sigforge.layer5_execution.recovery.fill_recovery import FillRecovery
from sigforge.layer5_execution.risk.engine import RiskEngine
from sigforge.layer5_execution.risk.limits import RiskLimits
from sigforge.persistence.repository import Repository


def _limits() -> RiskLimits:
    return RiskLimits(
        max_position_pct=0.08,
        max_risk_per_trade_pct=0.015,
        max_daily_loss_pct=0.03,
        max_open_positions=3,
        approval_timeout_sec=90,
        price_drift_pct=0.005,
        max_leverage=3,
        liquidation_buffer_pct=0.2,
    )


def _oms(tmp_path, *, fill_immutable_v0: bool = True, oms_lifecycle_v0: bool = True):
    repo = Repository(tmp_path / "recovery.db")
    ex = FakeExchange(balance=Decimal("300"), prices={"BTC/USDT": Decimal("100")})
    oms = OrderManagementSystem(
        ex,
        RiskEngine(_limits()),
        repository=repo,
        oms_lifecycle_v0=oms_lifecycle_v0,
        fill_immutable_v0=fill_immutable_v0,
    )
    return oms, repo, ex


def test_recovery_v0_defaults_off() -> None:
    assert ExecutionSettings().recovery_v0 is False


def test_fill_recovery_flag_off_is_noop(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    oms.create_order(order_id="ord-1", symbol="BTC/USDT", client_order_id="c1")
    oms.transition_order("ord-1", OrderStatus.ACCEPTED)
    oms.transition_order("ord-1", OrderStatus.SUBMITTED)
    # Seed exchange fill without OMS knowing
    order = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.1"), client_order_id="c1"
    )
    # Point OMS order_id at exchange order so query/fill_stream can find it
    repo.save_order_status(
        order_id=order["id"],
        symbol="BTC/USDT",
        status=OrderStatus.SUBMITTED,
        client_order_id="c1",
    )

    recovery = FillRecovery(oms, ex, recovery_v0=False)
    wrote = recovery.recover_open_orders()
    assert wrote == 0
    assert repo.list_fills() == []


def test_fill_recovery_writes_only_via_record_fill(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    order = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.1"), client_order_id="c-rec"
    )
    oid = order["id"]
    oms.create_order(order_id=oid, symbol="BTC/USDT", client_order_id="c-rec")
    oms.transition_order(oid, OrderStatus.ACCEPTED)
    oms.transition_order(oid, OrderStatus.SUBMITTED)

    oms.record_fill = MagicMock(wraps=oms.record_fill)
    recovery = FillRecovery(oms, ex, recovery_v0=True)
    wrote = recovery.recover_order(oid, intent_type="open_long")

    assert wrote == 1
    assert oms.record_fill.call_count == 1
    fills = repo.list_fills()
    assert len(fills) == 1
    assert fills[0]["symbol"] == "BTC/USDT"
    assert Decimal(str(fills[0]["amount"])) == Decimal("0.1")
    assert repo.get_order_status(oid) == OrderStatus.FILLED


def test_fill_recovery_idempotent_on_duplicate_fill_id(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    order = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.2"), client_order_id="c-idem"
    )
    oid = order["id"]
    oms.create_order(order_id=oid, symbol="BTC/USDT", client_order_id="c-idem")
    oms.transition_order(oid, OrderStatus.ACCEPTED)
    oms.transition_order(oid, OrderStatus.SUBMITTED)

    recovery = FillRecovery(oms, ex, recovery_v0=True)
    assert recovery.recover_order(oid, intent_type="open_long") == 1
    assert recovery.recover_order(oid, intent_type="open_long") == 0
    assert len(repo.list_fills()) == 1
    # Amount/price not mutated on second recover
    fill = repo.get_fill(repo.list_fills()[0]["fill_id"])
    assert Decimal(str(fill["amount"])) == Decimal("0.2")
    assert Decimal(str(fill["price"])) == Decimal("100")


def test_fill_recovery_scans_submitted_and_partial_only(tmp_path) -> None:
    oms, repo, ex = _oms(tmp_path)
    filled = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.1"), client_order_id="c-sub"
    )
    oms.create_order(
        order_id=filled["id"], symbol="BTC/USDT", client_order_id="c-sub"
    )
    oms.transition_order(filled["id"], OrderStatus.ACCEPTED)
    oms.transition_order(filled["id"], OrderStatus.SUBMITTED)

    # Already filled OMS order should not be re-scanned for new writes
    done = ex.create_entry_order(
        "BTC/USDT", "buy", "market", Decimal("0.05"), client_order_id="c-done"
    )
    oms.create_order(order_id=done["id"], symbol="BTC/USDT", client_order_id="c-done")
    oms.transition_order(done["id"], OrderStatus.ACCEPTED)
    oms.transition_order(done["id"], OrderStatus.SUBMITTED)
    oms.transition_order(done["id"], OrderStatus.FILLED)

    recovery = FillRecovery(oms, ex, recovery_v0=True)
    wrote = recovery.recover_open_orders(intent_type="open_long")
    assert wrote == 1
    assert len(repo.list_fills()) == 1
